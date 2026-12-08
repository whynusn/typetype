"""OTT SDK：规则请求 URL 纯语法校验（Phase 3b-part7）。

边界与 ott_sdk.rule 相同：仅标准库，无 Qt、无网络（含 DNS
解析）、无日志、无 httpx。原先在
``integration/ott_rule_interpreter.py`` 的 ``validate_url`` 中，
本模块只收其中不碰网络的一段——scheme、端口、host 形态、
localhost 字面量与字面量 IP 拦截；域名分支的 DNS 解析与
解析结果校验仍在解释器（网络层），调用方按
``classify_url`` 的返回逐段消费。

Phase 3b-part8 在此追加 DNS 结果校验与 HTTP pin 纯核心：
``dns_results_allowed``（validate_url 与 _pin_url 共用的“解析结果
逐一拦截”循环）、``prepare_pin``（pin 前置判定：是否需要解析，
沿用 classify_url 的两段式——纯判定先行、DNS 在调用方）与
``build_pinned_url``（给定解析结果构造 pin 后的 URL 与 Host 头）。
DNS 解析本身（socket.getaddrinfo）仍在解释器，不在本模块。

Phase 3b-part10 在此追加 DNS 失败归因纯核心：
``dns_failure_host``（``_url_dns_failed`` 的纯分类段——判定一条
URL 是否属于“域名暂时解析失败”候选，返回待解析 host；非候选
返回 None，调用方不再解析；DNS 解析本身仍在解释器）。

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


# ---------------------------------------------------------------------------
# DNS 结果校验与 HTTP DNS pin（Phase 3b-part8）
# ---------------------------------------------------------------------------
# 原先在 integration/ott_rule_interpreter.py 的 validate_url 与
# _pin_url 中各有一份相同的循环——“解析结果逐一做地址拦截，
# 任一被拦截即拒绝”——本批收敛为 dns_results_allowed 一处。
# pin 本身分两段，与 classify_url 的分工一致：prepare_pin 只做
# 不碰解析结果的判定（是否需要解析），调用方解析后把结果交给
# build_pinned_url 构造 pin 后的 URL；HTTPS 不 pin 的理由与原
# 实现一致（TLS 证书按域名校验，rebinding 到内网后拿不到合法
# 证书，证书验证天然拦截）。
#
# 调用顺序（调用方必须遵守，build_pinned_url 单独调用亦安全）：
#   plan = prepare_pin(url)
#   unchanged → 原 URL 与原请求头直传，不解析、不 pin
#   rejected → 放弃请求（调用方返回 None）
#   resolve → addrs = 解析(plan.hostname)；outcome =
#     build_pinned_url(url, addrs)，按 outcome 分流
#
# 有意的微小偏离（仅不可达输入）：原 _pin_url 对端口非法的 URL
# 会在构造 pin URL 时抛 ValueError；经 validate_url（端口非法已
# 拒绝）到达 _pin_url 的 URL 不可能带非法端口，故 SDK 在此把
# 端口解析失败归为 rejected，解释器返回 None 而非抛异常——可达
# 语义零改动，见 ADR-029。

PinPlanKind = Literal["unchanged", "resolve", "rejected"]
PinOutcomeKind = Literal["unchanged", "pinned", "rejected"]


@dataclass(frozen=True)
class PinPlan:
    """pin 前置判定。

    ``kind`` 为 ``"unchanged"`` 时调用方不得解析、不得 pin；
    为 ``"resolve"`` 时 ``hostname`` 为待解析 host；为
    ``"rejected"`` 时调用方直接放弃请求。
    """

    kind: PinPlanKind
    hostname: str = ""


@dataclass(frozen=True)
class PinOutcome:
    """给定解析结果的 pin 构造结果。

    ``kind`` 为 ``"pinned"`` 时 ``pinned_url`` 与
    ``host_header`` 均非空，调用方以 setdefault 方式把
    ``host_header`` 写入请求头（已有 Host 头时保留原值）；
    为 ``"unchanged"`` 时调用方直传原 URL 与原请求头；
    为 ``"rejected"`` 时调用方放弃请求。
    """

    kind: PinOutcomeKind
    pinned_url: str | None = None
    host_header: str | None = None


def dns_results_allowed(address_texts: list[str]) -> bool:
    """解析结果是否全部未被拦截。

    口径与原 validate_url / _pin_url 的循环逐字一致：逐一
    ``ipaddress.ip_address`` 解析，解析失败的条目跳过（不
    拦截、不放行单算），任一解析成功且被
    ``is_blocked_address`` 拦截即返回 False，其余返回 True。
    空列表返回 True——调用方须在调用前自行处理“解析失败”
    （validate_url 拒绝、_pin_url 放弃），空列表不代表放行。
    """
    for addr_text in address_texts:
        try:
            addr = ipaddress.ip_address(addr_text)
        except ValueError:
            continue
        if is_blocked_address(addr):
            return False
    return True


def prepare_pin(url: Any) -> PinPlan:
    """判定一条 URL 是否需要 DNS pin（不做解析，永不抛异常）。

    - 非字符串、空白、``urlparse`` 抛错 → rejected。
    - https → unchanged（TLS 证书按域名校验，不 pin）。
    - host 为空 → unchanged（无 host 可 pin，原实现同样直传）。
    - 字面量 IP → unchanged（validate_url 已拦截内网地址，
      公网字面量无需 pin；判定只用 ``ipaddress`` 本身，不走
      非点分字面量口径——与原 _pin_url 的 ``ip_address`` 直
      判一致，非点分字面量仍进 resolve 段，由 DNS 段定生死）。
    - 其余 → resolve，``hostname`` 为 ``urlparse`` 的 host
      （原实现传给 ``_resolve_host`` 的同一值，不做小写/去尾
      点归一化）。
    """
    if not isinstance(url, str) or not url.strip():
        return PinPlan(kind="rejected")
    try:
        parsed = urlparse(url.strip())
    except (ValueError, OSError):
        return PinPlan(kind="rejected")
    if parsed.scheme == "https":
        return PinPlan(kind="unchanged")
    hostname = parsed.hostname
    if not hostname:
        return PinPlan(kind="unchanged")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return PinPlan(kind="unchanged")
    return PinPlan(kind="resolve", hostname=hostname)


def build_pinned_url(url: Any, resolved: list[str]) -> PinOutcome:
    """给定解析结果构造 pin 后的 URL（不做解析，永不抛异常）。

    调用方应先经 ``prepare_pin`` 得 resolve 再调用；单独调用
    时同样安全：https / 无 host / 字面量 IP 直接返回
    unchanged，解析结果为空或任一被拦截返回 rejected。
    pin 构造口径与原 _pin_url 逐字一致：端口取
    ``parsed.port``（缺省 http 80 / https 443，https 已在
    unchanged 段返回，故此处缺省恒为 80）；目标取解析结果
    首个地址，IPv6 加方括号；``netloc`` 整体替换为
    ``{target}:{port}``（userinfo 随 netloc 替换一并丢弃，
    与原实现一致）；Host 头值为 host 本身（80/443 端口时）
    或 ``{host}:{port}``（其余端口时）。
    """
    if not isinstance(url, str) or not url.strip():
        return PinOutcome(kind="rejected")
    try:
        parsed = urlparse(url.strip())
    except (ValueError, OSError):
        return PinOutcome(kind="rejected")
    if parsed.scheme == "https":
        return PinOutcome(kind="unchanged", pinned_url=url)
    hostname = parsed.hostname
    if not hostname:
        return PinOutcome(kind="unchanged", pinned_url=url)
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return PinOutcome(kind="unchanged", pinned_url=url)
    if not resolved or not dns_results_allowed(resolved):
        return PinOutcome(kind="rejected")
    try:
        port = parsed.port
    except ValueError:
        return PinOutcome(kind="rejected")
    port = port or (443 if parsed.scheme == "https" else 80)
    target = resolved[0]
    if ":" in target:
        target = f"[{target}]"
    pinned = parsed._replace(netloc=f"{target}:{port}").geturl()
    host_header = hostname if port in (80, 443) else f"{hostname}:{port}"
    return PinOutcome(kind="pinned", pinned_url=pinned, host_header=host_header)


# ---------------------------------------------------------------------------
# DNS 失败归因（Phase 3b-part10）
# ---------------------------------------------------------------------------
# 原先在 integration/ott_rule_interpreter.py 的 _url_dns_failed 中，
# “区分配置非法 [] 与域名暂时解析失败 None” 的判定分两段：纯分类
# 段（本函数）与 DNS 解析段（调用方 _resolve_host）。纯分类段的
# 口径与原实现逐字一致，调用顺序：
#   host = dns_failure_host(url)
#   host is None → 不是 DNS 失败（配置非法或字面量等），调用方
#     按原逻辑返回 [] / break
#   host is not None → not _resolve_host(host) 即原返回值
#
# 有意保留的原实现口径（仅边缘输入，勿“修正”）：
# - 不 strip：原实现直接 urlparse(url)，前导空白会使 scheme 为空
#   而落入非候选；与 classify_url 的 strip 口径不同，各自保留。
# - host 判定只用 ipaddress.ip_address 本体，不走
#   parse_numeric_ip_literal：非点分字面量（如 2130706433）在原
#   实现里 ip_address 判失败，仍进 DNS 段（由解析定生死）。
# - parsed.hostname 自带小写化；不做去尾点归一化，传给
#   _resolve_host 的就是该值（与原实现传值一致）。


def dns_failure_host(url: Any) -> str | None:
    """判定 URL 是否属于“域名暂时解析失败”候选。

    属于候选时返回待解析的 hostname（调用方解析后，解析失败即
    原 ``_url_dns_failed`` 返回 True）；不属于时返回 None：

    - 非字符串、空串、``urlparse`` 抛错 → None。
    - scheme 非 http/https → None。
    - host 为空、含 ``%``（URL 编码混淆）或含非 ASCII（IDN）→ None。
    - 字面量 IP（``ipaddress`` 本体可解析）→ None：validate_url
      对它的拒绝是安全策略，不是 DNS 失败。
    - 其余域名 → hostname。

    本函数不做 DNS 解析，永不抛异常。
    """
    if not isinstance(url, str) or not url:
        return None
    try:
        parsed = urlparse(url)
    except (ValueError, OSError):
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    hostname = parsed.hostname
    if not hostname:
        return None
    if "%" in hostname or any(ord(ch) > 127 for ch in hostname):
        return None
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return None
    return hostname
