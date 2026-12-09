"""远程响应体流式上限单点（ADR-663）。

此前各抓取点用 ``client.get()`` / ``response.content`` 全量下载后
才查大小（有的连查都不查）：远端一份无 ``content-length`` 的
chunked 大响应（或 gzip 炸弹，httpx 解压后同样全量进内存）即可
把内存吃满，``max_bytes`` 只决定事后丢不丢、不决定读多少。
探针实测：上限 1024 字节时 64 MiB 响应被完整消费后才拒绝。

收敛到本叶子模块，任何层可导入（``ott_sdk`` 零依赖纯核心除外，
其内部同口径内联于 ``ott_sdk.http_body``）：

- ``fetch_limited``：真实 ``httpx.Client`` 走 ``stream()`` 边读
  边累计，超限立即停读并抛 ``ResponseTooLargeError``（内存占用
  上限 ≈ ``max_bytes`` + 一个 chunk）；``content-length`` 声明
  超限时不读 body 直接拒绝。``max_bytes <= 0`` 表示调用方未给
  上限，回落 ``DEFAULT_MAX_RESPONSE_BYTES``——远程响应不再有
  无上限形态。
- 测试替身保持旧 ``get``/``post``/``request`` 调用形态，读完
  后按同一上限校验：生产路径恒为容器构造的真实 Client，
  替身只存在于测试。判定用精确类型（``type(client) is
  httpx.Client``）——``MagicMock(spec=httpx.Client)`` 能骗过
  ``isinstance``，实测 76 则既有测试因此走错路径。
- 状态码不由本模块判定：返回 ``LimitedResponse`` 带
  ``status_code`` / ``headers`` / ``content`` / ``text``，
  调用方需要时调 ``raise_for_status()``（304 等特殊状态先于
  抛错处理，口径与旧代码一致）。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import httpx

__all__ = [
    "DEFAULT_MAX_RESPONSE_BYTES",
    "LimitedResponse",
    "ResponseTooLargeError",
    "fetch_limited",
    "resolve_max_bytes",
]

# 调用方未给上限时的兜底：manifest / 注册表 / 条目正文的正常
# 体量在 1 MiB 量级（max_content_bytes 默认 1 MiB、注册表
# 1 MB），16 MiB 给大仓 manifest 与长文留足余量，同时把单次
# 响应内存钉死。
DEFAULT_MAX_RESPONSE_BYTES = 16 * 1024 * 1024

_CHUNK_SIZE = 64 * 1024


class ResponseTooLargeError(ValueError):
    """响应体超过上限。子类化 ValueError，使既有
    ``except (ValueError, ...)`` 解析失败处理原样吸收。"""

    def __init__(self, limit: int, observed: int) -> None:
        super().__init__(f"响应体超限: {observed} > {limit}")
        self.limit = limit
        self.observed = observed


def resolve_max_bytes(max_bytes: int) -> int:
    """``max_bytes <= 0``（未给上限）回落默认上限，永不无上限。"""
    return max_bytes if max_bytes > 0 else DEFAULT_MAX_RESPONSE_BYTES


@dataclass
class LimitedResponse:
    status_code: int
    headers: Any
    content: bytes
    text: str = ""
    _request: Any = field(default=None, repr=False)

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            response = httpx.Response(
                self.status_code, headers=self.headers, content=self.content
            )
            raise httpx.HTTPStatusError(
                f"HTTP {self.status_code}",
                request=self._request or httpx.Request("GET", "http://invalid"),
                response=response,
            )


def _decode_text(content: bytes, encoding: str | None) -> str:
    """与 ``httpx.Response.text`` 同口径解码：优先 content-type
    的 charset，无声明时 charset_normalizer 探测（httpx 同款
    依赖），再回落 utf-8；一律 replace 不抛错。不写 httpx
    私有 ``_content``（死面盘点 ADR-646 不许 write-only 私有
    属性，且私有字段跨版本不可靠）。"""
    if encoding:
        try:
            return content.decode(encoding, errors="replace")
        except LookupError:
            pass
    try:
        from charset_normalizer import from_bytes

        detected = from_bytes(content).best()
        if detected is not None:
            return str(detected)
    except Exception:  # noqa: BLE001 - 探测失败回落 utf-8
        pass
    return content.decode("utf-8", errors="replace")


def _declared_length(headers: Any) -> int:
    try:
        return int(headers.get("content-length", -1))
    except (AttributeError, TypeError, ValueError, OverflowError):
        return -1


def fetch_limited(
    client: Any,
    method: str,
    url: str,
    max_bytes: int = 0,
    *,
    request_style: bool = False,
    **kwargs: Any,
) -> LimitedResponse:
    """流式抓取并按上限截断拒绝，返回已物化的有限响应。

    超限抛 ``ResponseTooLargeError``；网络错误原样抛
    ``httpx.HTTPError``，与旧 ``client.get`` 口径一致。
    """
    limit = resolve_max_bytes(max_bytes)
    if type(client) is httpx.Client:
        with client.stream(method, url, **kwargs) as response:
            declared = _declared_length(response.headers)
            if declared > limit:
                raise ResponseTooLargeError(limit, declared)
            chunks: list[bytes] = []
            total = 0
            for chunk in response.iter_bytes(chunk_size=_CHUNK_SIZE):
                total += len(chunk)
                if total > limit:
                    raise ResponseTooLargeError(limit, total)
                chunks.append(chunk)
            content = b"".join(chunks)
            return LimitedResponse(
                status_code=response.status_code,
                headers=response.headers,
                content=content,
                text=_decode_text(content, response.encoding),
                _request=response.request,
            )
    # 测试替身路径：保持旧调用形态，读后按同一上限校验。
    verb = method.lower()
    caller = getattr(client, verb, None)
    if (
        not request_style
        and callable(caller)
        and verb in ("get", "post", "put", "delete", "head")
    ):
        response = caller(url, **kwargs)
    else:
        response = client.request(method=method, url=url, **kwargs)
    # 替身可能给 raise_for_status 配了抛错副作用（旧调用方第一步
    # 就是它），先行触发以保持既有测试语义；真实路径不在此抛。
    fake_raise = getattr(response, "raise_for_status", None)
    if callable(fake_raise):
        fake_raise()
    declared = _declared_length(getattr(response, "headers", None))
    if declared > limit:
        raise ResponseTooLargeError(limit, declared)
    content = response.content
    if not isinstance(content, (bytes, bytearray)):
        content = bytes(content)
    if len(content) > limit:
        raise ResponseTooLargeError(limit, len(content))
    text = getattr(response, "text", "")
    return LimitedResponse(
        status_code=int(getattr(response, "status_code", 200)),
        headers=getattr(response, "headers", {}),
        content=bytes(content),
        text=text if isinstance(text, str) else "",
        _request=getattr(response, "request", None),
    )
