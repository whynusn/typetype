"""OTT 联邦层纯决策核心（Phase 3b-part15）。

原属 ``integration/ott_federation_provider.py`` 的纯计算段，原样迁移，
判定逻辑、容错口径与返回文案零改动：

- 客户端能力协商：OTT Core 版本约束满足判定（``satisfies_ott_core``）
  与 repo ``requires`` 不兼容原因（``repo_incompatibility``）；
- manifest 脚本源声明提取：``permissions.secrets`` / ``permissions.network`` /
  ``rights.min_api_level``（容错，缺省为空 / None）；
- 源刷新策略映射：source 公共 ``refresh`` 优先，``rule.schedule`` 兼容；
- 桥接源响应归一化（Phase 3b-part22）：
  ``normalize_bridge_response``（generic-http 单条 / ``entries`` 列表
  契约、空内容丢弃、UTF-8 字节截断、entry_id 缺省时 content hash
  派生、字段缺省值与固定形状）。

不含网络、缓存读写、客户端构造与健康度 failover：联邦客户端的
endpoint priority 排序与失败指数退避仍在调用方（状态ful，非纯函数）。
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Callable

CLIENT_OTT_CORE_VERSION = "1.0"
CLIENT_FEATURES = frozenset({"entry_summary", "inline_content", "segmented_content"})

_VERSION_CONSTRAINT_RE = re.compile(r"^(>=|<=|>|<|==|=)?\s*(\d+(?:\.\d+)*)$")
_VERSION_OPERATIONS: dict[str, Callable[[int], bool]] = {
    "": lambda c: c == 0,
    "=": lambda c: c == 0,
    "==": lambda c: c == 0,
    ">": lambda c: c > 0,
    ">=": lambda c: c >= 0,
    "<": lambda c: c < 0,
    "<=": lambda c: c <= 0,
}


def compare_versions(a: str, b: str) -> int:
    """比较 dotted 版本号：a > b 返回 1，a < b 返回 -1，相等返回 0。"""
    a_parts = tuple(int(p) for p in a.split("."))
    b_parts = tuple(int(p) for p in b.split("."))
    if a_parts > b_parts:
        return 1
    if a_parts < b_parts:
        return -1
    return 0


def satisfies_ott_core(constraint: str, version: str) -> bool:
    """版本约束是否满足：非法约束一律 False（不抛异常）。"""
    match = _VERSION_CONSTRAINT_RE.match(constraint.strip())
    if match is None:
        return False
    op, required = match.groups()
    cmp_result = compare_versions(version, required)
    return _VERSION_OPERATIONS[op or ""](cmp_result)


def repo_incompatibility(manifest: dict) -> str | None:
    """repo manifest 与本客户端的不兼容原因；兼容返回 None。

    只看 ``requires.ott_core``（版本约束）与 ``requires.client_features``
    （缺失能力列表）；``requires`` 非 dict 时视为无声明，直接兼容。
    """
    requires = manifest.get("requires")
    if not isinstance(requires, dict):
        return None
    ott_core = requires.get("ott_core")
    if (
        isinstance(ott_core, str)
        and ott_core
        and not satisfies_ott_core(ott_core, CLIENT_OTT_CORE_VERSION)
    ):
        return f"需要 OTT Core {ott_core}，客户端为 {CLIENT_OTT_CORE_VERSION}"
    features = requires.get("client_features")
    if isinstance(features, list):
        missing = sorted(
            f for f in features if isinstance(f, str) and f and f not in CLIENT_FEATURES
        )
        if missing:
            return f"缺少客户端能力: {', '.join(missing)}"
    return None


def declared_script_secrets(source: dict) -> list[str]:
    """提取 manifest 脚本源声明的 permissions.secrets（容错，缺省为空）。

    信任边界：仅 manifest 声明的凭据名会传给沙箱，脚本无法自行请求任意凭据。
    """
    permissions = source.get("permissions")
    if not isinstance(permissions, dict):
        return []
    raw = permissions.get("secrets")
    if not isinstance(raw, list):
        return []
    return [s for s in raw if isinstance(s, str) and s]


def declared_script_network(source: dict) -> list[str]:
    """提取 manifest 脚本源声明的 permissions.network 域名白名单（容错，缺省为空）。

    空 → 沙箱内一切 http(s) 请求被拒（deny-by-default）。
    """
    permissions = source.get("permissions")
    if not isinstance(permissions, dict):
        return []
    raw = permissions.get("network")
    if not isinstance(raw, list):
        return []
    return [h for h in raw if isinstance(h, str) and h.strip()]


def declared_script_api_level(source: dict) -> int | None:
    """提取 manifest 脚本源声明的 rights.min_api_level（容错，缺省 None）。

    None → 无版本门槛；高于客户端 CLIENT_API_LEVEL 的脚本被跳过。
    """
    rights = source.get("rights")
    if not isinstance(rights, dict):
        return None
    level = rights.get("min_api_level")
    if isinstance(level, int) and not isinstance(level, bool) and level > 0:
        return level
    return None


# rule 的 schedule.mode → 客户端 RefreshPolicy（manual=on_demand；hourly/daily/
# weekly 映射 interval_seconds）。v1.2 提案会把该字段提升为 source 公共 refresh。
_REFRESH_MODE_INTERVALS = {
    "manual": ("on_demand", 0),
    "hourly": ("interval", 3600),
    "daily": ("interval", 86400),
    "weekly": ("interval", 604800),
}


def declared_refresh_policy(source: dict) -> dict | None:
    """提取 source 声明的刷新策略（公共 refresh 优先，rule.schedule 兼容）。

    未知/非法 mode 返回 None（走客户端推断）；只接受正整数 interval 的
    hourly/daily/weekly 与 manual。
    """
    raw = source.get("refresh")
    if not isinstance(raw, dict):
        rule = source.get("rule")
        if isinstance(rule, dict):
            raw = rule.get("schedule")
    if not isinstance(raw, dict):
        return None
    mode = raw.get("mode")
    if mode not in _REFRESH_MODE_INTERVALS:
        return None
    policy_mode, interval_seconds = _REFRESH_MODE_INTERVALS[mode]
    # cache_ttl_seconds 不是源声明的刷新间隔：它是 catalog 对 static 源的后台
    # 复查间隔（ADR-016 B1），不映射进 RefreshPolicy。
    return {"mode": policy_mode, "interval_seconds": interval_seconds}


def normalize_bridge_response(data: dict, max_content_bytes: int = 0) -> list[dict]:
    """按 generic-http 契约把桥接响应归一化为 entry 列表。

    单条：``{title, content, ...}``；列表：``{"entries": [{...}, ...]}``。
    entry_id 缺省时从 content hash 派生稳定 id（重复内容去重）。
    只做 dict/字符串/字节运算，不碰网络与日志；authority 注入仍在
    调用方（``_BridgeClient.list_entries``）。

    有意保留的边界口径（仅边缘输入，勿“修正”）：
    - 非 dict 条目与空/空白 content 条目直接丢弃，不产出占位 entry；
    - content 先 strip 再截断；``max_content_bytes`` 为 0 表示不限；
    - 超限截断按 UTF-8 字节切、``errors="ignore"`` 解码，避免切片
      落在多字节字符中间；entry_id hash 与 char_count 均按截断后
      的 content 算，preview 回退取截断后 content 的前 80 字符；
    - title / source_key 缺省文案分别为“桥接文本”/“bridge”；
      preview 缺省为 content 前 80 字符；tags 非 list 时为空 list。
    """
    if isinstance(data.get("entries"), list):
        raw_items = data["entries"]
    else:
        raw_items = [data]
    entries: list[dict] = []
    for item in raw_items:
        if not isinstance(item, dict):
            continue
        content = item.get("content")
        if not isinstance(content, str) or not content.strip():
            continue
        content = content.strip()
        if max_content_bytes:
            # 按 UTF-8 字节数安全截断（避免切片落在多字节字符中间）
            encoded = content.encode("utf-8")
            if len(encoded) > max_content_bytes:
                content = encoded[:max_content_bytes].decode("utf-8", errors="ignore")
        entry_id = str(item.get("entry_id") or "") or (
            "bridge:" + hashlib.sha256(content.encode("utf-8")).hexdigest()[:16]
        )
        entries.append(
            {
                "entry_id": entry_id,
                "title": str(item.get("title") or "") or "桥接文本",
                "content": content,
                "preview": str(item.get("preview") or "") or content[:80],
                "source_key": str(item.get("source_key") or "") or "bridge",
                "char_count": len(content),
                "content_mode": "inline",
                "current_revision_id": "v1",
                "tags": item.get("tags") if isinstance(item.get("tags"), list) else [],
                "category": str(item.get("category") or "") or "",
            }
        )
    return entries


__all__ = [
    "CLIENT_FEATURES",
    "CLIENT_OTT_CORE_VERSION",
    "compare_versions",
    "declared_refresh_policy",
    "declared_script_api_level",
    "declared_script_network",
    "declared_script_secrets",
    "normalize_bridge_response",
    "repo_incompatibility",
    "satisfies_ott_core",
]
