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

# ADR-724：直达面形状界（与 utils.http_body 同值）。
_MAX_URL_LEN = 16384
_MAX_HOSTNAME_LEN = 253
_MAX_DNS_RESULTS = 1024
_MAX_ADDRESS_LEN = 128


def _has_poison_chars(text: str) -> bool:
    return any(
        ord(ch) <= 0x20 or ord(ch) == 0x7F or 0xD800 <= ord(ch) <= 0xDFFF for ch in text
    )


def _clean_url_text(url: Any, *, strip: bool) -> str | None:
    """URL 入参形状：有界 str、无空白/控制字符/孤立代理。

    strip 口径逐函数保留原实现（classify/prepare/build
    先 strip，dns_failure_host 不 strip）；strip 后内部
    仍含空白/控制字符即毒化（urlparse 会静默删 \\t\\r\\n
    拼出另一 host，不得采信）。
    """
    if not isinstance(url, str):
        return None
    text = url.strip() if strip else url
    if not text or len(text) > _MAX_URL_LEN or _has_poison_chars(text):
        return None
    return text


def _hostname_poisoned(hostname: str) -> bool:
    """host 形态毒化：超长 / 空白控制 / % 编码混淆 / IDN。"""
    return (
        len(hostname) > _MAX_HOSTNAME_LEN
        or "%" in hostname
        or any(ord(ch) > 127 or ord(ch) <= 0x20 or ord(ch) == 0x7F for ch in hostname)
    )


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

    def __post_init__(self) -> None:
        # ADR-724：直达构造毒化归一——kind 非法回 rejected，
        # allowed 只认真 bool（"false" 不冒充），domain 须
        # 带干净 hostname 否则 rejected。
        if self.kind not in ("rejected", "literal", "domain"):
            object.__setattr__(self, "kind", "rejected")
        if self.kind == "literal":
            if not isinstance(self.allowed, bool):
                object.__setattr__(self, "allowed", False)
            object.__setattr__(self, "hostname", "")
        elif self.kind == "domain":
            object.__setattr__(self, "allowed", None)
            if (
                not isinstance(self.hostname, str)
                or not self.hostname
                or _hostname_poisoned(self.hostname)
            ):
                object.__setattr__(self, "kind", "rejected")
                object.__setattr__(self, "hostname", "")
        else:
            object.__setattr__(self, "allowed", None)
            object.__setattr__(self, "hostname", "")


_REJECTED = UrlSyntax(kind="rejected")


def classify_url(url: Any) -> UrlSyntax:
    """纯语法校验规则请求 URL，不做 DNS 解析，永不抛异常。

    ADR-724：超长 / 内部空白控制字符 / 孤立代理整串
    rejected（身份字段不截断）；host 超长同拒。
    """
    text = _clean_url_text(url, strip=True)
    if text is None:
        return _REJECTED
    try:
        parsed = urlparse(text)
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
    if _hostname_poisoned(hostname):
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

    def __post_init__(self) -> None:
        # ADR-724：kind 非法回 rejected；resolve 须带干净
        # hostname（% / IDN 除外——prepare_pin 原口径把
        # 非点分字面量等交 DNS 段，此处只拦形状毒化）。
        if self.kind not in ("unchanged", "resolve", "rejected"):
            object.__setattr__(self, "kind", "rejected")
        if self.kind == "resolve":
            if (
                not isinstance(self.hostname, str)
                or not self.hostname
                or len(self.hostname) > _MAX_HOSTNAME_LEN
                or _has_poison_chars(self.hostname)
            ):
                object.__setattr__(self, "kind", "rejected")
                object.__setattr__(self, "hostname", "")
        else:
            object.__setattr__(self, "hostname", "")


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

    def __post_init__(self) -> None:
        # ADR-724：kind 非法回 rejected；pinned 须带干净
        # pinned_url 与 host_header 否则 rejected（调用方
        # 按 pinned 直传，毒化字段不得冒充）；rejected
        # 清空两字段，unchanged 不带 host_header。
        if self.kind not in ("unchanged", "pinned", "rejected"):
            object.__setattr__(self, "kind", "rejected")
        if self.kind == "pinned":
            if _clean_url_text(self.pinned_url, strip=False) is None or (
                not isinstance(self.host_header, str)
                or not self.host_header
                or len(self.host_header) > _MAX_HOSTNAME_LEN + 6
                or _has_poison_chars(self.host_header)
            ):
                object.__setattr__(self, "kind", "rejected")
                object.__setattr__(self, "pinned_url", None)
                object.__setattr__(self, "host_header", None)
        elif self.kind == "unchanged":
            if self.pinned_url is not None and (
                _clean_url_text(self.pinned_url, strip=False) is None
            ):
                object.__setattr__(self, "kind", "rejected")
                object.__setattr__(self, "pinned_url", None)
            object.__setattr__(self, "host_header", None)
        else:
            object.__setattr__(self, "pinned_url", None)
            object.__setattr__(self, "host_header", None)


def dns_results_allowed(address_texts: list[str]) -> bool:
    """解析结果是否全部未被拦截。

    口径与原 validate_url / _pin_url 的循环逐字一致：逐一
    ``ipaddress.ip_address`` 解析，解析失败的条目跳过（不
    拦截、不放行单算），任一解析成功且被
    ``is_blocked_address`` 拦截即返回 False，其余返回 True。
    空列表返回 True——调用方须在调用前自行处理“解析失败”
    （validate_url 拒绝、_pin_url 放弃），空列表不代表放行。

    ADR-724：只认 list/tuple（整串逐字迭代、dict 逐键、
    generator、None 一律 False 不冒充解析结果）；条数
    超界 False 不全量扫；非 str 条目（int/bytes 能被
    ip_address 强转成地址）False fail-closed；str 条目
    不可解析保留原跳过口径。
    """
    parsed = _parse_dns_results(address_texts)
    if parsed is None:
        return False
    return all(not is_blocked_address(addr) for addr in parsed)


def _parse_dns_results(
    address_texts: Any,
) -> list[ipaddress.IPv4Address | ipaddress.IPv6Address] | None:
    """解析结果形状清洗：毒化回 None，不可解析 str 跳过。"""
    if not isinstance(address_texts, (list, tuple)):
        return None
    if len(address_texts) > _MAX_DNS_RESULTS:
        return None
    result: list[ipaddress.IPv4Address | ipaddress.IPv6Address] = []
    for addr_text in address_texts:
        if not isinstance(addr_text, str):
            return None
        if len(addr_text) > _MAX_ADDRESS_LEN or _has_poison_chars(addr_text):
            continue
        try:
            addr = ipaddress.ip_address(addr_text)
        except ValueError:
            continue
        if getattr(addr, "scope_id", None):
            continue
        result.append(addr)
    return result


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

    ADR-724：超长 / 内部空白控制字符 / 孤立代理、host
    形态毒化（超长/%/IDN）、非 http(s) scheme 带 host
    一律 rejected，不再把 ftp / 毒化 host 交 DNS 段。
    """
    text = _clean_url_text(url, strip=True)
    if text is None:
        return PinPlan(kind="rejected")
    try:
        parsed = urlparse(text)
    except (ValueError, OSError):
        return PinPlan(kind="rejected")
    hostname = parsed.hostname
    if hostname and _hostname_poisoned(hostname):
        return PinPlan(kind="rejected")
    if parsed.scheme == "https":
        return PinPlan(kind="unchanged")
    if not hostname:
        return PinPlan(kind="unchanged")
    if parsed.scheme != "http":
        return PinPlan(kind="rejected")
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

    ADR-724：URL / host 形状毒化与非 http scheme 带 host
    rejected；resolved 只认 list/tuple 的 str 条目（整串
    逐字、int/bytes 强转、超量一律 rejected）；目标取
    首个可解析且未被拦截的地址并规范化（不可解析条目
    跳过口径保留，但不再把 "not-an-ip"/"evil.com" 原样
    钉进 URL），无合法目标 rejected。
    """
    text = _clean_url_text(url, strip=True)
    if text is None:
        return PinOutcome(kind="rejected")
    try:
        parsed = urlparse(text)
    except (ValueError, OSError):
        return PinOutcome(kind="rejected")
    hostname = parsed.hostname
    if hostname and _hostname_poisoned(hostname):
        return PinOutcome(kind="rejected")
    if parsed.scheme == "https":
        return PinOutcome(kind="unchanged", pinned_url=text)
    if not hostname:
        return PinOutcome(kind="unchanged", pinned_url=text)
    if parsed.scheme != "http":
        return PinOutcome(kind="rejected")
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return PinOutcome(kind="unchanged", pinned_url=text)
    addresses = _parse_dns_results(resolved)
    if not addresses or any(is_blocked_address(addr) for addr in addresses):
        return PinOutcome(kind="rejected")
    try:
        port = parsed.port
    except ValueError:
        return PinOutcome(kind="rejected")
    port = port or 80
    target_addr = addresses[0]
    target = str(target_addr)
    if isinstance(target_addr, ipaddress.IPv6Address):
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

    ADR-724：超长 / 空白控制字符 / 孤立代理、host 超长
    一律 None（配置非法口径，不交 DNS 段）；不 strip
    口径保留。
    """
    text = _clean_url_text(url, strip=False)
    if text is None:
        return None
    try:
        parsed = urlparse(text)
    except (ValueError, OSError):
        return None
    if parsed.scheme not in ("http", "https"):
        return None
    hostname = parsed.hostname
    if not hostname:
        return None
    if _hostname_poisoned(hostname):
        return None
    try:
        ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        return None
    return hostname
