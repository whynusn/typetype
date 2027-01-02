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
import re
from typing import Any

MODE_STATIC = "static"
MODE_INTERVAL = "interval"
MODE_ON_DEMAND = "on_demand"

_VALID_MODES = frozenset({MODE_STATIC, MODE_INTERVAL, MODE_ON_DEMAND})


# ADR-724：直达面形状口径（身份整串拒绝、计数钳界、删除面
# fail-safe、文件名路径逃逸封堵）。
_MAX_IDENTITY_CHARS = 4096
_MAX_TIMESTAMP = 253402300799.0
_MAX_PRUNE_LIMIT = 1_000_000
_SAFE_FILE_STEM = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,199}$")


def _clean_identity(value: Any) -> str:
    if not isinstance(value, str) or not value.strip():
        return ""
    if len(value) > _MAX_IDENTITY_CHARS or "\x00" in value:
        return ""
    if any(0xD800 <= ord(ch) <= 0xDFFF for ch in value):
        return ""
    return value


def _clean_timestamp(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number) or not 0.0 <= number <= _MAX_TIMESTAMP:
        return None
    return number


def _bounded_copy(value: Any, depth: int = 0) -> Any:
    """有界深拷贝断别名（与 snapshot._bounded_copy 同口径）。"""
    if value is None or isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.encode("utf-8", errors="replace").decode("utf-8")[:4096]
    if isinstance(value, int):
        return value if abs(value) <= 10**18 else None
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if depth >= 8:
        return None
    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            if len(result) >= 1000:
                break
            if isinstance(key, str) and len(key) <= _MAX_IDENTITY_CHARS:
                result[key] = _bounded_copy(item, depth + 1)
        return result
    if isinstance(value, (list, tuple)):
        return [_bounded_copy(item, depth + 1) for item in value[:1000]]
    return None


def _dict_items(value: Any, cap: int = 1_000_000) -> list[dict]:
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


def authority_dir_name(authority: str) -> str:
    """authority → 快照子目录名：sha256 hexdigest 前 12 位。

    非 str/超界/孤立代理 authority 按空串计（ADR-724），
    不裸崩、不把十万字身份驻留进路径拼装。
    """
    clean = authority if isinstance(authority, str) else ""
    if len(clean) > _MAX_IDENTITY_CHARS:
        clean = ""
    return hashlib.sha256(clean.encode("utf-8", errors="replace")).hexdigest()[:12]


def snapshot_file_name(entry_id: str) -> str:
    """entry_id → 快照文件名。

    ADR-724：路径逃逸封堵——安全字符集内的 id 逐字保留
    （``e1`` → ``e1.json``，含 ``bridge:hash`` 冒号形）；含
    ``/``、``\\``、``..``、绝对路径、NUL、超长或非 str 的 id
    改走内容哈希文件名，存/读同函数故往返一致，绝不逃出
    authority 目录。
    """
    clean = entry_id if isinstance(entry_id, str) else ""
    if _SAFE_FILE_STEM.match(clean) and ".." not in clean:
        return f"{clean}.json"
    digest = hashlib.sha256(clean.encode("utf-8", errors="replace")).hexdigest()[:32]
    return f"id-{digest}.json"


def _clean_limit(value: Any) -> int | None:
    if not isinstance(value, int) or isinstance(value, bool):
        return None
    return min(max(value, 1), _MAX_PRUNE_LIMIT)


def normalize_prune_limit(max_per_source: int | None, default: int) -> int:
    """保留条数钳制：调用方显式值优先（falsy 时回退默认值），下限 1。

    ADR-724：只认真 int（``"5"``/``"false"``/bool/float/巨数
    不冒充），毒化显式值回退默认值，默认值毒化回 1。
    """
    if isinstance(max_per_source, int) and not isinstance(max_per_source, bool):
        if max_per_source != 0:
            return _clean_limit(max_per_source) or 1
    return _clean_limit(default) or 1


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

    ADR-724：entry 有界深拷贝断别名（正文保全）、captured_at/
    next_refresh_at 只认有限 epoch、policy 归一枚举+interval
    钳制、fingerprint 只认有界身份串——毒化不经展开落盘驻留。
    """
    clean_entry: dict[str, Any] = (
        _bounded_copy(entry) if isinstance(entry, dict) else {}
    )
    if isinstance(entry, dict) and isinstance(entry.get("content"), str):
        clean_entry["content"] = (
            entry["content"].encode("utf-8", errors="replace").decode("utf-8")
        )
    clean_captured = _clean_timestamp(captured_at)
    captured_value = clean_captured if clean_captured is not None else 0.0
    mode = _policy_mode(policy_dict)
    raw_interval = (
        policy_dict.get("interval_seconds", 0) if isinstance(policy_dict, dict) else 0
    )
    interval = (
        min(max(raw_interval, 0), 366 * 86400)
        if isinstance(raw_interval, int) and not isinstance(raw_interval, bool)
        else 0
    )
    clean_policy: dict[str, Any] = {"mode": mode}
    if isinstance(policy_dict, dict) and "interval_seconds" in policy_dict:
        clean_policy["interval_seconds"] = interval
    payload: dict[str, Any] = {
        **clean_entry,
        "captured_at": captured_value,
        "refresh_policy": clean_policy,
        "next_refresh_at": _clean_timestamp(next_refresh_at),
    }
    clean_fingerprint = _clean_identity(fingerprint)
    if clean_fingerprint:
        payload["snap_fingerprint"] = clean_fingerprint
    checked_at = _resolve_checked_at(
        last_checked_at,
        entry if isinstance(entry, dict) else {},
        previous if isinstance(previous, dict) else None,
        captured_value,
    )
    if checked_at is not None:
        payload["last_checked_at"] = checked_at
    else:
        # ADR-700：entry 自带毒化检查时间不经展开写回驻留
        payload.pop("last_checked_at", None)
    return payload


def _clean_victim_limit(limit: Any) -> int | None:
    """删除集 limit：真 int 且 ≥0 才有效；毒化/负数回 None（不删）。"""
    if not isinstance(limit, int) or isinstance(limit, bool) or limit < 0:
        return None
    return min(limit, _MAX_PRUNE_LIMIT)


def select_prune_victims(sorted_entries: list[dict], limit: int) -> list[dict]:
    """保留最近 ``limit`` 条后的删除集：已排序列表的 ``[limit:]`` 段。

    ADR-724 删除面 fail-safe：limit 毒化/负数（旧 ``[-1:]``
    几乎删光）一律不删；limit=0 保留旧口径（全删）。
    """
    clean_limit = _clean_victim_limit(limit)
    if clean_limit is None:
        return []
    return _dict_items(sorted_entries)[clean_limit:]


def select_stale_prune_victims(
    sorted_entries: list[dict], live_ids: set[str], limit: int
) -> list[dict]:
    """只清理不再活跃的旧快照的删除集：先滤 live，再取 ``[limit:]`` 段。

    ADR-724：live_ids 形状毒化（str 逐字冒充等）或 limit
    毒化/负数一律不删，live 条目永不误删。
    """
    clean_limit = _clean_victim_limit(limit)
    if clean_limit is None:
        return []
    if isinstance(live_ids, (str, bytes, dict)) or live_ids is None:
        return []
    live: set[str] = set()
    try:
        iterator = iter(live_ids)
    except TypeError:
        return []
    for item in iterator:
        if len(live) >= 100_000:
            break
        clean = _clean_identity(item)
        if clean:
            live.add(clean)
    stale = [
        e
        for e in _dict_items(sorted_entries)
        if _clean_identity(e.get("entry_id")) not in live
        or not _clean_identity(e.get("entry_id"))
    ]
    return stale[clean_limit:]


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
    clean_now = _clean_timestamp(now)
    if clean_now is None:
        return False
    return 0.0 <= stamp <= _MAX_TIMESTAMP and stamp <= clean_now
