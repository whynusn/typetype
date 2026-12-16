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
import hmac
import ipaddress
import re
from collections.abc import Iterable
from typing import Any
from urllib.parse import urlparse

# CGNAT 共享地址空间（RFC 6598，100.64.0.0/10），不在 ipaddress.is_private
# 覆盖内；与规则解释器的 URL 拦截策略对齐，显式拦截。
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")

_LONE_SURROGATE_RE = re.compile("[\ud800-\udfff]")


def script_cache_key(url: str) -> str:
    """脚本缓存键：URL sha256 前 16 位 hex，加 ``script-`` 前缀。

    ADR-724：非 str 抛 ValueError（身份派生不冒充），
    孤立代理按 replace 编码不裸崩。
    """
    if not isinstance(url, str):
        raise ValueError("script url must be str")
    digest = hashlib.sha256(url.encode("utf-8", "replace")).hexdigest()[:16]
    return f"script-{digest}"


def _parse_inet_aton(hostname: str) -> int | None:
    """解析 inet_aton 式数值 IP（ADR-724）。

    ``2130706433`` / ``0x7f000001`` / ``0177.0.0.1`` / ``127.1``
    等非点分形式在解析器/HTTP 栈里等价 127.0.0.1，此前
    ip_address 解析失败被当域名放行。全部段为数值形式时
    按 inet_aton 语义拼 32 位值；数值形式但溢出返回 -1
    （调用方拒绝）；非数值形式返回 None（域名）。
    """
    parts = hostname.split(".")
    if len(parts) > 4:
        return None
    values: list[int] = []
    for part in parts:
        if re.fullmatch(r"0[xX][0-9a-fA-F]+", part):
            if len(part) > 10:
                return -1
            values.append(int(part, 16))
        elif re.fullmatch(r"0[0-7]*", part):
            if len(part) > 12:
                return -1
            values.append(int(part, 8) if part else 0)
        elif re.fullmatch(r"[1-9][0-9]*", part):
            if len(part) > 10:
                return -1
            values.append(int(part, 10))
        else:
            return None
    # inet_aton：末段填剩余字节，其余段各占一字节。
    for value in values[:-1]:
        if value > 0xFF:
            return -1
    last_bits = 8 * (5 - len(values))
    if values[-1] >= (1 << last_bits):
        return -1
    result = values[-1]
    for i, value in enumerate(values[:-1]):
        result |= value << (24 - 8 * i)
    return result


def validate_script_url(url: str) -> bool:
    """脚本下载 URL 最小校验：仅 http/https 且 host 非内网 IP 字面量。

    非字符串或空白 URL、非法解析、非 http/https scheme、无 host、
    localhost 均拒绝；域名形式 host 放行；IP 字面量必须公网
    （private / loopback / link-local / multicast / reserved /
    unspecified / CGNAT 共享地址空间均拒绝；IPv4-mapped IPv6
    先映射为 IPv4 再判定）。
    """
    # ADR-724：有界、无内部空白/控制/反斜杠/孤立代理；
    # userinfo 与非法端口拒绝；localhost 子域与 .local
    # （mDNS 内网）拒绝；数值 IP 形式按 inet_aton 判定。
    if not isinstance(url, str) or not url.strip() or len(url) > 8192:
        return False
    stripped = url.strip()
    if re.search(r"[\s\\\x00-\x1f\x7f\ud800-\udfff]", stripped):
        return False
    try:
        parsed = urlparse(stripped)
        port = parsed.port
    except (ValueError, OSError):
        return False
    if parsed.scheme not in ("http", "https"):
        return False  # file:// 等 scheme 一律拒绝
    if parsed.username or parsed.password:
        return False
    if port is not None and not 1 <= port <= 65535:
        return False
    hostname = parsed.hostname
    if not hostname or len(hostname) > 253 or "%" in hostname:
        return False
    hostname = hostname.lower().rstrip(".")
    if not hostname or hostname.startswith(".") or ".." in hostname:
        return False
    if (
        hostname == "localhost"
        or hostname.endswith(".localhost")
        or hostname == "localhost.localdomain"
        or hostname.endswith(".localdomain")
        or hostname.endswith(".local")
    ):
        return False
    numeric = _parse_inet_aton(hostname)
    if numeric is not None:
        if numeric < 0:
            return False
        addr = ipaddress.IPv4Address(numeric)
    else:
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
    """归一化期望 checksum：容忍 'sha256:' 前缀与大小写，返回小写 hex。

    ADR-724：None 按未声明回空串；其余非 str 回不可匹配
    哨兵，不洗成空串冒充未声明放行。
    """
    if expected is None:
        return ""
    if not isinstance(expected, str):
        return "invalid-checksum"
    value = expected.strip().lower()
    if value.startswith("sha256:"):
        value = value[len("sha256:") :].strip()
    return value


def checksum_matches(source: str, expected: Any) -> bool:
    """脚本源码 sha256 与期望 checksum 比对；期望为空视为放行。

    ADR-724：source 非 str 或期望形状毒化 fail-closed；
    比对走 compare_digest。期望为空放行是既有协议口径
    （未声明 checksum），不扩大到畸形期望。
    """
    normalized = normalize_expected_checksum(expected)
    if not normalized:
        return True
    if not isinstance(source, str):
        return False
    digest = hashlib.sha256(source.encode("utf-8", "replace")).hexdigest()
    return hmac.compare_digest(digest, normalized)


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
    ADR-724：上限毒化（NaN 比较恒假会无界累积）或块形状
    畸形在消费前/当块拒绝整次下载（fail-closed），字符串/
    dict 不逐字/逐键冒充块流。
    """
    if (
        isinstance(max_bytes, bool)
        or not isinstance(max_bytes, int)
        or not 0 <= max_bytes <= 64 * 1024 * 1024
    ):
        raise ScriptTooLargeError("脚本下载上限非法")
    if isinstance(chunks, (str, bytes, dict)) or chunks is None:
        raise ScriptTooLargeError("脚本下载块流非法")
    try:
        iterator = iter(chunks)
    except TypeError:
        raise ScriptTooLargeError("脚本下载块流非法") from None
    accumulated: list[str] = []
    total = 0
    for chunk in iterator:
        if not isinstance(chunk, str):
            raise ScriptTooLargeError("脚本下载块非法")
        if _LONE_SURROGATE_RE.search(chunk):
            chunk = _LONE_SURROGATE_RE.sub("\ufffd", chunk)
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
