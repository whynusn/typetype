"""OTT SDK：规则请求 URL 纯语法校验（Phase 3b-part7）。

边界与 ott_sdk.rule 相同：仅标准库，无 Qt、无网络（含 DNS
解析）、无日志、无 httpx。原先在
``integration/ott_rule_interpreter.py`` 的 ``validate_url`` 中，
本模块只收其中不碰网络的一段——scheme、端口、host 形态、
localhost 字面量与字面量 IP 拦截；域名分支的 DNS 解析与
解析结果校验仍在解释器（网络层），调用方按
``classify_url`` 的返回逐段消费。

``classify_url`` 的口径与原实现逐字一致，改动任一条即改语义：

- 非字符串、空白、``urlparse`` 抛错 → rejected。
- scheme 非 http/https → rejected；端口解析抛错或不在
  None / 80 / 443 → rejected。
- host 为空、含 ``%``（URL 编码混淆）或含非 ASCII（IDN）→
  rejected；host 小写并去尾点后为 ``localhost`` /
  ``localhost.localdomain`` → rejected。
- 非点分 IPv4 字面量（2130706433 / 0x7f000001 /
  017700000001）按 ``ott_sdk.rule.parse_numeric_ip_literal``
  的口径先判；任一字面量 IP（含 IPv4 映射 IPv6）按
  ``ott_sdk.rule.is_blocked_address`` 判，拦截为 literal 且
  ``allowed`` 为 False，否则为 literal 且 ``allowed`` 为 True。
- 其余 → domain，``hostname`` 为小写去尾点后的 host，调用方
  须自行 DNS 解析并对全部解析结果逐一做地址拦截；解析失败
  一律拒绝（该段在解释器，不在本模块）。

有意保留的原实现口径（非“修正”）：超出 32 位的纯数字串
（如 4294967296）不进字面量分支，``ipaddress`` 亦不认，落
入 domain——与原实现逐段一致，调用方 DNS 段再定其生死。
"""

from __future__ import annotations

import ipaddress
from dataclasses import dataclass
from typing import Any, Literal
from urllib.parse import urlparse

from .rule import is_blocked_address, parse_numeric_ip_literal

UrlSyntaxKind = Literal["rejected", "literal", "domain"]


@dataclass(frozen=True)
class UrlSyntax:
    """URL 纯语法校验结果。

    ``kind`` 为 ``"rejected"`` 时 URL 在语法段已死，调用方不得
    再发 DNS；为 ``"literal"`` 时 ``allowed`` 即最终 verdict，
    无 DNS 环节；为 ``"domain"`` 时 ``hostname`` 为归一化后的
    host，调用方须走 DNS 段。
    """

    kind: UrlSyntaxKind
    allowed: bool | None = None
    hostname: str = ""


_REJECTED = UrlSyntax(kind="rejected")


def classify_url(url: Any) -> UrlSyntax:
    """纯语法校验规则请求 URL，不做 DNS 解析，永不抛异常。"""
    if not isinstance(url, str) or not url.strip():
        return _REJECTED
    try:
        parsed = urlparse(url.strip())
    except (ValueError, OSError):
        return _REJECTED

    if parsed.scheme not in ("http", "https"):
        return _REJECTED

    try:
        port = parsed.port
    except ValueError:
        return _REJECTED
    if port not in (None, 80, 443):
        return _REJECTED

    hostname = parsed.hostname
    if not hostname:
        return _REJECTED
    # urlparse 不做 percent-decode，host 出现 % 即视为编码混淆，直接拒绝
    if "%" in hostname or any(ord(ch) > 127 for ch in hostname):
        return _REJECTED

    hostname_lower = hostname.lower().rstrip(".")
    if hostname_lower in ("localhost", "localhost.localdomain"):
        return _REJECTED

    numeric_value = parse_numeric_ip_literal(hostname_lower)
    if numeric_value is not None:
        return UrlSyntax(
            kind="literal",
            allowed=not is_blocked_address(ipaddress.ip_address(numeric_value)),
        )

    try:
        addr = ipaddress.ip_address(hostname_lower)
    except ValueError:
        addr = None

    if addr is not None:
        # 字面 IP：无 DNS 环节，直接判地址
        return UrlSyntax(kind="literal", allowed=not is_blocked_address(addr))

    return UrlSyntax(kind="domain", hostname=hostname_lower)
