"""OTT SDK：L1 规则解释器纯核心（Phase 3b-part3）。

边界与 ott_sdk.trust 相同：仅标准库，无 Qt、无应用配置、
无网络（含 DNS 解析）、无日志、无 httpx、无 bs4、无子进程。

本机原先在 ``integration/ott_rule_interpreter.py``，语义现
收敛于此，调用方只剩“网络 / 子进程 / 宿主集成”的薄壳。
仍留在解释器（不在此）：
- ``validate_url`` 的域名分支：依赖 DNS 解析（socket），是网络
  行为而非纯判定；其纯语法段已抽至 ``ott_sdk.url``
  （Phase 3b-part7），字面量 IP 拦截仍复用本机的
  ``parse_numeric_ip_literal`` / ``is_blocked_address``。
- ``_resolve_host`` / ``_url_dns_failed`` / ``_pin_url``：DNS
  与请求时重解析，属网络层（``_url_dns_failed`` 的纯分类段
  已抽至 ``ott_sdk.url.dns_failure_host``，Phase 3b-part10）。
- 正则提取：ReDoS 防护要求 regex_worker 子进程执行；CSS
  提取：依赖 bs4；两者均非纯函数。
- ``OttRuleInterpreter`` 执行管线：httpx 抓取、DSL steps
  求值、``normalize_summary`` 与 ``fetched_at`` 拼装，属
  执行层；本机只提供它调用的纯判定与纯变换。

不变式（自原实现逐条保留，改动任一条即改语义）：
- 字面量 IP 拦截：环回/私有/保留/链路本地/未指定/CGNAT/
  组播/IPv4 映射地址一律拦截；CGNAT（100.64.0.0/10）与组播
  不在 ``is_private`` 覆盖内，须显式判定；Python 的
  ``IPv6Address.is_loopback`` 不识别 ``::ffff:127.0.0.1`` 等
  映射地址，须显式检查 ``ipv4_mapped``。
- 非点分 IPv4 字面量：2130706433 / 0x7f000001 /
  017700000001 均等价 127.0.0.1，须拦截；``int(hostname, 0)``
  不接受 0177... 前导零形式，须显式按 8 解析。
- permissions.network 白名单：未声明 ``permissions`` 或未
  声明 ``network`` 列表 → 无约束（True）；声明了且 URL 不在
  白名单内 → False；子域匹配，条目可为裸域名或完整 URL。
- 分页整数：bool 视为非法（``int(True)==1`` 属于意外接受）；
  ``int()`` 直转抛错时吸收，返回 None（调用方拒绝整条规则）。
- 请求体规则必须显式声明 Content-Type（大小写不敏感）。
- JSON path：``$.a.b`` / ``items[*].title`` / ``$[0]`` /
  ``[*]`` 简写；``[*]`` 取第一个非空结果；列表取第一个
  非空元素；dict 按 title/name/text/content/value 顺序取。
- 变换管道仅限 trim / replace / truncate 固定操作；
  ``apply_transform`` 的 replace 无参数位故不生效（生产
  路径用 ``apply_transforms_to_entry`` 传 replace_map）。
- JSON 深度预扫：实现收敛于 ``ott_sdk.json_guard``（ADR-661），
  本模块重导出 ``MAX_JSON_DEPTH`` / ``json_depth_exceeds``；
  字符串内括号不计深度，转义引号不结束字符串。
"""

from __future__ import annotations

import ipaddress
import re
from typing import Any
from urllib.parse import urlparse

from .json_guard import MAX_JSON_DEPTH, json_depth_exceeds  # noqa: F401 - 重导出
from .limits import (
    MAX_JSON_PATH_PARTS,
    MAX_JSON_PATH_WILDCARDS,
    MAX_RULE_REPLACE_ENTRIES,
    MAX_RULE_TRANSFORMS,
    replace_bounded,
)

# ---------------------------------------------------------------------------
# 常量（与原解释器一致）
# ---------------------------------------------------------------------------

MAX_TOTAL_ENTRIES = 1000
DEFAULT_MAX_BYTES = 1_048_576
DEFAULT_MAX_PAGES = 5
TOTAL_FETCH_TIMEOUT_S = 10.0
# 客户端实现的 DSL API level（schema v2 rights.min_api_level 对照值）。
# DSL 引擎（45 原语）+ schema v2 已落地 → 2；未来新增能力递增。
CLIENT_API_LEVEL = 2


# ---------------------------------------------------------------------------
# 字面量 IP 拦截
# ---------------------------------------------------------------------------


# CGNAT 共享地址空间（RFC 6598），不在 is_private 覆盖内，显式拦截
_CGNAT_NETWORK = ipaddress.ip_network("100.64.0.0/10")


def parse_numeric_ip_literal(hostname: str) -> int | None:
    """解析非点分形式 IPv4 字面量为整数；非字面量返回 None。

    2130706433 / 0x7f000001 / 017700000001 均等价 127.0.0.1，需拦截。
    int(hostname, 0) 不接受 0177... 前导零形式，须显式按 8 解析。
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
    if 0 <= value <= 0xFFFFFFFF:
        return value
    return None


def is_blocked_address(addr: ipaddress._BaseAddress) -> bool:
    """环回/私有/保留/链路本地/未指定/CGNAT/组播/IPv4 映射地址一律拦截。

    Python 的 IPv6Address.is_loopback 不识别 ::ffff:127.0.0.1 等映射地址，
    必须显式检查 ipv4_mapped。CGNAT（100.64.0.0/10）与组播 224.0.0.0/4
    不在 is_private 覆盖内，须显式判定。
    """
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped is not None:
        mapped = addr.ipv4_mapped
        return (
            mapped.is_private
            or mapped.is_loopback
            or mapped.is_reserved
            or mapped.is_link_local
            or mapped.is_unspecified
            or mapped.is_multicast
            or mapped in _CGNAT_NETWORK
        )
    return (
        addr.is_private
        or addr.is_loopback
        or addr.is_reserved
        or addr.is_link_local
        or addr.is_unspecified
        or addr.is_multicast
        or (isinstance(addr, ipaddress.IPv4Address) and addr in _CGNAT_NETWORK)
    )


# ---------------------------------------------------------------------------
# 规则前置纯判定
# ---------------------------------------------------------------------------


def url_allowed_by_permissions(url: str, permissions: dict) -> bool:
    """permissions.network 域名白名单（声明时生效）。

    规则未声明 ``permissions`` 或未声明 ``network`` 列表 → 返回 True
    （无白名单约束，回退 validate_url 基线）。声明了 ``network`` 且 URL
    不在白名单内 → False。子域匹配：条目 ``example.com`` 允许
    ``api.example.com``。条目可为裸域名或完整 URL（取 host）。规则作者
    自行声明信任边界，白名单过宽（如 ``com``）风险自担。
    """
    if not isinstance(permissions, dict):
        return True
    network = permissions.get("network")
    if not isinstance(network, list) or not network:
        return True
    host = (urlparse(url).hostname or "").lower().rstrip(".")
    if not host:
        return False
    for entry in network:
        if not isinstance(entry, str) or not entry.strip():
            continue
        allowed = entry.strip().lower().rstrip(".")
        if "://" in allowed:
            allowed = urlparse(allowed).hostname or allowed
            allowed = allowed.lower().rstrip(".")
        if not allowed:
            continue
        if host == allowed or host.endswith("." + allowed):
            return True
    return False


def parse_page_int(value: Any) -> int | None:
    """安全解析分页整数（不可信 manifest）。非法值返回 None（调用方拒绝整条规则）。

    int() 直转对 "abc" 抛 ValueError，此处吸收；bool 视为非法（int(True)==1
    属于意外接受）。
    """
    if isinstance(value, bool):
        return None
    try:
        return int(value)
    except (TypeError, ValueError, OverflowError):
        # ADR-660：分页值 1e999 解析为 inf，int(inf) 抛 OverflowError。
        return None


def declares_content_type(headers: dict) -> bool:
    """请求体规则必须显式声明 Content-Type（大小写不敏感）。"""
    return any(isinstance(k, str) and k.lower() == "content-type" for k in headers)


# ---------------------------------------------------------------------------
# JSON path 提取
# ---------------------------------------------------------------------------


def stringify_value(value: Any) -> str:
    """把 JSON 值压为单个字符串：标量直转，列表取第一个非空元素。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, (int, float, bool)):
        return str(value)
    if isinstance(value, list):
        # 列表取第一个非空元素
        for item in value:
            s = stringify_value(item)
            if s:
                return s
        return ""
    if isinstance(value, dict):
        for k in ("title", "name", "text", "content", "value"):
            if k in value:
                return stringify_value(value[k])
        return ""
    return str(value)


def _navigate_index_only(data: Any, raw: str) -> Any:
    """处理 [0]、[*]、[0][*] 等纯索引路径。"""
    current = data
    pos = 0
    s = raw
    segments = 0
    while pos < len(s) and s[pos] == "[":
        segments += 1
        if segments > MAX_JSON_PATH_PARTS:
            return None
        end = s.find("]", pos)
        if end == -1:
            return None
        inner = s[pos + 1 : end]
        if current is None:
            return None
        if inner == "*":
            if not isinstance(current, list) or not current:
                return None
            current = current[0]
        else:
            try:
                idx = int(inner)
                if isinstance(current, list) and 0 <= idx < len(current):
                    current = current[idx]
                else:
                    return None
            except (ValueError, IndexError):
                return None
        pos = end + 1
    return current


def _navigate_parts(data: Any, parts: list[str], i: int) -> Any:
    """按点分路径列表导航，支持 [*] 通配符。i 为当前 part 索引。"""
    current: Any = data
    while i < len(parts):
        if current is None:
            return None
        part = parts[i]
        if "[*]" in part:
            # items[*].title → 先取 items 列表，再对每个元素取剩余路径
            bracket_idx = part.find("[*]")
            key = part[:bracket_idx]
            if key:
                if isinstance(current, dict):
                    current = current.get(key)
                else:
                    return None
            if not isinstance(current, list):
                return None
            # 剩余路径 = 当前 part [*] 之后 + 后续 parts
            remaining = []
            after = part[bracket_idx + 4 :].lstrip(".")
            if after:
                remaining.append(after)
            remaining.extend(parts[i + 1 :])
            if not remaining:
                return current[0] if current else None
            for item in current:
                val = _navigate_parts(item, remaining, 0)
                if val is not None and stringify_value(val):
                    return val
            return None
        else:
            if isinstance(current, dict):
                current = current.get(part)
            elif isinstance(current, list):
                try:
                    current = current[int(part)]
                except (ValueError, IndexError):
                    return None
            else:
                return None
            i += 1
    return current


def extract_json_path(data: Any, path: str) -> str:
    """从 JSON 数据中按 $.a.b 或 items[*].title 简写提取文本。"""
    if not path or data is None:
        return ""

    raw = path.strip()
    # 去掉 "$." 或 "$" 前缀
    if raw.startswith("$."):
        raw = raw[2:]
    elif raw.startswith("$["):
        raw = raw[1:]  # 去掉 $，保留 [0]
    elif raw == "$":
        raw = ""
    if not raw:
        return stringify_value(data)

    # ADR-671：路径规模上限。[*] 嵌套在全空结果时组合
    # 探索（每层遍历整个列表），段数/通配数无上限时
    # 一条 manifest 里的长路径即可放大成指数级导航。
    if raw.count("[*]") > MAX_JSON_PATH_WILDCARDS:
        return ""

    # 处理纯索引路径：$[0]、[*]、[0][1]
    if raw.startswith("["):
        return stringify_value(_navigate_index_only(data, raw))

    parts = raw.split(".")
    if len(parts) > MAX_JSON_PATH_PARTS:
        return ""
    result = _navigate_parts(data, parts, 0)
    return stringify_value(result)


# ---------------------------------------------------------------------------
# 变换
# ---------------------------------------------------------------------------


def apply_transform(value: str, transforms: list[str] | None) -> str:
    """对单个值应用变换管道。

    生产路径经 list_entries（apply_transforms_to_entry），此函数仅供测试与调试。
    """
    if not transforms or not isinstance(value, str):
        return value
    result = value
    # ADR-671 纵深防御：生产路径已在 check_rule_shape 拒绝
    # 超限规则，直调方同样封顶。
    for t in transforms[:MAX_RULE_TRANSFORMS]:
        if t == "trim":
            result = result.strip()
        elif t == "truncate":
            # truncate 默认 2000 字，可由调用方覆盖
            result = result[:2000]
        # replace 需要参数，在 apply_transforms_to_entry 中处理
    return result


def apply_transforms_to_entry(
    entry: dict[str, str],
    transforms: list[str] | None,
    replace_map: dict[str, str] | None = None,
) -> dict[str, str]:
    """对 entry 的所有字符串字段应用变换。"""
    if not transforms:
        return entry
    result = dict(entry)
    replace_map = replace_map or {}
    # ADR-671：replace 走膨胀守卫（预估超限跳过，不物化
    # 指数级结果）；transform/replace 条数纵深封顶。
    bounded_replace = list(replace_map.items())[:MAX_RULE_REPLACE_ENTRIES]
    for key, value in result.items():
        if not isinstance(value, str):
            continue
        for t in transforms[:MAX_RULE_TRANSFORMS]:
            if t == "trim":
                value = value.strip()
            elif t == "truncate":
                value = value[:2000]
            elif t == "replace" and bounded_replace:
                for old, new in bounded_replace:
                    if isinstance(old, str) and isinstance(new, str):
                        value = replace_bounded(value, old, new)
        result[key] = value
    return result
