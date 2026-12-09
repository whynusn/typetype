"""远程响应体流式上限与受控重定向单点（ADR-663/665）。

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
- 重定向（ADR-665）：此前生产 Client ``follow_redirects=False``
  一律不跟随——文本抓取把 302 正文当内容返回（假成功）、
  JSON 抓取直接失败，urllib 侧却无条件跟随（可降级/跳内网/
  跳 file://）。本单点改为受控跟随：GET/HEAD 最多 5 跳、
  仅 http/https、https 不降级、目标不带 userinfo、公网起始
  不得跳向私网字面量/localhost（起始即私网字面量视为用户
  自建 LAN 源放行）、跨 origin 剥离敏感与条件头、环路拒绝；
  非 GET/HEAD 不跟随（带凭据 POST 的跳转语义由调用方决定，
  3xx 经 ``raise_for_status`` 按失败计）。每跳强制
  ``follow_redirects=False``，不让 Client 级 True 绕过策略。
  ``ott_sdk.http_body`` 内联同一口径，两处改动须同步。
"""

from __future__ import annotations

import ipaddress
import re
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

__all__ = [
    "DEFAULT_MAX_RESPONSE_BYTES",
    "MAX_REDIRECTS",
    "REDIRECT_STATUS_CODES",
    "LimitedResponse",
    "RedirectPolicyError",
    "ResponseTooLargeError",
    "fetch_limited",
    "resolve_max_bytes",
    "resolve_redirect",
    "strip_sensitive_headers",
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
        # ADR-665：未被跟随的 3xx（无 Location / 非 GET/HEAD /
        # 300·305·306）不是成功——此前只抛 >=400，文本抓取把
        # 302 正文当内容。304 例外：manifest 条件请求口径不变。
        if self.status_code >= 400 or (
            300 <= self.status_code < 400 and self.status_code != 304
        ):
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


MAX_REDIRECTS = 5
REDIRECT_STATUS_CODES = frozenset({301, 302, 303, 307, 308})

# 跨 origin 跳转时剥离：凭据头不得泄漏给跳转目标站；条件头
# （ETag/Last-Modified）是原 origin 的缓存校验语义，带过去
# 只会换来错误 304 或把缓存标识暴露给第三方。
_SENSITIVE_HEADERS = frozenset(
    {
        "authorization",
        "cookie",
        "proxy-authorization",
        "x-api-key",
        "api-key",
        "if-none-match",
        "if-modified-since",
    }
)

_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


class RedirectPolicyError(ValueError):
    """重定向目标违反策略（降级/私网/非 http(s)/超跳数等）。

    子类化 ValueError，使既有 ``except (ValueError, ...)``
    解析失败处理原样吸收，按抓取失败计。
    """


def _numeric_ip_literal(hostname: str) -> int | None:
    """非点分 IPv4 字面量（2130706433 / 0x7f000001 / 017700000001）。

    与 ``ott_sdk.rule.parse_numeric_ip_literal`` 同口径内联，
    避免 http_body 反向依赖 rule 的其余判定面。
    """
    if re.fullmatch(r"0[xX][0-9a-fA-F]+", hostname):
        base = 16
    elif re.fullmatch(r"0[0-7]+", hostname):
        base = 8
    elif re.fullmatch(r"[1-9]\d*", hostname):
        base = 10
    else:
        return None
    try:
        value = int(hostname, base)
    except ValueError:
        return None
    return value if 0 <= value <= 0xFFFFFFFF else None


def _is_blocked_literal_host(hostname: str) -> bool:
    """host 是否为私网/环回/保留等字面量或 localhost 名。"""
    host = hostname.lower().rstrip(".")
    if host in ("localhost", "localhost.localdomain") or host.endswith(".localhost"):
        return True
    numeric = _numeric_ip_literal(host)
    addr: ipaddress.IPv4Address | ipaddress.IPv6Address | None
    if numeric is not None:
        addr = ipaddress.ip_address(numeric)
    else:
        try:
            addr = ipaddress.ip_address(host)
        except ValueError:
            return False
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return bool(
        addr.is_private
        or addr.is_loopback
        or addr.is_reserved
        or addr.is_link_local
        or addr.is_unspecified
        or addr.is_multicast
        or (isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT_NETWORK)
    )


def _origin(parts: Any) -> tuple[str, str, int | None]:
    try:
        port = parts.port
    except ValueError:
        port = -1
    if port is None:
        port = 443 if parts.scheme == "https" else 80
    return (parts.scheme.lower(), (parts.hostname or "").lower(), port)


def resolve_redirect(current_url: str, location: str, initial_url: str) -> str:
    """校验一跳重定向并返回绝对目标 URL；违规抛 RedirectPolicyError。

    ``initial_url`` 决定私网口径：起始即私网字面量（用户自建
    LAN 源）允许私网跳转；公网起始不得被服务器一跳带进内网。
    域名解析到私网（DNS rebinding）不在本纯判定内——与起始
    URL 同口径，只有规则解释器做 DNS pin（已知局限，ADR-665）。
    """
    if not location or not location.strip():
        raise RedirectPolicyError("重定向缺少 Location")
    target = urljoin(current_url, location.strip())
    current = urlsplit(current_url)
    initial = urlsplit(initial_url)
    parts = urlsplit(target)
    if parts.scheme.lower() not in ("http", "https"):
        raise RedirectPolicyError(f"重定向 scheme 非 http(s): {parts.scheme}")
    if current.scheme.lower() == "https" and parts.scheme.lower() != "https":
        raise RedirectPolicyError("重定向 https 降级被拒绝")
    if parts.username or parts.password:
        raise RedirectPolicyError("重定向目标带 userinfo 被拒绝")
    if not parts.hostname:
        raise RedirectPolicyError("重定向目标缺少 host")
    try:
        _ = parts.port
    except ValueError as exc:
        raise RedirectPolicyError("重定向目标端口非法") from exc
    initial_private = _is_blocked_literal_host(initial.hostname or "")
    if not initial_private and _is_blocked_literal_host(parts.hostname):
        raise RedirectPolicyError("重定向跳向私网/环回字面量被拒绝")
    # fragment 不发往服务器，去掉后也让环路检测口径稳定。
    return urlunsplit(
        (parts.scheme.lower(), parts.netloc, parts.path or "/", parts.query, "")
    )


def strip_sensitive_headers(
    headers: dict[str, str], current_url: str, target_url: str
) -> dict[str, str]:
    """跨 origin 时剥离敏感/条件头；同 origin 原样返回副本。"""
    if _origin(urlsplit(current_url)) == _origin(urlsplit(target_url)):
        return dict(headers)
    return {
        key: value
        for key, value in headers.items()
        if key.lower() not in _SENSITIVE_HEADERS
    }


def _header_value(headers: Any, name: str) -> str:
    try:
        value = headers.get(name, "")
    except AttributeError:
        return ""
    if value:
        return str(value)
    # 替身 dict 可能用 Title-Case 键；真实 httpx Headers 大小写不敏感。
    try:
        for key, item in headers.items():
            if str(key).lower() == name:
                return str(item)
    except AttributeError:
        pass
    return ""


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
    GET/HEAD 受控跟随重定向（ADR-665，见模块 docstring），
    违规/超跳数/环路抛 ``RedirectPolicyError``（ValueError）。
    """
    limit = resolve_max_bytes(max_bytes)
    verb_upper = method.upper()
    follow = verb_upper in ("GET", "HEAD")
    if type(client) is httpx.Client:
        current_url = url
        current_kwargs = dict(kwargs)
        visited = {url}
        for hop in range(MAX_REDIRECTS + 1):
            # 强制不让 Client 级 follow_redirects=True 绕过策略
            # （update_checker 旧自建 Client 即 True）。
            current_kwargs["follow_redirects"] = False
            with client.stream(verb_upper, current_url, **current_kwargs) as response:
                location = _header_value(response.headers, "location")
                if (
                    follow
                    and response.status_code in REDIRECT_STATUS_CODES
                    and location
                ):
                    if hop >= MAX_REDIRECTS:
                        raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
                    target = resolve_redirect(current_url, location, url)
                    if target in visited:
                        raise RedirectPolicyError("重定向环路被拒绝")
                    visited.add(target)
                    headers = current_kwargs.get("headers")
                    if isinstance(headers, dict):
                        current_kwargs["headers"] = strip_sensitive_headers(
                            headers, current_url, target
                        )
                    # params/请求体只属于首跳，Location 已是完整目标。
                    for key in ("params", "json", "data", "files", "content"):
                        current_kwargs.pop(key, None)
                    current_url = target
                    continue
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
        raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
    # 测试替身路径：保持旧调用形态，读后按同一上限校验；
    # 重定向口径与真实路径一致（替身返回 302+Location 时
    # 以同一策略跟随，旧替身只回 200 不受影响）。
    verb = method.lower()
    current_url = url
    current_kwargs = dict(kwargs)
    visited = {url}
    for hop in range(MAX_REDIRECTS + 1):
        caller = getattr(client, verb, None)
        if (
            not request_style
            and callable(caller)
            and verb in ("get", "post", "put", "delete", "head")
        ):
            response = caller(current_url, **current_kwargs)
        else:
            response = client.request(method=method, url=current_url, **current_kwargs)
        status = int(getattr(response, "status_code", 200))
        location = _header_value(getattr(response, "headers", None), "location")
        if follow and status in REDIRECT_STATUS_CODES and location:
            if hop >= MAX_REDIRECTS:
                raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
            target = resolve_redirect(current_url, location, url)
            if target in visited:
                raise RedirectPolicyError("重定向环路被拒绝")
            visited.add(target)
            headers = current_kwargs.get("headers")
            if isinstance(headers, dict):
                current_kwargs["headers"] = strip_sensitive_headers(
                    headers, current_url, target
                )
            for key in ("params", "json", "data", "files", "content"):
                current_kwargs.pop(key, None)
            current_url = target
            continue
        # 替身可能给 raise_for_status 配了抛错副作用（旧调用方
        # 第一步就是它），先行触发以保持既有测试语义；
        # 真实路径不在此抛。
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
            status_code=status,
            headers=getattr(response, "headers", {}),
            content=bytes(content),
            text=text if isinstance(text, str) else "",
            _request=getattr(response, "request", None),
        )
    raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
