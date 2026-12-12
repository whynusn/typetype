"""OTT 快照目录读取模型（Phase 3b-part6）。

仅标准库的纯决策/纯变换：无 Qt、无网络、无磁盘 IO、无应用配置、
无日志。调用方（快照存储层做磁盘读、目录服务层做订阅配置与
物化）只剩薄壳，语义与原实现一致。

覆盖原实现中“进入开源文库先看已存快照”这一读路径的全部纯部分：

- ``relative_time``：秒差 → UI 相对时间文案（原
  ``snapshot_catalog_service._relative_time``）。
- ``sort_snapshots``：快照列表排序（原 ``EntrySnapshotStore.list``
  与 ``list_all`` 的排序键：``captured_at`` 倒序、同值按 ``entry_id``
  倒序；缺失分别按 ``0.0`` / ``""`` 计）。
- ``is_snapshot_visible``：视图过滤（原
  ``SnapshotCatalogService._is_visible``）：屏蔽清单命中隐藏、
  订阅已禁用隐藏、L3 脚本源只在仓库 ``verified`` 时可见。
- ``decorate_snapshot``：freshness 装饰（原
  ``SnapshotCatalogService._decorate``）：按刷新策略模式与
  ``captured_at`` / ``last_checked_at`` 算 ``freshness``、
  ``next_refresh_at`` 与相对时间文案。
- ``unsubscribed_authorities``：孤儿快照判定（原
  ``SnapshotCatalogService._purge_unsubscribed`` 的 doomed 集）：
  快照归属的订阅 url 已不在配置中即为孤儿。

不在本模块内：刷新策略的用户覆盖与推断（配置层）、策略到期
判定中的状态存储读（``_is_due``）、物化与指纹（写路径）、
磁盘遍历与原子写（存储层 IO）。策略模式与到期时间的取值口径
与 ``ott_sdk/refresh_policy.RefreshPolicy`` 一致（非法模式 →
``on_demand``、非整数或负 interval → ``0``、static 永不过期 →
``next_refresh_at`` 为 ``None``），但本模块不 import 该类，
保持 ott_sdk 仅标准库、可独立引用。
"""

from __future__ import annotations

import math
from typing import Any

MODE_STATIC = "static"
MODE_INTERVAL = "interval"
MODE_ON_DEMAND = "on_demand"

_VALID_MODES = frozenset({MODE_STATIC, MODE_INTERVAL, MODE_ON_DEMAND})

# ADR-700：快照读回信封值域。时间戳只认有限 epoch 秒（9999 年内），
# interval 上限一年（联邦映射最长 weekly，用户覆盖再长也无调度意义，
# 钳制防 captured+interval 溢出）；身份/正文字段只认 str。
MAX_SNAPSHOT_TIMESTAMP = 253402300799.0
MAX_REFRESH_INTERVAL_SECONDS = 366 * 86400
_TIMESTAMP_KEYS = frozenset({"captured_at", "last_checked_at", "next_refresh_at"})
_POLICY_KEYS = frozenset({"refresh_policy", "_refresh_policy"})
_STRING_KEYS = frozenset(
    {
        "entry_id",
        "_authority",
        "title",
        "content",
        "content_hash",
        "snap_fingerprint",
        "_repo_url",
        "_repo_id",
        "_repo_name",
        "_source_label",
        "_source_type",
        "_source_id",
        "source_label",
    }
)


def _finite_timestamp(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number) or not 0.0 <= number <= MAX_SNAPSHOT_TIMESTAMP:
        return None
    return number


def _bounded_scalar(value: Any) -> bool:
    if value is None or isinstance(value, (str, bool)):
        return True
    if isinstance(value, int):
        return abs(value) <= 10**18
    return isinstance(value, float) and math.isfinite(value)


# ADR-724：直达面形状收口的字段量级（身份整串拒绝、展示截断、
# 正文不截断但换孤立代理；未知字段有界拷贝断别名）。
_MAX_IDENTITY_CHARS = 4096
_MAX_DISPLAY_CHARS = 512
_MAX_UNKNOWN_STR_CHARS = 4096
_MAX_LIST_ITEMS = 1000
_MAX_DICT_KEYS = 1000
_IDENTITY_KEYS = frozenset(
    {
        "entry_id",
        "_authority",
        "content_hash",
        "snap_fingerprint",
        "_repo_id",
        "_source_type",
        "_source_id",
    }
)
_DISPLAY_KEYS = frozenset({"title", "_repo_name", "_source_label", "source_label"})


def _clean_identity(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    if len(value) > _MAX_IDENTITY_CHARS or "\x00" in value:
        return ""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return ""
    return value


def _clean_display(value: Any, max_chars: int = _MAX_DISPLAY_CHARS) -> str:
    if not isinstance(value, str):
        return ""
    text = value.encode("utf-8", errors="replace").decode("utf-8")
    return text[:max_chars]


def _clean_content(value: Any) -> str:
    if not isinstance(value, str):
        return ""
    return value.encode("utf-8", errors="replace").decode("utf-8")


def _clean_url(value: Any) -> str:
    return _clean_identity(value)


def _bounded_copy(value: Any, depth: int = 0) -> Any:
    """有界深拷贝：断别名、毒化嵌套不驻留（ADR-724）。

    dict 只留 str 键（≤1000 键）、list ≤1000 项、深度 ≤8；
    str 截 4096（正文 content 键在调用方单独保全）、巨数/NaN
    丢弃为 None。环结构靠深度封顶终止。
    """
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return _clean_display(value, _MAX_UNKNOWN_STR_CHARS)
    if isinstance(value, int):
        return value if abs(value) <= 10**18 else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if depth >= 8:
        return None
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if len(result) >= _MAX_DICT_KEYS:
                break
            if isinstance(key, str) and len(key) <= _MAX_IDENTITY_CHARS:
                result[key] = _bounded_copy(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_bounded_copy(item, depth + 1) for item in value[:_MAX_LIST_ITEMS]]
    return None


def _dict_items(value: Any, cap: int = 1_000_000) -> list[dict]:
    """容器入参物化为 dict 列表：str/dict 不逐字/逐键冒充，
    generator 只消费一遍且扫描有界（ADR-724）。"""
    if isinstance(value, (str, bytes, dict)) or value is None:
        return []
    result: list[dict] = []
    try:
        iterator = iter(value)
    except TypeError:
        return []
    for item in iterator:
        if len(result) >= cap:
            break
        if isinstance(item, dict):
            result.append(item)
    return result


def _identity_set(value: Any, cap: int = 100_000) -> set[str]:
    """屏蔽/下架集清洗：str 不逐字冒充集合（ADR-724）。"""
    if isinstance(value, (str, bytes, dict)) or value is None:
        return set()
    result: set[str] = set()
    try:
        iterator = iter(value)
    except TypeError:
        return set()
    for item in iterator:
        if len(result) >= cap:
            break
        clean = _clean_identity(item)
        if clean:
            result.add(clean)
    return result


def _sanitize_policy(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    mode, interval = _policy_mode_and_interval(value)
    policy: dict[str, Any] = {"mode": mode}
    if "interval_seconds" in value:
        policy["interval_seconds"] = interval
    return policy


def sanitize_snapshot_entry(value: Any) -> dict[str, Any] | None:
    """快照读回清洗单点（ADR-700）：合法快照逐字不变（含键序）。

    时间戳非法（超大 int/NaN/bool/负数）丢键（排序/装饰按缺失计）；
    refresh_policy 归一枚举 + interval 钳制；身份/标题/正文非 str
    丢弃（list 正文不再冒充可载入）；其余字段只留有界标量与标量
    列表，未知嵌套结构丢弃（同 ADR-699 落盘口径）。
    """
    if not isinstance(value, dict):
        return None
    clean: dict[str, Any] = {}
    for key, item in value.items():
        if len(clean) >= _MAX_DICT_KEYS:
            break
        if not isinstance(key, str) or len(key) > _MAX_IDENTITY_CHARS:
            continue
        if key in _TIMESTAMP_KEYS:
            stamp = _finite_timestamp(item)
            if stamp is not None:
                clean[key] = item if isinstance(item, int) else stamp
        elif key in _POLICY_KEYS:
            policy = _sanitize_policy(item)
            if policy is not None:
                clean[key] = policy
        elif key in _IDENTITY_KEYS:
            identity = _clean_identity(item)
            if identity:
                clean[key] = identity
        elif key in _DISPLAY_KEYS:
            if isinstance(item, str):
                clean[key] = _clean_display(item)
        elif key == "content":
            if isinstance(item, str):
                clean[key] = _clean_content(item)
        elif key == "_repo_url":
            url = _clean_url(item)
            if url:
                clean[key] = url
        elif key in _STRING_KEYS:
            if isinstance(item, str):
                clean[key] = _clean_display(item, _MAX_UNKNOWN_STR_CHARS)
        elif isinstance(item, str):
            clean[key] = _clean_display(item, _MAX_UNKNOWN_STR_CHARS)
        elif _bounded_scalar(item):
            clean[key] = item
        elif isinstance(item, list) and all(
            _bounded_scalar(v) for v in item[:_MAX_LIST_ITEMS]
        ):
            clean[key] = [
                _clean_display(v, _MAX_UNKNOWN_STR_CHARS) if isinstance(v, str) else v
                for v in item[:_MAX_LIST_ITEMS]
                if _bounded_scalar(v)
            ]
    return clean


def relative_time(seconds: float) -> str:
    """秒差 → 「刚刚 / N 分钟前 / N 小时前 / N 天前」。

    负值按 0 计（原实现 ``max(0, seconds)``）；边界与原实现一致：
    <60 秒为「刚刚」，<60 分钟按整分钟，<24 小时按整小时，其余按整天。
    """
    if isinstance(seconds, bool) or not isinstance(seconds, (int, float)):
        return "刚刚"
    try:
        seconds = float(seconds)
    except OverflowError:
        return "刚刚"
    if not math.isfinite(seconds):
        return "刚刚"
    seconds = min(max(0.0, seconds), MAX_SNAPSHOT_TIMESTAMP)
    if seconds < 60:
        return "刚刚"
    minutes = int(seconds // 60)
    if minutes < 60:
        return f"{minutes} 分钟前"
    hours = int(minutes // 60)
    if hours < 24:
        return f"{hours} 小时前"
    return f"{int(hours // 24)} 天前"


def _policy_mode_and_interval(policy: dict | None) -> tuple[str, int]:
    """从快照内 ``refresh_policy`` dict 取（模式，interval 秒）。

    口径与 ``RefreshPolicy.from_dict`` 一致：非 dict → 默认
    ``on_demand``；非法模式 → ``on_demand``；非整数 interval → 0；
    负 interval → 0（``RefreshPolicy.__post_init__`` 的钳制）。
    """
    if not isinstance(policy, dict):
        return MODE_ON_DEMAND, 0
    raw_mode = policy.get("mode", "")
    # ADR-700：不可哈希 mode（list/dict）入 frozenset 判定本身抛错
    mode = (
        raw_mode
        if isinstance(raw_mode, str) and raw_mode in _VALID_MODES
        else MODE_ON_DEMAND
    )
    raw_interval = policy.get("interval_seconds", 0)
    interval = (
        raw_interval
        if isinstance(raw_interval, int) and not isinstance(raw_interval, bool)
        else 0
    )
    return mode, min(max(interval, 0), MAX_REFRESH_INTERVAL_SECONDS)


def snapshot_next_refresh_at(
    mode: str, interval_seconds: int, captured_at: float
) -> float | None:
    """策略到期时间：static → None；interval>0 → captured+interval；
    其余（on_demand 或 interval≤0）→ captured_at 本身。"""
    clean_mode = (
        mode if isinstance(mode, str) and mode in _VALID_MODES else MODE_ON_DEMAND
    )
    if clean_mode == MODE_STATIC:
        return None
    captured = _finite_timestamp(captured_at)
    if captured is None:
        return None
    interval = (
        min(max(interval_seconds, 0), MAX_REFRESH_INTERVAL_SECONDS)
        if isinstance(interval_seconds, int) and not isinstance(interval_seconds, bool)
        else 0
    )
    if interval > 0:
        return captured + interval
    return captured


def decorate_snapshot(entry: dict, now: float) -> dict:
    """给一条快照加 freshness 装饰（不改原 dict，返回新 dict）。

    captured 非数值时跳过 captured 段（含 freshness 与
    next_refresh_at）；checked 非数值时跳过 checked 段；与原
    ``_decorate`` 的段开关一致。interval 段 freshness 为
    ``next_refresh_at > now`` 时 fresh 否则 stale（等于 now 即 stale）；
    on_demand 段为 ``on_demand``；其余（static）为 fresh。
    """
    if not isinstance(entry, dict):
        return {}
    # ADR-724：有界深拷贝断别名（嵌套 tags/dict 不再与入参共享），
    # 正文 content 保全不截断。
    decorated = _bounded_copy(entry)
    if isinstance(entry.get("content"), str):
        decorated["content"] = _clean_content(entry["content"])
    mode, interval = _policy_mode_and_interval(entry.get("refresh_policy"))
    captured = _finite_timestamp(entry.get("captured_at"))
    checked = _finite_timestamp(entry.get("last_checked_at"))
    clean_now = _finite_timestamp(now)
    if clean_now is None:
        clean_now = captured if captured is not None else 0.0
    now = clean_now
    if captured is not None:
        decorated["captured_at"] = captured
        decorated["last_fetched_relative"] = relative_time(now - captured)
        nra = snapshot_next_refresh_at(mode, interval, float(captured))
        decorated["next_refresh_at"] = nra
        if mode == MODE_INTERVAL:
            decorated["freshness"] = (
                "fresh" if (nra is not None and nra > now) else "stale"
            )
        elif mode == MODE_ON_DEMAND:
            decorated["freshness"] = "on_demand"
        else:
            decorated["freshness"] = "fresh"
    if checked is not None:
        decorated["last_checked_at"] = checked
        decorated["last_checked_relative"] = relative_time(now - checked)
        decorated["checked_without_change"] = bool(
            captured is not None and checked >= captured + 1.0
        )
    return decorated


def is_snapshot_visible(
    snap: dict,
    blocked_hashes: set[str] | frozenset[str],
    repo_states: dict[str, tuple[bool, str]] | None,
    taken_down_authorities: set[str] | frozenset[str] | None = None,
) -> bool:
    """快照是否应出现在目录视图中。

    ``repo_states`` 为订阅 url → (enabled, trust_state)，url 键按
    原 ``_repo_states`` 口径已去尾斜杠；本函数对键再做一次去尾斜杠
    归一化，调用方传原始配置字典亦可。``repo_states`` 为 None（无配置）
    或快照无归属 url 时不过滤订阅段（旧快照缺归属时保守显示）；
    订阅段已知但快照归属 url 不在其中时按 (False, "") 计，即隐藏。
    ``taken_down_authorities``（D6）：源被标记 taken-down 时其快照
    不再提供（本地保留备审计，不删除），与订阅禁用段无关。
    """
    if not isinstance(snap, dict):
        return False
    content_hash = _clean_identity(snap.get("content_hash"))
    if content_hash and content_hash in _identity_set(blocked_hashes):
        return False
    authority = _clean_identity(snap.get("_authority"))
    if authority and authority in _identity_set(taken_down_authorities):
        return False
    if not isinstance(repo_states, dict):
        return True
    repo_url = _clean_url(snap.get("_repo_url")).rstrip("/")
    if not repo_url:
        return True
    normalized: dict[str, tuple[bool, str]] = {}
    for url, state in repo_states.items():
        if len(normalized) >= 10_000:
            break
        clean_url = _clean_url(url).rstrip("/")
        if not clean_url:
            continue
        if isinstance(state, (tuple, list)) and len(state) >= 2:
            normalized[clean_url] = (
                state[0] is True,
                _clean_identity(state[1]),
            )
        else:
            normalized[clean_url] = (False, "")
    enabled, trust_state = normalized.get(repo_url, (False, ""))
    if not enabled:
        return False
    return not (snap.get("_source_type") == "ott-script" and trust_state != "verified")


def _snapshot_sort_key(entry: dict) -> tuple[float, str]:
    # ADR-700：非数值/超大 int/NaN/bool 一律按缺失（0.0）计
    captured = _finite_timestamp(entry.get("captured_at")) or 0.0
    # ADR-724：身份只认有界 str，标量/容器 id 一律按缺失计，
    # 不再 str() 垃圾化参与排序。
    return (captured, _clean_identity(entry.get("entry_id")))


def sort_snapshots(entries: list[dict]) -> list[dict]:
    """快照列表排序：captured_at 倒序，同值按 entry_id 倒序。

    与原 ``list`` / ``list_all`` 的 ``sort(..., reverse=True)``
    一致；返回新列表，不改动入参顺序。
    """
    return sorted(_dict_items(entries), key=_snapshot_sort_key, reverse=True)


def unsubscribed_authorities(
    snaps: list[dict],
    repo_states: dict[str, tuple[bool, str]] | None,
) -> set[str]:
    """孤儿快照的 authority 集：快照有归属 url 且该 url（去尾斜杠后）
    不在配置订阅中。无配置（None）时返回空集（不过滤）。"""
    if not isinstance(repo_states, dict):
        return set()
    known = {
        url
        for url in (_clean_url(u).rstrip("/") for u in list(repo_states)[:10_000])
        if url
    }
    return {
        _clean_identity(snap.get("_authority"))
        for snap in _dict_items(snaps)
        if _clean_url(snap.get("_repo_url")).rstrip("/")
        and _clean_url(snap.get("_repo_url")).rstrip("/") not in known
    }
