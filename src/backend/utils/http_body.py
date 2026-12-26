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


# ADR-723：deadline 只认真数值（"5" 不强转），巨数钳界
# （现有调用方最大 300s 操作预算，钳 3600 留足余量），
# inf / NaN / bool / 容器回落默认——永不无总时长。
_MAX_DEADLINE_S = 3600.0
_MAX_RESPONSE_BYTES_CEILING = 64 * 1024 * 1024
_MAX_URL_LEN = 16384


def _finite_number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except (OverflowError, ValueError):
        return None
    return number if math.isfinite(number) else None


def resolve_deadline_s(deadline_s: float | None) -> float:
    """非正/非有限/非数值的 deadline 回落默认，永不无上限。"""
    value = _finite_number(deadline_s)
    if value is None or value <= 0:
        return DEFAULT_FETCH_DEADLINE_S
    return min(value, _MAX_DEADLINE_S)


class FetchDeadline:
    """一次抓取（或一次多候选操作）的总时长预算。

    ``remaining()`` 供调用方把操作预算分给下一个候选；
    ``capped_timeout()`` 把 httpx 各阶段空闲超时收紧到
    剩余量内——停滞的读在 deadline 处结束而不是再等一个
    空闲周期，滴流则由逐块 ``check()`` 在首个越界块处
    结束（越界量小于一个滴流间隔）。

    ADR-723：clock 非可调用回落 monotonic；clock 返回
    NaN / 非数值 / 抛错一律按已到期处理（fail-closed，
    NaN 比较恒假不得绕过 deadline 守卫）。
    ADR-898：remaining() 钳到 total_s——(start+total)-now
    在 now==start（粗粒度单调钟）时浮点舍入可超总预算
    （Windows CI 实测 30.000000000000057），剩余量永不
    大于总预算；_end/total_s 事后毒化同样按到期。
    """

    def __init__(
        self, deadline_s: float | None = None, *, clock: Any = time.monotonic
    ) -> None:
        self._clock = clock if callable(clock) else time.monotonic
        self.total_s = resolve_deadline_s(deadline_s)
        start = self._now()
        self._end = None if start is None else start + self.total_s

    def _now(self) -> float | None:
        try:
            return _finite_number(self._clock())
        except Exception:  # noqa: BLE001 - 毒化 clock 按到期
            return None

    def remaining(self) -> float:
        end = _finite_number(getattr(self, "_end", None))
        total = _finite_number(getattr(self, "total_s", None))
        if end is None or total is None or total <= 0:
            return 0.0
        now = self._now()
        if now is None:
            return 0.0
        return min(total, end - now)

    def check(self) -> None:
        if self.remaining() <= 0:
            raise FetchDeadlineError(f"抓取总时长超限: > {self.total_s:g}s")

    def capped_timeout(self, base: Any) -> httpx.Timeout:
        """各阶段超时 = min(原空闲, 剩余)；原为 None（不限）
        时收紧为剩余。到期先抛 FetchDeadlineError。

        ADR-723：base / 各阶段毒化（"5" / NaN / bool / 容器 /
        负数）按不限处理收紧为剩余，不强转、不裸崩；巨数
        被剩余量钳住。
        """
        remaining = self.remaining()
        if remaining <= 0:
            raise FetchDeadlineError(f"抓取总时长超限: > {self.total_s:g}s")
        if isinstance(base, httpx.Timeout):
            phases = (base.connect, base.read, base.write, base.pool)
        elif base is None:
            phases = (None, None, None, None)
        else:
            phases = (base, base, base, base)
        capped = []
        for phase in phases:
            value = _finite_number(phase)
            if value is None or value < 0:
                capped.append(remaining)
            else:
                capped.append(min(value, remaining))
        return httpx.Timeout(
            connect=capped[0], read=capped[1], write=capped[2], pool=capped[3]
        )


def deadline_chunks(chunks: Any, deadline: FetchDeadline) -> Any:
    """逐块过 deadline 检查的迭代包装（iter_text 等逐 recv
    yield 的迭代器；iter_bytes(chunk_size=N) 会攒满 N 才
    yield，滴流下检查跑不到——字节面走 iter_response_bytes）。

    ADR-723：chunks 整串 / dict（逐字 / 逐键迭代）与
    deadline 毒化在产出首块前拒绝，不静默误读。
    """
    if chunks is None or isinstance(chunks, (str, bytes, dict)):
        raise ValueError(f"chunks 非法: {type(chunks).__name__}")
    if not callable(getattr(deadline, "check", None)):
        raise ValueError(f"deadline 非法: {type(deadline).__name__}")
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
    if not callable(getattr(deadline, "check", None)):
        raise ValueError(f"deadline 非法: {type(deadline).__name__}")
    if type(response) is not httpx.Response:
        if not callable(getattr(response, "iter_bytes", None)):
            raise ValueError(f"response 非法: {type(response).__name__}")
        # 测试替身保持旧 iter_bytes 调用形态（生产恒为真实
        # Response）；deadline 逐块检查口径一致。
        for chunk in deadline_chunks(
            response.iter_bytes(chunk_size=_CHUNK_SIZE), deadline
        ):
            if not isinstance(chunk, (bytes, bytearray, memoryview)):
                raise ValueError(f"响应 chunk 非法: {type(chunk).__name__}")
            yield bytes(chunk)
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
    """``max_bytes <= 0``（未给上限）回落默认上限，永不无上限。

    ADR-723：只认真 int / 整数值 float，bool / "5" / 2.5 /
    NaN / inf / 容器回落默认，巨数钳到 64 MiB 天花板。
    """
    if isinstance(max_bytes, bool) or not isinstance(max_bytes, (int, float)):
        return DEFAULT_MAX_RESPONSE_BYTES
    if isinstance(max_bytes, float) and (
        not math.isfinite(max_bytes) or not max_bytes.is_integer()
    ):
        return DEFAULT_MAX_RESPONSE_BYTES
    number = int(max_bytes)
    if number <= 0:
        return DEFAULT_MAX_RESPONSE_BYTES
    return min(number, _MAX_RESPONSE_BYTES_CEILING)


def _clean_status(value: object) -> int | None:
    """状态码只认 100..599 真 int（整数值 float 认，JS 数字）。"""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        number = value
    elif isinstance(value, float) and math.isfinite(value) and value.is_integer():
        number = int(value)
    else:
        return None
    return number if 100 <= number <= 599 else None


def _clean_headers(headers: object) -> Any:
    """headers 拷贝归一：dict 只留 str->str，httpx.Headers 原样。

    别名拷贝防调用方事后改 dict 回写响应；非 str 键/值丢弃
    不裸崩；其余形态回空 dict。
    """
    if isinstance(headers, httpx.Headers):
        return headers
    if isinstance(headers, dict):
        return {
            key: value
            for key, value in list(headers.items())[:256]
            if isinstance(key, str) and isinstance(value, str)
        }
    return {}


@dataclass
class LimitedResponse:
    status_code: int
    headers: Any
    content: bytes
    text: str = ""
    _request: Any = field(default=None, repr=False)

    def __post_init__(self) -> None:
        # ADR-723：毒化字段构造时归一——status 非法记 599
        # （raise_for_status 必抛，不假成功）；content 非
        # bytes-like 回空字节（不强转 list[int] / int）；
        # text 非 str 由 content 解码派生；headers 拷贝。
        status = _clean_status(self.status_code)
        self.status_code = status if status is not None else 599
        self.headers = _clean_headers(self.headers)
        if isinstance(self.content, (bytes, bytearray, memoryview)):
            self.content = bytes(self.content)
        else:
            self.content = b""
        if not isinstance(self.text, str):
            self.text = self.content.decode("utf-8", errors="replace")

    def raise_for_status(self) -> None:
        # ADR-665：未被跟随的 3xx（无 Location / 非 GET/HEAD /
        # 300·305·306）不是成功——此前只抛 >=400，文本抓取把
        # 302 正文当内容。304 例外：manifest 条件请求口径不变。
        # ADR-723：status 事后被改毒化同样按失败抛，不裸崩。
        status = _clean_status(self.status_code)
        if status is None:
            status = 599
            self.status_code = 599
        if status >= 400 or (300 <= status < 400 and status != 304):
            content = (
                bytes(self.content)
                if isinstance(self.content, (bytes, bytearray, memoryview))
                else b""
            )
            response = httpx.Response(
                status, headers=_clean_headers(self.headers), content=content
            )
            raise httpx.HTTPStatusError(
                f"HTTP {status}",
                request=self._request or httpx.Request("GET", "http://invalid"),
                response=response,
            )


def _decode_text(content: bytes, encoding: str | None) -> str:
    """与 ``httpx.Response.text`` 同口径解码：优先 content-type
    的 charset，无声明时 charset_normalizer 探测（httpx 同款
    依赖），再回落 utf-8；一律 replace 不抛错。不写 httpx
    私有 ``_content``（死面盘点 ADR-646 不许 write-only 私有
    属性，且私有字段跨版本不可靠）。"""
    if isinstance(encoding, str) and encoding:
        try:
            return content.decode(encoding, errors="replace")
        except (LookupError, ValueError):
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
        raw = headers.get("content-length", -1)
    except Exception:  # noqa: BLE001 - 毒化 headers 按未声明
        return -1
    if isinstance(raw, bool):
        return -1
    if isinstance(raw, int):
        return raw if 0 <= raw <= 10**18 else -1
    if isinstance(raw, str) and re.fullmatch(r"\d{1,19}", raw.strip()):
        return int(raw.strip())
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


def _clean_url(value: object) -> str | None:
    """URL 形状：有界 str、无空白/控制字符/孤立代理。

    ADR-759：孤立代理此前漏检（ott_sdk 侧 ADR-724 已
    拒），带代理的主机名进 httpx 后抛 InvalidURL
    （非 HTTPError/ValueError）穿透调用方。
    """
    if not isinstance(value, str) or not value or len(value) > _MAX_URL_LEN:
        return None
    if any(
        ord(ch) <= 0x20 or ord(ch) == 0x7F or 0xD800 <= ord(ch) <= 0xDFFF
        for ch in value
    ):
        return None
    return value


def resolve_redirect(current_url: str, location: str, initial_url: str) -> str:
    """校验一跳重定向并返回绝对目标 URL；违规抛 RedirectPolicyError。

    ``initial_url`` 决定私网口径：起始即私网字面量（用户自建
    LAN 源）允许私网跳转；公网起始不得被服务器一跳带进内网。
    域名解析到私网（DNS rebinding）不在本纯判定内——与起始
    URL 同口径，只有规则解释器做 DNS pin（已知局限，ADR-665）。

    ADR-723：三入参只认有界 str（location=int / 十万字 /
    含空白控制字符一律 RedirectPolicyError，不裸崩不回显）。
    """
    current_clean = _clean_url(current_url)
    initial_clean = _clean_url(initial_url)
    if current_clean is None or initial_clean is None:
        raise RedirectPolicyError("重定向起始 URL 非法")
    if not isinstance(location, str) or not location.strip():
        raise RedirectPolicyError("重定向缺少 Location")
    location_clean = _clean_url(location.strip())
    if location_clean is None:
        raise RedirectPolicyError("重定向 Location 非法")
    target = urljoin(current_clean, location_clean)
    if len(target) > _MAX_URL_LEN:
        raise RedirectPolicyError("重定向目标过长")
    current = urlsplit(current_clean)
    initial = urlsplit(initial_clean)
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
    """跨 origin 时剥离敏感/条件头；同 origin 原样返回副本。

    ADR-723：headers 非 dict 回空、非 str 键/值丢弃不裸崩；
    URL 毒化按跨 origin 处理（fail-safe 剥离敏感头）。
    """
    cleaned = _clean_headers(headers)
    if not isinstance(cleaned, dict):
        cleaned = dict(cleaned)
    current_clean = _clean_url(current_url)
    target_clean = _clean_url(target_url)
    if (
        current_clean is not None
        and target_clean is not None
        and _origin(urlsplit(current_clean)) == _origin(urlsplit(target_clean))
    ):
        return cleaned
    return {
        key: value
        for key, value in cleaned.items()
        if key.lower() not in _SENSITIVE_HEADERS
    }


def _header_value(headers: Any, name: str) -> str:
    try:
        value = headers.get(name, "")
    except Exception:  # noqa: BLE001 - 毒化 headers 按缺失
        value = ""
    if isinstance(value, str) and value:
        return value[:_MAX_URL_LEN]
    # 替身 dict 可能用 Title-Case 键；真实 httpx Headers 大小写不敏感。
    try:
        items = list(headers.items())[:256]
    except Exception:  # noqa: BLE001
        return ""
    for key, item in items:
        if isinstance(key, str) and key.lower() == name and isinstance(item, str):
            return item[:_MAX_URL_LEN]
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

    ADR-723：派发前校验——method 只认字母 token、url 只认
    有界 http(s) str、request_style 只认真 True、headers
    只认 str->str dict、timeout 毒化拒绝；任一非法在发出
    请求之前 ValueError，毒化入参不先派发再崩。回包
    status / content 毒化同样干净拒绝（content=5 不变零
    字节假成功、list[int] 不强转）。
    """
    if not isinstance(method, str) or not re.fullmatch(r"[A-Za-z]{1,16}", method):
        raise ValueError(f"method 非法: {type(method).__name__}")
    cleaned_url = _clean_url(url)
    if cleaned_url is None:
        raise ValueError(f"url 非法: {type(url).__name__}")
    url_parts = urlsplit(cleaned_url)
    if url_parts.scheme.lower() not in ("http", "https") or not url_parts.hostname:
        raise ValueError("url 非法: 须为 http(s) 且带 host")
    try:
        _ = url_parts.port
    except ValueError as exc:
        raise ValueError("url 非法: 端口非法") from exc
    url = cleaned_url
    request_style = request_style is True
    if "headers" in kwargs and kwargs["headers"] is not None:
        headers_arg = kwargs["headers"]
        if not isinstance(headers_arg, dict) or any(
            not isinstance(k, str) or not isinstance(v, str)
            for k, v in list(headers_arg.items())[:256]
        ):
            raise ValueError("headers 非法: 须为 str->str dict")
        kwargs = {**kwargs, "headers": dict(headers_arg)}
    if "timeout" in kwargs:
        timeout_arg = kwargs["timeout"]
        if timeout_arg is not None and not isinstance(timeout_arg, httpx.Timeout):
            timeout_value = _finite_number(timeout_arg)
            if timeout_value is None or timeout_value < 0:
                raise ValueError("timeout 非法")
    if (
        type(client) is not httpx.Client
        and not callable(getattr(client, "request", None))
        and not callable(getattr(client, method.lower(), None))
    ):
        raise ValueError(f"client 非法: {type(client).__name__}")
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
        except (httpx.InvalidURL, UnicodeError) as exc:
            # ADR-759：IDNA 非法主机名等仍可能在此抛
            # InvalidURL（plain Exception），归一为
            # ValueError 与既有 url 非法口径一致，调用方
            # ``except ValueError`` 原样吸收；不回显原值。
            raise ValueError("url 非法: IDNA/URL 解析失败") from exc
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
        status = _clean_status(getattr(response, "status_code", 200))
        if status is None:
            raise ValueError("响应 status_code 非法")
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
        content = getattr(response, "content", None)
        if not isinstance(content, (bytes, bytearray, memoryview)):
            raise ValueError(f"响应 content 非法: {type(content).__name__}")
        content = bytes(content)
        fake_raise = getattr(response, "raise_for_status", None)
        if callable(fake_raise):
            fake_raise()
        declared = _declared_length(getattr(response, "headers", None))
        if declared > limit:
            raise ResponseTooLargeError(limit, declared)
        if len(content) > limit:
            raise ResponseTooLargeError(limit, len(content))
        text = getattr(response, "text", "")
        return LimitedResponse(
            status_code=status,
            headers=getattr(response, "headers", {}),
            content=content,
            text=text if isinstance(text, str) else _decode_text(content, None),
            _request=getattr(response, "request", None),
        )
    raise RedirectPolicyError(f"重定向超过 {MAX_REDIRECTS} 跳")
