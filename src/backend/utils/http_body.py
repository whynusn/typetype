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
- 总时长 deadline（ADR-666）：httpx/urllib 的 timeout 都是
  单次读空闲超时，服务器以小于空闲超时的间隔滴流（探针：
  空闲 0.5s、每 0.2s 送 1 字节，30 字节读满 6.2s 且永不
  超时）即可无限占用 worker——字节上限只决定读多少，
  不决定读多久。本单点给每次抓取钉总时长（默认 30s，
  含全部重定向跳）：每跳把各阶段空闲超时收紧为
  min(原空闲, 剩余)，逐块检查，超限抛
  ``FetchDeadlineError``（httpx.TimeoutException 子类，
  既有超时处理原样吸收）。``deadline_s`` 非正/非有限回落
  默认——远程抓取不再有无总时长形态。候选 failover 的
  操作级总预算由调用方以剩余量逐个传入。
"""

from __future__ import annotations

import ipaddress
import math
import re
import time
import zlib
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

import httpx

__all__ = [
    "DEFAULT_FETCH_DEADLINE_S",
    "DEFAULT_MAX_RESPONSE_BYTES",
    "FetchDeadline",
    "FetchDeadlineError",
    "MAX_REDIRECTS",
    "REDIRECT_STATUS_CODES",
    "LimitedResponse",
    "RedirectPolicyError",
    "ResponseTooLargeError",
    "deadline_chunks",
    "fetch_limited",
    "iter_response_bytes",
    "resolve_deadline_s",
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

# 单次抓取总时长默认上限（含重定向跳）：OTT 面空闲超时 10s、
# 正常体量 ≤16 MiB，30s 对应约 4.5 Mbit/s 地板；AI/晴发文等
# 生成型面由调用方按其配置超时放宽（ApiClient）。
DEFAULT_FETCH_DEADLINE_S = 30.0


class FetchDeadlineError(httpx.TimeoutException):
    """总时长 deadline 到期（滴流/多跳累计）。

    子类化 httpx.TimeoutException，使既有
    ``except httpx.TimeoutException / HTTPError`` 超时处理
    原样吸收，按抓取失败计。
    """


def resolve_deadline_s(deadline_s: float | None) -> float:
    """非正/非有限/非数值的 deadline 回落默认，永不无上限。"""
    if isinstance(deadline_s, bool):
        return DEFAULT_FETCH_DEADLINE_S
    try:
        value = float(deadline_s)  # type: ignore[arg-type]
    except (TypeError, ValueError, OverflowError):
        return DEFAULT_FETCH_DEADLINE_S
    if not math.isfinite(value) or value <= 0:
        return DEFAULT_FETCH_DEADLINE_S
    return value


class FetchDeadline:
    """一次抓取（或一次多候选操作）的总时长预算。

    ``remaining()`` 供调用方把操作预算分给下一个候选；
    ``capped_timeout()`` 把 httpx 各阶段空闲超时收紧到
    剩余量内——停滞的读在 deadline 处结束而不是再等一个
    空闲周期，滴流则由逐块 ``check()`` 在首个越界块处
    结束（越界量小于一个滴流间隔）。
    """

    def __init__(
        self, deadline_s: float | None = None, *, clock: Any = time.monotonic
    ) -> None:
        self._clock = clock
        self._end = clock() + resolve_deadline_s(deadline_s)
        self.total_s = resolve_deadline_s(deadline_s)

    def remaining(self) -> float:
        return self._end - self._clock()

    def check(self) -> None:
        if self.remaining() <= 0:
            raise FetchDeadlineError(f"抓取总时长超限: > {self.total_s:g}s")

    def capped_timeout(self, base: Any) -> httpx.Timeout:
        """各阶段超时 = min(原空闲, 剩余)；原为 None（不限）
        时收紧为剩余。到期先抛 FetchDeadlineError。"""
        remaining = self.remaining()
        if remaining <= 0:
            raise FetchDeadlineError(f"抓取总时长超限: > {self.total_s:g}s")
        if isinstance(base, httpx.Timeout):
            phases = (base.connect, base.read, base.write, base.pool)
        elif base is None:
            phases = (None, None, None, None)
        else:
            phases = (base, base, base, base)
        capped = [
            remaining if phase is None else min(float(phase), remaining)
            for phase in phases
        ]
        return httpx.Timeout(
            connect=capped[0], read=capped[1], write=capped[2], pool=capped[3]
        )


def deadline_chunks(chunks: Any, deadline: FetchDeadline) -> Any:
    """逐块过 deadline 检查的迭代包装（iter_text 等逐 recv
    yield 的迭代器；iter_bytes(chunk_size=N) 会攒满 N 才
    yield，滴流下检查跑不到——字节面走 iter_response_bytes）。
    """
    for chunk in chunks:
        deadline.check()
        yield chunk


class _ZlibStage:
    """gzip/deflate 增量解码一阶段，输出块 ≤_CHUNK_SIZE。

    口径镜像 httpx 解码器（deflate 首试 zlib 包装、失败
    回落 raw deflate），但用 max_length 分片输出：64 KiB
    压缩块一次解出数十 MiB 时内存仍有界（ADR-663 口径）。
    """

    def __init__(self, encoding: str) -> None:
        self._encoding = encoding
        self._first = True
        wbits = zlib.MAX_WBITS | 16 if encoding == "gzip" else zlib.MAX_WBITS
        self._obj = zlib.decompressobj(wbits)

    def decode(self, data: bytes) -> list[bytes]:
        pieces: list[bytes] = []
        pending = data
        while pending:
            try:
                out = self._obj.decompress(pending, _CHUNK_SIZE)
            except zlib.error as exc:
                if self._encoding == "deflate" and self._first:
                    self._first = False
                    self._obj = zlib.decompressobj(-zlib.MAX_WBITS)
                    continue
                raise httpx.DecodingError(str(exc)) from exc
            self._first = False
            if out:
                pieces.append(out)
            pending = self._obj.unconsumed_tail
            if not out and not pending:
                break
        return pieces

    def flush(self) -> list[bytes]:
        try:
            out = self._obj.flush()
        except zlib.error as exc:
            raise httpx.DecodingError(str(exc)) from exc
        return [out] if out else []


def _prepend(first: Any, rest: Any) -> Any:
    yield first
    yield from rest


def iter_response_bytes(response: Any, deadline: FetchDeadline) -> Any:
    """逐原始块 yield 解码后字节，每块过 deadline 检查。

    不能用 ``response.iter_bytes(chunk_size=N)``：httpx
    ByteChunker 攒满 N 字节才 yield，滴流（探针：每 0.2s
    1 字节）下 deadline 检查在 EOF 前跑不到，总时长形同
    虚设。改走 ``iter_raw()``（逐 recv yield）+ 自带增量
    解码（identity/gzip/deflate 及多重编码，输出块有界）；
    br/zstd 等本环境无解码库的编码回落 httpx iter_bytes
    保持其原有报错口径（deadline 粒度随之降级，见 ADR-666）。
    """
    if type(response) is not httpx.Response:
        # 测试替身保持旧 iter_bytes 调用形态（生产恒为真实
        # Response）；deadline 逐块检查口径一致。
        yield from deadline_chunks(
            response.iter_bytes(chunk_size=_CHUNK_SIZE), deadline
        )
        return
    encoding = _header_value(getattr(response, "headers", None), "content-encoding")
    names = [name.strip().lower() for name in encoding.split(",") if name.strip()]
    stages: list[_ZlibStage] = []
    for name in reversed(names):
        if name in ("identity", ""):
            continue
        if name in ("gzip", "x-gzip"):
            stages.append(_ZlibStage("gzip"))
        elif name == "deflate":
            stages.append(_ZlibStage("deflate"))
        else:
            yield from deadline_chunks(
                response.iter_bytes(chunk_size=_CHUNK_SIZE), deadline
            )
            return
    try:
        raw_chunks = response.iter_raw()
        first_raw = next(raw_chunks, None)
    except httpx.StreamConsumed:
        # 已物化响应（MockTransport content= 形态）：内容已在
        # 内存，iter_bytes 直接切块，deadline 逐块检查即可。
        yield from deadline_chunks(
            response.iter_bytes(chunk_size=_CHUNK_SIZE), deadline
        )
        return
    if first_raw is not None:
        raw_chunks = _prepend(first_raw, raw_chunks)
    for raw in raw_chunks:
        deadline.check()
        pieces = [raw]
        for stage in stages:
            pieces = [out for piece in pieces for out in stage.decode(piece)]
        yield from pieces
    deadline.check()
    pieces = [b""]
    for stage in stages:
        pieces = [
            out
            for piece in pieces
            for out in (stage.decode(piece) if piece else []) + stage.flush()
        ]
    yield from pieces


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
    deadline_s: float | None = None,
    **kwargs: Any,
) -> LimitedResponse:
    """流式抓取并按上限截断拒绝，返回已物化的有限响应。

    超限抛 ``ResponseTooLargeError``；网络错误原样抛
    ``httpx.HTTPError``，与旧 ``client.get`` 口径一致。
    GET/HEAD 受控跟随重定向（ADR-665，见模块 docstring），
    违规/超跳数/环路抛 ``RedirectPolicyError``（ValueError）。
    """
    limit = resolve_max_bytes(max_bytes)
    deadline = FetchDeadline(deadline_s)
    verb_upper = method.upper()
    follow = verb_upper in ("GET", "HEAD")
    if type(client) is httpx.Client:
        try:
            current_url = url
            current_kwargs = dict(kwargs)
            visited = {url}
            for hop in range(MAX_REDIRECTS + 1):
                # 强制不让 Client 级 follow_redirects=True 绕过策略
                # （update_checker 旧自建 Client 即 True）。
                current_kwargs["follow_redirects"] = False
                # ADR-666：每跳空闲超时收紧到总时长剩余内，跳数
                # 累计耗时不重置预算。
                base_timeout = kwargs.get("timeout", client.timeout)
                current_kwargs["timeout"] = deadline.capped_timeout(base_timeout)
                with client.stream(
                    verb_upper, current_url, **current_kwargs
                ) as response:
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
                    deadline.check()
                    for chunk in iter_response_bytes(response, deadline):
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
        except httpx.TimeoutException as exc:
            # 空闲超时已被收紧到剩余量内：停滞读在 deadline
            # 处以 ReadTimeout 收尾，归一为 FetchDeadlineError
            # （ConnectTimeout 等提前触发的空闲超时不转换）。
            if not isinstance(exc, FetchDeadlineError) and deadline.remaining() <= 0.1:
                raise FetchDeadlineError(
                    f"抓取总时长超限: > {deadline.total_s:g}s"
                ) from exc
            raise
    # 测试替身路径：保持旧调用形态，读后按同一上限校验；
    # 重定向口径与真实路径一致（替身返回 302+Location 时
    # 以同一策略跟随，旧替身只回 200 不受影响）。
    verb = method.lower()
    current_url = url
    current_kwargs = dict(kwargs)
    visited = {url}
    for hop in range(MAX_REDIRECTS + 1):
        deadline.check()
        caller = getattr(client, verb, None)
        if (
            not request_style
            and callable(caller)
            and verb in ("get", "post", "put", "delete", "head")
        ):
            response = caller(current_url, **current_kwargs)
        else:
            response = client.request(method=method, url=current_url, **current_kwargs)
        deadline.check()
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
