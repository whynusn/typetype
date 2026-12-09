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
"""

from __future__ import annotations

import ipaddress
import re
import urllib.error
import urllib.request
from typing import Any
from urllib.parse import urljoin, urlsplit, urlunsplit

__all__ = [
    "DEFAULT_MAX_RESPONSE_BYTES",
    "MAX_REDIRECTS",
    "REDIRECT_STATUS_CODES",
    "RedirectPolicyError",
    "read_limited",
    "resolve_redirect",
    "strip_sensitive_headers",
    "urlopen_with_redirect_policy",
]

DEFAULT_MAX_RESPONSE_BYTES = 16 * 1024 * 1024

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


def read_limited(response: Any, max_bytes: int = 0) -> bytes | None:
    """有界读 urllib 响应体；超限返回 ``None``。

    只请求 ``limit + 1`` 字节：多出的 1 字节用来区分
    「恰好等于上限」与「超过上限」。测试替身的 ``read()``
    不接受参数时回落无参读后按同一上限校验（生产路径恒为
    真实 urllib 响应，替身只存在于测试）。
    """
    limit = max_bytes if max_bytes > 0 else DEFAULT_MAX_RESPONSE_BYTES
    try:
        raw = response.read(limit + 1)
    except TypeError:
        raw = response.read()
    if raw is None:
        return None
    if len(raw) > limit:
        return None
    return bytes(raw)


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
