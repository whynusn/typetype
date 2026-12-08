"""ott-script 下载校验纯核心（Phase 3b-part17）。

原属 ``integration/ott_script_client.py`` 的纯计算段，原样迁移，
判定逻辑、容错口径与返回形状零改动：

- 脚本缓存键：``script_cache_key``（URL 的 UTF-8 sha256 前 16
  位 hex，加 ``script-`` 前缀）；
- 下载 URL 最小校验：``validate_script_url``（仅 http/https，
  host 非内网 IP 字面量；域名形式放行，公网性由 manifest
  审核保证——本地实现，不复用规则解释器的 ``validate_url``，
  后者做 DNS 解析且限 80/443 端口，下载路径不需要这么重，
  也避免测试依赖真实 DNS）；
- 期望 checksum 归一化与比对：``normalize_expected_checksum``
  （容忍 ``sha256:`` 前缀与大小写，返回小写 hex）、
  ``checksum_matches``（期望为空视为放行）；
- 流式下载字节累计与超限拒绝（Phase 3b-part21）：
  ``accumulate_script_text``（按 UTF-8 编码后字节数累计，
  超过上限即抛 ``ScriptTooLargeError``，与 part14 的静默截断
  语义不同——脚本下载超限是拒绝整次下载，不是截断后执行）。

不含网络下载、缓存读写、AST 检查与沙箱执行：httpx 流式
请求本身、TTL/原子写/离线回退与子进程沙箱仍在调用方。
"""

from __future__ import annotations

import hashlib
import ipaddress
from collections.abc import Iterable
from urllib.parse import urlparse

# CGNAT 共享地址空间（RFC 6598，100.64.0.0/10），不在 ipaddress.is_private
# 覆盖内；与规则解释器的 URL 拦截策略对齐，显式拦截。
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


def script_cache_key(url: str) -> str:
    """脚本缓存键：URL sha256 前 16 位 hex，加 ``script-`` 前缀。"""
    digest = hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]
    return f"script-{digest}"


def validate_script_url(url: str) -> bool:
    """脚本下载 URL 最小校验：仅 http/https 且 host 非内网 IP 字面量。

    非字符串或空白 URL、非法解析、非 http/https scheme、无 host、
    localhost 均拒绝；域名形式 host 放行；IP 字面量必须公网
    （private / loopback / link-local / multicast / reserved /
    unspecified / CGNAT 共享地址空间均拒绝；IPv4-mapped IPv6
    先映射为 IPv4 再判定）。
    """
    if not isinstance(url, str) or not url.strip():
        return False
    try:
        parsed = urlparse(url.strip())
    except (ValueError, OSError):
        return False
    if parsed.scheme not in ("http", "https"):
        return False  # file:// 等 scheme 一律拒绝
    hostname = parsed.hostname
    if not hostname:
        return False
    hostname = hostname.lower().rstrip(".")
    if hostname in ("localhost", "localhost.localdomain"):
        return False
    try:
        addr = ipaddress.ip_address(hostname)
    except ValueError:
        return True  # 域名形式，放行
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        addr = addr.ipv4_mapped
    return not (
        addr.is_private
        or addr.is_loopback
        or addr.is_link_local
        or addr.is_multicast
        or addr.is_reserved
        or addr.is_unspecified
        # CGNAT 共享地址空间（RFC 6598，100.64.0.0/10）不在 is_private 覆盖内，
        # 与规则解释器的 validate_url 策略对齐，显式拦截
        or (isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT_NETWORK)
    )


def normalize_expected_checksum(expected: str) -> str:
    """归一化期望 checksum：容忍 'sha256:' 前缀与大小写，返回小写 hex。"""
    value = expected.strip().lower()
    if value.startswith("sha256:"):
        value = value[len("sha256:") :].strip()
    return value


def checksum_matches(source: str, expected: str) -> bool:
    """脚本源码 sha256 与期望 checksum 比对；期望为空视为放行。"""
    expected = normalize_expected_checksum(expected)
    if not expected:
        return True
    return hashlib.sha256(source.encode("utf-8")).hexdigest() == expected


class ScriptTooLargeError(ValueError):
    """流式脚本下载超过字节上限（原 integration 的同名异常上移）。"""


def accumulate_script_text(chunks: Iterable[str], max_bytes: int) -> str:
    """按字节上限累积流式脚本下载文本块，超限即拒绝整次下载。

    原属 ``integration/ott_script_client.py`` 的
    ``ScriptCache._download_once`` 累计段，原样迁移：每块按
    UTF-8 编码后字节数累计（text 模式下 ``len()`` 是字符数，
    非 ASCII 内容按字符数算会绕过上限）；累计超过 ``max_bytes``
    立即抛 ``ScriptTooLargeError``（不返回已累积的部分块，与
    part14 流式响应截断的“超限截断保留”语义相反）；恰等于
    上限放行。只做字符串/字节运算，不碰 httpx 流本身。
    """
    accumulated: list[str] = []
    total = 0
    for chunk in chunks:
        total += len(chunk.encode("utf-8"))
        if total > max_bytes:
            raise ScriptTooLargeError(f"响应体超过 {max_bytes} 字节上限")
        accumulated.append(chunk)
    return "".join(accumulated)


__all__ = [
    "ScriptTooLargeError",
    "accumulate_script_text",
    "checksum_matches",
    "normalize_expected_checksum",
    "script_cache_key",
    "validate_script_url",
]
