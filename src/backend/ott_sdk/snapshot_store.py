"""OTT 快照存储写路径纯核心（Phase 3b-part24）。

仅标准库的纯决策/纯变换：无 Qt、无网络、无磁盘 IO、无应用配置、
无日志。调用方（``integration/entry_snapshot_store.py``）只剩磁盘
遍历、原子写与目录清理薄壳，语义与原实现一致。

覆盖原实现中“物化落盘 → 保留最近 N 条 → interval 到期判定”
这一写/调度路径的全部纯部分：

- ``authority_dir_name``：authority → sha256 前 12 位目录名（原
  ``EntrySnapshotStore._authority_hash``；哈希不可逆，读路径仍靠
  快照内冗余 ``_authority`` 字段反查）。
- ``snapshot_file_name``：entry_id → 快照文件名（原
  ``EntrySnapshotStore._path`` 的文件段）。
- ``normalize_prune_limit``：保留条数钳制（原 ``prune`` /
  ``prune_stale`` 的 ``max(1, max_per_source or self._max_per_source)``；
  调用方传参为 None 时用 store 默认值）。
- ``build_snapshot_payload``：快照写盘 payload 组装（原
  ``EntrySnapshotStore.save`` 的 payload 段）：entry 原字段 +
  ``captured_at`` + ``refresh_policy`` dict + ``next_refresh_at``；
  ``fingerprint`` 非 None 时写 ``snap_fingerprint``；
  ``last_checked_at`` 解析口径与原实现逐行一致——显式传入 >
  entry 自带 > 旧快照 ``last_checked_at``（缺失时回退其
  ``captured_at``）> 无旧快照时本次 ``captured_at``；解析出非
  数值时不覆盖（entry 自带非数值时展开原值保留，entry 无该
  字段且旧快照两字段皆无时字段缺失）。
- ``select_prune_victims`` / ``select_stale_prune_victims``：保留
  最近 N 条的删除集（原 ``prune`` / ``prune_stale`` 的切片段；
  入参须已按 ``ott_sdk.snapshot.sort_snapshots`` 排好序，即
  ``captured_at`` 倒序；``prune_stale`` 先滤掉 live_ids 再切片，
  live 条目永不删除）。
- ``is_snapshot_due``：interval 到期判定（原
  ``EntrySnapshotStore.due_for_refresh`` 的单条判定段）：模式按
  ``RefreshPolicy.from_dict`` 口径归一化（非 dict → on_demand、
  非法模式 → on_demand），仅 interval 模式且 ``next_refresh_at``
  为数值且 ≤ now 时到期；static / on_demand 永不返回（原实现
  的 ``policy.mode != MODE_INTERVAL`` 跳过段）。

不在本模块内：磁盘遍历、原子写、目录清理（存储层 IO）、
``RefreshPolicy`` 对象本身（配置层）与 ``next_refresh_at`` 的
计算（调用方按策略算好传入，static 为 None 时本模块不消费
其值——``is_snapshot_due`` 只认 interval 模式）。
"""

from __future__ import annotations

import hashlib
import math
from typing import Any

MODE_STATIC = "static"
MODE_INTERVAL = "interval"
MODE_ON_DEMAND = "on_demand"

_VALID_MODES = frozenset({MODE_STATIC, MODE_INTERVAL, MODE_ON_DEMAND})


def authority_dir_name(authority: str) -> str:
    """authority → 快照子目录名：sha256 hexdigest 前 12 位。"""
    return hashlib.sha256(authority.encode("utf-8")).hexdigest()[:12]


def snapshot_file_name(entry_id: str) -> str:
    """entry_id → 快照文件名。"""
    return f"{entry_id}.json"


def normalize_prune_limit(max_per_source: int | None, default: int) -> int:
    """保留条数钳制：调用方显式值优先（falsy 时回退默认值），下限 1。"""
    return max(1, max_per_source or default)


def _resolve_checked_at(
    last_checked_at: float | None,
    entry: dict,
    previous: dict | None,
    captured_at: float,
) -> float | None:
    """``last_checked_at`` 解析：显式 > entry 自带 > 旧快照 > 本次捕获。

    旧快照段与原 ``save`` 逐行一致：``previous.get("last_checked_at",
    previous.get("captured_at"))``——旧快照有检查时间用检查时间，
    否则回退其捕获时间，两者皆无返回 None；无旧快照时用本次
    ``captured_at``。返回值非数值时调用方不覆盖 payload（entry
    自带非数值时展开原值保留；entry 无该字段且旧快照两字段皆无
    时字段缺失）。
    """
    checked = last_checked_at
    if checked is None:
        checked = entry.get("last_checked_at")
    if checked is None:
        if previous is None:
            checked = captured_at
        else:
            checked = previous.get("last_checked_at", previous.get("captured_at"))
    if isinstance(checked, bool) or not isinstance(checked, (int, float)):
        return None
    try:
        stamp = float(checked)
    except OverflowError:
        return None
    # ADR-700：NaN/inf/超界检查时间不写回 payload 毒化驻留
    if not math.isfinite(stamp) or not 0.0 <= stamp <= 253402300799.0:
        return None
    return stamp


def build_snapshot_payload(
    entry: dict,
    captured_at: float,
    policy_dict: dict,
    next_refresh_at: float | None,
    fingerprint: str | None = None,
    last_checked_at: float | None = None,
    previous: dict | None = None,
) -> dict:
    """组装一条快照写盘 payload（不改入参 entry，返回新 dict）。

    ``policy_dict`` 与 ``next_refresh_at`` 由调用方按
    ``RefreshPolicy`` 算好传入（``to_dict()`` /
    ``next_refresh_at(captured_at)``）；本函数只做拼装与
    ``last_checked_at`` 解析，不 import 配置层。
    """
    payload: dict[str, Any] = {
        **entry,
        "captured_at": captured_at,
        "refresh_policy": policy_dict,
        "next_refresh_at": next_refresh_at,
    }
    if fingerprint is not None:
        payload["snap_fingerprint"] = fingerprint
    checked_at = _resolve_checked_at(last_checked_at, entry, previous, captured_at)
    if checked_at is not None:
        payload["last_checked_at"] = checked_at
    else:
        # ADR-700：entry 自带毒化检查时间不经展开写回驻留
        payload.pop("last_checked_at", None)
    return payload


def select_prune_victims(sorted_entries: list[dict], limit: int) -> list[dict]:
    """保留最近 ``limit`` 条后的删除集：已排序列表的 ``[limit:]`` 段。"""
    return sorted_entries[limit:]


def select_stale_prune_victims(
    sorted_entries: list[dict], live_ids: set[str], limit: int
) -> list[dict]:
    """只清理不再活跃的旧快照的删除集：先滤 live，再取 ``[limit:]`` 段。"""
    stale = [
        e
        for e in sorted_entries
        if not isinstance(e.get("entry_id"), str) or e["entry_id"] not in live_ids
    ]
    return stale[limit:]


def _policy_mode(policy: dict | None) -> str:
    """``RefreshPolicy.from_dict`` 的模式归一化口径：非法 → on_demand。"""
    if not isinstance(policy, dict):
        return MODE_ON_DEMAND
    raw_mode = policy.get("mode", "")
    if isinstance(raw_mode, str) and raw_mode in _VALID_MODES:
        return raw_mode
    return MODE_ON_DEMAND


def is_snapshot_due(
    policy: dict | None, next_refresh_at: float | None, now: float
) -> bool:
    """单条快照是否 interval 到期：仅 interval 模式且到期时间数值 ≤ now。"""
    if _policy_mode(policy) != MODE_INTERVAL:
        return False
    if isinstance(next_refresh_at, bool) or not isinstance(
        next_refresh_at, (int, float)
    ):
        return False
    try:
        stamp = float(next_refresh_at)
    except OverflowError:
        return False
    return math.isfinite(stamp) and stamp <= now
