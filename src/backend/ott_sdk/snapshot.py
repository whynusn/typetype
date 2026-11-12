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
与 ``integration/refresh_policy.RefreshPolicy`` 一致（非法模式 →
``on_demand``、非整数或负 interval → ``0``、static 永不过期 →
``next_refresh_at`` 为 ``None``），但本模块不 import 该类，
保持 ott_sdk 仅标准库、可独立引用。
"""

from __future__ import annotations

MODE_STATIC = "static"
MODE_INTERVAL = "interval"
MODE_ON_DEMAND = "on_demand"

_VALID_MODES = frozenset({MODE_STATIC, MODE_INTERVAL, MODE_ON_DEMAND})


def relative_time(seconds: float) -> str:
    """秒差 → 「刚刚 / N 分钟前 / N 小时前 / N 天前」。

    负值按 0 计（原实现 ``max(0, seconds)``）；边界与原实现一致：
    <60 秒为「刚刚」，<60 分钟按整分钟，<24 小时按整小时，其余按整天。
    """
    seconds = max(0, seconds)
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
    mode = raw_mode if raw_mode in _VALID_MODES else MODE_ON_DEMAND
    raw_interval = policy.get("interval_seconds", 0)
    interval = raw_interval if isinstance(raw_interval, int) else 0
    return mode, max(interval, 0)


def snapshot_next_refresh_at(
    mode: str, interval_seconds: int, captured_at: float
) -> float | None:
    """策略到期时间：static → None；interval>0 → captured+interval；
    其余（on_demand 或 interval≤0）→ captured_at 本身。"""
    if mode == MODE_STATIC:
        return None
    if interval_seconds > 0:
        return captured_at + interval_seconds
    return captured_at


def decorate_snapshot(entry: dict, now: float) -> dict:
    """给一条快照加 freshness 装饰（不改原 dict，返回新 dict）。

    captured 非数值时跳过 captured 段（含 freshness 与
    next_refresh_at）；checked 非数值时跳过 checked 段；与原
    ``_decorate`` 的段开关一致。interval 段 freshness 为
    ``next_refresh_at > now`` 时 fresh 否则 stale（等于 now 即 stale）；
    on_demand 段为 ``on_demand``；其余（static）为 fresh。
    """
    decorated = dict(entry)
    mode, interval = _policy_mode_and_interval(entry.get("refresh_policy"))
    captured = entry.get("captured_at")
    checked = entry.get("last_checked_at")
    if isinstance(captured, (int, float)):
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
    if isinstance(checked, (int, float)):
        decorated["last_checked_at"] = checked
        decorated["last_checked_relative"] = relative_time(now - checked)
        decorated["checked_without_change"] = bool(
            isinstance(captured, (int, float)) and checked >= captured + 1.0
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
    if snap.get("content_hash") and snap.get("content_hash") in blocked_hashes:
        return False
    if taken_down_authorities and snap.get("_authority") in taken_down_authorities:
        return False
    if repo_states is None:
        return True
    repo_url = str(snap.get("_repo_url") or "").rstrip("/")
    if not repo_url:
        return True
    normalized = {str(url).rstrip("/"): state for url, state in repo_states.items()}
    enabled, trust_state = normalized.get(repo_url, (False, ""))
    if not enabled:
        return False
    return not (snap.get("_source_type") == "ott-script" and trust_state != "verified")


def _snapshot_sort_key(entry: dict) -> tuple[float, str]:
    captured = entry.get("captured_at", 0.0)
    if not isinstance(captured, (int, float)):
        # 原实现直接以该值参与排序，混合类型会在此抛 TypeError；
        # 读路径把畸形值按缺失（0.0）计，排序结果有定义且不崩溃。
        captured = 0.0
    entry_id = entry.get("entry_id", "")
    if not isinstance(entry_id, str):
        entry_id = str(entry_id)
    return (float(captured), entry_id)


def sort_snapshots(entries: list[dict]) -> list[dict]:
    """快照列表排序：captured_at 倒序，同值按 entry_id 倒序。

    与原 ``list`` / ``list_all`` 的 ``sort(..., reverse=True)``
    一致；返回新列表，不改动入参顺序。
    """
    return sorted(entries, key=_snapshot_sort_key, reverse=True)


def unsubscribed_authorities(
    snaps: list[dict],
    repo_states: dict[str, tuple[bool, str]] | None,
) -> set[str]:
    """孤儿快照的 authority 集：快照有归属 url 且该 url（去尾斜杠后）
    不在配置订阅中。无配置（None）时返回空集（不过滤）。"""
    if repo_states is None:
        return set()
    known = {str(url).rstrip("/") for url in repo_states}
    return {
        str(snap.get("_authority", ""))
        for snap in snaps
        if snap.get("_repo_url") and str(snap.get("_repo_url")).rstrip("/") not in known
    }
