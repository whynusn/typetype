"""远程响应体有界读取与受控重定向（ADR-663/665，零依赖内联）。

``ott_sdk`` 是零依赖纯核心，不能导入 ``utils.http_body``，
同口径在此内联：

- ``read_limited``：urllib 响应只读 ``上限 + 1`` 字节，超限
  返回 ``None``，不把整份远端 body 先读进内存再查大小
  （此前 ``response.read()`` 无参全量，注册表 1 MB / 条目
  上限都只是事后丢弃）。``max_bytes <= 0`` 回落默认上限，
  远程响应不再有无上限形态。
- 重定向策略（ADR-665）：此前 urllib 默认 opener 无条件跟随
  重定向——探针实测 https 可 302 降级 http、可跳
  ``127.0.0.1`` / ``169.254.169.254``、甚至 ``file:///etc/passwd``
  （fetch_text 会把本地文件当条目正文返回）；httpx 侧则
  ``follow_redirects=False`` 一律不跟随，文本抓取把 302 正文
  当内容（假成功）、JSON 抓取直接失败。收敛为受控跟随：
  最多 5 跳、仅 http/https、https 不降级、目标不带 userinfo、
  公网起始 URL 不得跳向私网/环回/链路本地字面量与 localhost
  （起始 URL 本身即私网字面量时视为用户自建 LAN 源，放行
  私网跳转）、跨 origin 剥离敏感与条件请求头。
  ``utils.http_body`` 内联同一口径，两处改动须同步。
- 总时长 deadline（ADR-666）：urllib 的 timeout 是单次读
  空闲超时，滴流（探针：空闲 0.5s、每 0.2s 送 1 字节，
  30 字节读满 6.0s 永不超时）可无限占用 worker。
  ``read_limited`` 改分块读（read1 优先，一次原始读即
  返回，不等凑满块）+ 逐块 deadline 检查（默认总时长
  30s，含调用方传入的同一 ``FetchDeadline`` 时连接/响应
  头阶段也计入），到期返回 ``None`` 与超限同口径；
  读前把底层 socket 空闲超时收紧到剩余量内（只收紧
  不放宽），停滞读在 deadline 处结束。
"""

from __future__ import annotations

import http.client
import inspect
import ipaddress
import itertools
import math
import re
import time
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

__all__ = [
    "DEFAULT_FETCH_DEADLINE_S",
    "DEFAULT_MAX_RESPONSE_BYTES",
    "FetchDeadline",
    "MAX_REDIRECTS",
    "REDIRECT_STATUS_CODES",
    "RedirectPolicyError",
    "read_limited",
    "resolve_deadline_s",
    "resolve_max_bytes",
    "resolve_redirect",
    "strip_sensitive_headers",
    "urlopen_with_redirect_policy",
]

DEFAULT_MAX_RESPONSE_BYTES = 16 * 1024 * 1024

# 与 utils.http_body 同口径（ADR-666）。
DEFAULT_FETCH_DEADLINE_S = 30.0

_CHUNK_SIZE = 64 * 1024


# ADR-724：与 utils.http_body（ADR-723）同口径同步——
# deadline 只认真数值（"5" 不强转），巨数钳界，inf / NaN /
# bool / 容器回落默认，永不无总时长 / 无上限响应体。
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


def resolve_max_bytes(max_bytes: int) -> int:
    """``max_bytes <= 0``（未给上限）回落默认上限，永不无上限。

    ADR-724：只认真 int / 整数值 float，bool / "5" / 2.5 /
    NaN / inf / 容器回落默认，巨数钳到 64 MiB 天花板
    （与 utils.http_body.resolve_max_bytes 同口径）。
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


class FetchDeadline:
    """一次抓取的总时长预算（与 utils.http_body 同口径）。

    调用方在 urlopen 前创建并传入 ``read_limited``，连接、
    重定向与读体共享同一预算；``remaining()`` 供收紧
    urlopen 的空闲 timeout。

    ADR-724：clock 非可调用回落 monotonic；clock 返回
    NaN / 非数值 / 抛错一律按已到期处理（fail-closed，
    NaN 比较恒假不得绕过 deadline 守卫）；``_end`` 事后
    被改毒化同样按到期。
    ADR-898：remaining() 钳到 total_s——(start+total)-now
    在 now==start（粗粒度单调钟）时浮点舍入可超总预算，
    剩余量永不大于总预算；total_s 事后毒化同样按到期。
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

    @property
    def expired(self) -> bool:
        return self.remaining() <= 0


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


def _shrink_socket_timeout(response: Any, remaining: float) -> None:
    """把底层 socket 空闲超时收紧到剩余量内（只收紧不放宽）。

    urllib 响应链：response.fp（BufferedReader）.raw
    （SocketIO）._sock；任一层取不到就跳过——逐块检查
    仍兜底，越界量小于一个空闲周期。
    """
    candidates = [response]
    fp = getattr(response, "fp", None)
    if fp is not None:
        candidates.append(fp)
        raw = getattr(fp, "raw", None)
        if raw is not None:
            candidates.append(raw)
            sock = getattr(raw, "_sock", None)
            if sock is not None:
                candidates.append(sock)
    clean_remaining = _finite_number(remaining)
    if clean_remaining is None or clean_remaining <= 0:
        return
    for obj in candidates:
        settimeout = getattr(obj, "settimeout", None)
        if not callable(settimeout):
            continue
        try:
            current = (
                obj.gettimeout() if callable(getattr(obj, "gettimeout", None)) else None
            )
            current_value = _finite_number(current)
            target = (
                clean_remaining
                if current_value is None or current_value < 0
                else min(current_value, clean_remaining)
            )
            if target > 0:
                settimeout(target)
        except Exception:  # noqa: BLE001 - 毒化 socket 替身跳过
            continue
        return


def _read_accepts_size(read: object) -> bool:
    """替身 read 是否接受位置参数（签名判定，不靠试错）。

    与 utils.file_read 同口径：旧口径靠捕获 TypeError 回落
    无参读，read 内部的 TypeError（真 bug）也被误当签名
    不符整流重读掩盖错误。签名可判时按签名走，内部
    TypeError 原样抛；签名不可判（C 实现）默认接受参数。
    """
    try:
        signature = inspect.signature(read)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return True
    return any(
        parameter.kind
        in (
            inspect.Parameter.POSITIONAL_ONLY,
            inspect.Parameter.POSITIONAL_OR_KEYWORD,
            inspect.Parameter.VAR_POSITIONAL,
        )
        for parameter in signature.parameters.values()
    )


def _budget_state(budget: Any) -> tuple[bool, float]:
    """读 deadline 状态：毒化（expired 非 bool / remaining
    非有限数值 / 访问抛错）一律按已到期 fail-closed。"""
    try:
        expired = budget.expired
        remaining = budget.remaining()
    except Exception:  # noqa: BLE001 - 毒化 deadline 按到期
        return True, 0.0
    clean = _finite_number(remaining)
    if not isinstance(expired, bool) or clean is None:
        return True, 0.0
    return expired or clean <= 0, clean


def read_limited(
    response: Any,
    max_bytes: int = 0,
    deadline_s: float | None = None,
    *,
    deadline: FetchDeadline | None = None,
) -> bytes | None:
    """有界读 urllib 响应体；超限或总时长到期返回 ``None``。

    分块读（read1 优先：一次原始读即返回，滴流下逐块
    检查 deadline；无 read1 回落 read(块大小)），只读
    ``limit + 1`` 字节区分「恰好等于上限」与「超过」。
    测试替身的 ``read()`` 不接受参数时回落无参读后按
    同一上限与 deadline 校验（生产路径恒为真实 urllib
    响应，替身只存在于测试）。本地文件对象同走此路，
    deadline 对本地读无实际约束（读速远高于预算）。

    ADR-724：max_bytes 经 resolve_max_bytes 清洗（inf /
    NaN 不再无界、bool / "5" 不冒充、巨数钳界）；response
    无可调用 read/read1、chunk 非 bytes-like（str / int /
    list[int] 不强转、None 不假空成功）、deadline 毒化
    一律返回 ``None`` fail-closed 不裸崩；chunk 超出所请
    尺寸且将越上限时不拷贝直接拒绝。替身签名按 inspect
    判定，read 内部 TypeError 原样抛不重读。
    """
    limit = resolve_max_bytes(max_bytes)
    budget = deadline if deadline is not None else FetchDeadline(deadline_s)
    try:
        read1 = getattr(response, "read1", None)
        read = getattr(response, "read", None)
    except Exception:  # noqa: BLE001 - 毒化 response 属性按失败
        return None
    if callable(read1) and not _read_accepts_size(read1):
        read1 = None
    if not callable(read1) and not callable(read):
        return None
    expired, _remaining = _budget_state(budget)
    if expired:
        return None
    if not callable(read1) and not _read_accepts_size(read):
        try:
            raw = read()
        except (TimeoutError, http.client.HTTPException):
            # ADR-759：坏 chunk / 提前断流的 IncompleteRead
            # 等协议异常与超时同口径按抓取失败，不裸崩。
            return None
        expired, _remaining = _budget_state(budget)
        if (
            expired
            or not isinstance(raw, (bytes, bytearray, memoryview))
            or len(raw) > limit
        ):
            return None
        return bytes(raw)
    want = limit + 1
    chunks: list[bytes] = []
    total = 0
    while total < want:
        expired, remaining = _budget_state(budget)
        if expired:
            return None
        _shrink_socket_timeout(response, remaining)
        size = min(_CHUNK_SIZE, want - total)
        try:
            chunk = read1(size) if callable(read1) else read(size)
        except http.client.HTTPException:
            # ADR-759：同上，协议异常按失败返回 None。
            return None
        except TimeoutError:
            # socket 空闲超时已被收紧到剩余量内，停滞/滴流
            # 在 deadline 处以超时收尾，与到期同口径。
            return None
        if not isinstance(chunk, (bytes, bytearray, memoryview)):
            return None
        if not chunk:
            break
        if len(chunk) > want - total:
            # 替身无视所请尺寸整份返回：已物化不可挽回，
            # 但不拷贝、不驻留，直接按超限拒绝。
            return None
        expired, _remaining = _budget_state(budget)
        if expired:
            return None
        chunks.append(bytes(chunk))
        total += len(chunk)
        if not callable(read1) and len(chunk) < size:
            # 无 read1 时 read(amt) 语义是凑满或 EOF
            # （http.client/本地文件同口径），短读即结束，
            # 不再多读一轮。
            break
    if total > limit:
        return None
    # ADR-759：Content-Length 声明未读满即 EOF 是截断，
    # 此前 read1 短读当正常结束、截断正文假成功返回。
    # HTTPResponse.length 为剩余声明字节；本地文件与
    # 替身无此属性或为 None 时不判定。chunked 截断走
    # IncompleteRead 已在上方吸收。
    try:
        remaining_declared = getattr(response, "length", None)
    except Exception:  # noqa: BLE001 - 毒化属性按未声明
        remaining_declared = None
    if (
        isinstance(remaining_declared, int)
        and not isinstance(remaining_declared, bool)
        and remaining_declared > 0
    ):
        return None
    return b"".join(chunks)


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
    """URL 形状：有界 str、无空白/控制字符/孤立代理。"""
    if not isinstance(value, str) or not value or len(value) > _MAX_URL_LEN:
        return None
    if any(
        ord(ch) <= 0x20 or ord(ch) == 0x7F or 0xD800 <= ord(ch) <= 0xDFFF
        for ch in value
    ):
        return None
    return value


def _clean_headers(headers: object) -> dict[str, str]:
    """headers 拷贝归一：dict 只留 str->str（有界扫描）。

    别名拷贝防调用方事后改 dict 回写；非 str 键/值丢弃
    不裸崩；其余形态回空 dict。dict 子类 items 覆写不
    采信，走 dict.items 本体。
    """
    if not isinstance(headers, dict):
        return {}
    return {
        key: value
        for key, value in itertools.islice(dict.items(headers), 256)
        if isinstance(key, str) and isinstance(value, str)
    }


def resolve_redirect(current_url: str, location: str, initial_url: str) -> str:
    """校验一跳重定向并返回绝对目标 URL；违规抛 RedirectPolicyError。

    ``initial_url`` 决定私网口径：起始即私网字面量（用户自建
    LAN 源）允许私网跳转；公网起始不得被服务器一跳带进内网。
    域名解析到私网（DNS rebinding）不在本纯判定内——与起始
    URL 同口径，只有规则解释器做 DNS pin（已知局限，ADR-665）。

    ADR-724：三入参只认有界 str（location=int / 十万字 /
    含空白控制字符/孤立代理一律 RedirectPolicyError，
    不裸崩不回显，与 utils.http_body 同口径）。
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

    ADR-724：headers 非 dict 回空、非 str 键/值丢弃不
    裸崩；URL 毒化按跨 origin 处理（fail-safe 剥离）。
    """
    cleaned = _clean_headers(headers)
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


class _PolicyRedirectHandler(urllib.request.HTTPRedirectHandler):
    """urllib 重定向 handler：每跳过策略，违规返回 None（→ HTTPError）。"""

    max_redirections = MAX_REDIRECTS
    max_repeats = MAX_REDIRECTS

    def __init__(self, initial_url: str) -> None:
        super().__init__()
        self._initial_url = initial_url

    def redirect_request(self, req, fp, code, msg, headers, newurl):  # noqa: ANN001, ANN202
        try:
            target = resolve_redirect(req.full_url, newurl, self._initial_url)
        except RedirectPolicyError:
            return None
        new_req = super().redirect_request(req, fp, code, msg, headers, target)
        if new_req is None:
            return None
        kept = strip_sensitive_headers(dict(new_req.headers), req.full_url, target)
        new_req.headers = {
            key: value
            for key, value in new_req.headers.items()
            if key.lower() in {name.lower() for name in kept}
        }
        return new_req


def urlopen_with_redirect_policy(url: str, timeout: float = 10):  # noqa: ANN202
    """urllib 抓取单点：仅 http/https 起始、受控跟随重定向。

    起始 URL 非 http(s)（file/ftp 等）直接抛 ValueError，
    调用方既有 ``except (OSError, ValueError, URLError)``
    按失败吸收；本地 file:// manifest 有独立读取路径，
    不经此函数。返回响应上下文管理器，口径同 urlopen。

    ADR-724：派发前校验——url 只认有界 http(s) str
    （含空白/控制字符/孤立代理、端口非法一律拒绝，不
    回显毒化值）；timeout 只认正有限真数值并钳界
    （"5" / NaN / inf / bool / None 不再无界阻塞）。
    """
    cleaned = _clean_url(url)
    if cleaned is None:
        raise ValueError(f"非 http(s) URL: {type(url).__name__}")
    parts = urlsplit(cleaned)
    if parts.scheme.lower() not in ("http", "https"):
        raise ValueError(f"非 http(s) URL: {parts.scheme}")
    if not parts.hostname:
        raise ValueError("URL 缺少 host")
    try:
        _ = parts.port
    except ValueError as exc:
        raise ValueError("URL 端口非法") from exc
    clean_timeout = _finite_number(timeout)
    if clean_timeout is None or clean_timeout <= 0:
        raise ValueError(f"timeout 非法: {type(timeout).__name__}")
    opener = urllib.request.build_opener(_PolicyRedirectHandler(cleaned))
    try:
        return opener.open(cleaned, timeout=min(clean_timeout, _MAX_DEADLINE_S))
    except http.client.HTTPException as exc:
        # ADR-759：坏状态行 / 超长头行 / 头数超限等协议
        # 异常不是 OSError，此前穿透调用方的
        # ``except (OSError, ValueError, URLError)`` 裸崩
        # worker。归一为 URLError 按抓取失败吸收；异常
        # 文本含服务器回显字节，不带入消息（防日志注入）。
        raise urllib.error.URLError("响应协议非法") from exc
