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

import ipaddress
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
    "resolve_redirect",
    "strip_sensitive_headers",
    "urlopen_with_redirect_policy",
]

DEFAULT_MAX_RESPONSE_BYTES = 16 * 1024 * 1024

# 与 utils.http_body 同口径（ADR-666）。
DEFAULT_FETCH_DEADLINE_S = 30.0

_CHUNK_SIZE = 64 * 1024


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
    """一次抓取的总时长预算（与 utils.http_body 同口径）。

    调用方在 urlopen 前创建并传入 ``read_limited``，连接、
    重定向与读体共享同一预算；``remaining()`` 供收紧
    urlopen 的空闲 timeout。
    """

    def __init__(
        self, deadline_s: float | None = None, *, clock: Any = time.monotonic
    ) -> None:
        self._clock = clock
        self.total_s = resolve_deadline_s(deadline_s)
        self._end = clock() + self.total_s

    def remaining(self) -> float:
        return self._end - self._clock()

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
    for obj in candidates:
        settimeout = getattr(obj, "settimeout", None)
        if not callable(settimeout):
            continue
        try:
            current = (
                obj.gettimeout() if callable(getattr(obj, "gettimeout", None)) else None
            )
            target = remaining if current is None else min(float(current), remaining)
            if target > 0:
                settimeout(target)
        except (OSError, TypeError, ValueError, OverflowError):
            continue
        return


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
    """
    limit = max_bytes if max_bytes > 0 else DEFAULT_MAX_RESPONSE_BYTES
    budget = deadline if deadline is not None else FetchDeadline(deadline_s)
    want = limit + 1
    chunks: list[bytes] = []
    total = 0
    read1 = getattr(response, "read1", None)
    while total < want:
        if budget.expired:
            return None
        _shrink_socket_timeout(response, budget.remaining())
        size = min(_CHUNK_SIZE, want - total)
        try:
            chunk = read1(size) if callable(read1) else response.read(size)
        except TimeoutError:
            # socket 空闲超时已被收紧到剩余量内，停滞/滴流
            # 在 deadline 处以超时收尾，与到期同口径。
            return None
        except TypeError:
            raw = response.read()
            if raw is None or budget.expired or len(raw) > limit:
                return None
            return bytes(raw)
        if not chunk:
            break
        if budget.expired:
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
    """
    parts = urlsplit(url) if isinstance(url, str) else None
    if parts is None or parts.scheme.lower() not in ("http", "https"):
        raise ValueError(f"非 http(s) URL: {url!r}")
    if not parts.hostname:
        raise ValueError(f"URL 缺少 host: {url!r}")
    opener = urllib.request.build_opener(_PolicyRedirectHandler(url))
    return opener.open(url, timeout=timeout)
