"""动态源健康状态持久化（per-authority，供开源文库源组头展示）。

ADR-685：写失败不再静默丢弃——暂存待落盘状态（读含暂存、
下次 update / flush_pending 重试），删除失败记墓碑防复活。

与 EntrySnapshotStore 分离：快照是「条目内容」的磁盘事实源，本 store
只记录该源的检查/健康状态（last_checked_at / last_success_at /
last_error / consecutive_failures），供 UI 区分「内容多久前更新」与
「最近一次刷新是否成功」。写失败静默，绝不阻塞刷新主流程。
"""

from __future__ import annotations

import copy
import hashlib
import math
import json
import threading
import time
from pathlib import Path
from typing import Any

from ..utils.atomic_write import atomic_write_text
from ..utils.file_lock import sidecar_lock
from ..utils.cache_quota import (
    SOURCE_STATUS_MAX_BYTES,
    SOURCE_STATUS_MAX_FILES,
    maybe_prune_cache,
)
from ..utils.file_read import open_regular_file
from ..utils.safe_json import bounded_json_load
from ..utils.safe_numbers import clamp_count, finite_float, finite_int


def _authority_hash(authority: str) -> str:
    return hashlib.sha256(authority.encode("utf-8")).hexdigest()[:12]


# ADR-701：源状态读回值域。state 只认三枚举，时间戳只认有限
# epoch 秒（9999 年内，同 ADR-700），文本字段只认 str 且有界，
# refresh_policy 归一枚举 + interval 钳一年；未知键丢弃。
_VALID_STATES = frozenset({"unknown", "ok", "failed"})
_VALID_POLICY_MODES = frozenset({"static", "interval", "on_demand"})
_MAX_TIMESTAMP = 253402300799.0
_MAX_INTERVAL_SECONDS = 366 * 86400
_TEXT_KEYS = (
    "message",
    "last_error",
    "source_label",
    "source_type",
    "repo_id",
    "repo_name",
    "repo_url",
)
_TIMESTAMP_KEYS = ("last_checked_at", "last_success_at", "last_error_at")


def _safe_text(value: Any, limit: int = 4096) -> str:
    if not isinstance(value, str):
        return ""
    return "".join(
        "\ufffd" if 0xD800 <= ord(ch) <= 0xDFFF else ch for ch in value[:limit]
    )


def _safe_timestamp(value: Any) -> float | int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    try:
        number = float(value)
    except OverflowError:
        return None
    if not math.isfinite(number) or not 0.0 <= number <= _MAX_TIMESTAMP:
        return None
    return value


def _safe_policy(value: Any) -> dict[str, Any] | None:
    if not isinstance(value, dict):
        return None
    mode = value.get("mode")
    policy: dict[str, Any] = {
        "mode": mode
        if isinstance(mode, str) and mode in _VALID_POLICY_MODES
        else "on_demand"
    }
    if "interval_seconds" in value:
        interval = value["interval_seconds"]
        policy["interval_seconds"] = (
            min(max(interval, 0), _MAX_INTERVAL_SECONDS)
            if isinstance(interval, int) and not isinstance(interval, bool)
            else 0
        )
    return policy


def sanitize_source_status(value: Any, authority: str) -> dict[str, Any]:
    """源健康状态清洗单点（ADR-701）：合法状态逐字不变。

    authority 以请求方为准（文件内冒充不改归属）；state
    非法回 unknown；时间戳非法回 None（QML 不再收到
    NaN/巨数/字符串日期）；consecutive_failures 钳计数
    值域；文本非 str 回空串；refresh_policy 归一。
    """
    result: dict[str, Any] = {
        "authority": authority,
        "state": "unknown",
        "message": "",
        "last_checked_at": None,
        "last_success_at": None,
        "last_error_at": None,
        "last_error": "",
        "consecutive_failures": 0,
        "source_label": "",
        "source_type": "",
        "repo_id": "",
        "repo_name": "",
        "repo_url": "",
        "refresh_policy": None,
    }
    if not isinstance(value, dict):
        return result
    state = value.get("state")
    if isinstance(state, str) and state in _VALID_STATES:
        result["state"] = state
    for key in _TEXT_KEYS:
        result[key] = _safe_text(value.get(key))
    for key in _TIMESTAMP_KEYS:
        result[key] = _safe_timestamp(value.get(key))
    failures = value.get("consecutive_failures")
    result["consecutive_failures"] = (
        0 if isinstance(failures, bool) else clamp_count(failures)
    )
    result["refresh_policy"] = _safe_policy(value.get("refresh_policy"))
    return result


class SourceStatusStore:
    """per-authority 源健康状态存储（JSON 单文件，原子写）。"""

    def __init__(self, cache_dir: Path) -> None:
        # ADR-675：update 是读-改-写，并发刷新无锁会互相覆盖
        # （20 线程并发失败只记到 1）；RLock 因 update 内调 get
        self._lock = threading.RLock()
        # ADR-685：待落盘状态暂存（authority -> 全量状态）与
        # 待删除墓碑（unlink 失败时防盘上残留复活）
        self._pending: dict[str, dict[str, Any]] = {}
        self._removed: set[str] = set()
        self._root = Path(cache_dir) / "source_status"
        try:
            self._root.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            # 沙箱/只读环境不可写：状态 store 降级为内存 no-op（主流程不阻塞）
            pass

    def _path(self, authority: str) -> Path:
        return self._root / f"{_authority_hash(authority)}.json"

    # ------------------------------------------------------------------
    # 读
    # ------------------------------------------------------------------

    def get(self, authority: str) -> dict[str, Any]:
        """读取状态；不存在或损坏 → 缺省状态。读含暂存（ADR-685）。"""
        with self._lock:
            if authority in self._pending:
                return sanitize_source_status(
                    copy.deepcopy(self._pending[authority]), authority
                )
            if authority in self._removed:
                return self._empty_status(authority)
        return self._get_disk(authority)

    def _get_disk(self, authority: str) -> dict[str, Any]:
        try:
            path = self._path(authority)
            if not path.exists():
                return self._empty_status(authority)
            with open_regular_file(path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            return self._empty_status(authority)
        # ADR-701：读出口清洗，毒化字段不直达 QML/写回驻留
        return sanitize_source_status(data, authority)

    def list_all(self) -> dict[str, dict[str, Any]]:
        """返回全部 authority 状态映射（缺省状态不落盘，由 get 兜底）。"""
        result: dict[str, dict[str, Any]] = {}
        try:
            if not self._root.exists():
                result = {}
            for path in self._root.glob("*.json"):
                if not path.is_file():
                    continue
                try:
                    with open_regular_file(path, encoding="utf-8") as f:
                        raw = bounded_json_load(f)
                except (OSError, json.JSONDecodeError, ValueError, TypeError):
                    continue
                if not isinstance(raw, dict):
                    continue
                authority = raw.get("authority", "")
                # ADR-701：文件名即 authority 哈希，内容冒充
                # 他方 authority 的文件不进映射（防状态串源）
                if (
                    not isinstance(authority, str)
                    or not authority
                    or _authority_hash(authority) != path.stem
                ):
                    continue
                result[authority] = self.get(authority)
        except OSError:
            pass
        # ADR-685：暂存状态叠加、墓碑排除（盘上残留不复活）
        with self._lock:
            for authority in self._removed:
                result.pop(authority, None)
            for authority, status in self._pending.items():
                result[authority] = sanitize_source_status(
                    copy.deepcopy(status), authority
                )
        return result

    def remove(self, authority: str) -> None:
        """删除该源的状态记录（源随订阅删除 / 上游移除时清理）。"""
        if not authority:
            return
        with self._lock:
            self._pending.pop(authority, None)
            try:
                # ADR-679：与 update 同一把旁路锁，删/写不交错复活
                with sidecar_lock(self._path(authority)):
                    self._path(authority).unlink(missing_ok=True)
                self._removed.discard(authority)
            except OSError:
                # ADR-685：删除失败记墓碑，读路径不再复活盘上
                # 残留；flush_pending 重试 unlink
                self._removed.add(authority)

    @staticmethod
    def _empty_status(authority: str) -> dict[str, Any]:
        return sanitize_source_status(None, authority)

    # ------------------------------------------------------------------
    # 写
    # ------------------------------------------------------------------

    def update(self, authority: str, **kwargs: Any) -> bool:
        """更新状态；落盘失败暂存待重试并回 False（ADR-685）。"""
        with self._lock:
            if not authority:
                return False
            self._removed.discard(authority)
            try:
                # ADR-679：线程锁只串行本进程；跨进程读-改-写
                # （consecutive_failures 累加）靠旁路锁串行
                with sidecar_lock(self._path(authority)):
                    return self._update_locked(authority, **kwargs)
            except OSError:
                # 旁路锁本身拿不到（目录不可写等）：无锁降级
                # 计算并暂存，本进程读路径仍是真相
                current = self._mutate(authority, **kwargs)
                self._pending[authority] = current
                return False

    def flush_pending(self) -> bool:
        """重试暂存状态与待删除墓碑（ADR-685，退出前调用）。"""
        with self._lock:
            ok = True
            for authority in list(self._removed):
                try:
                    with sidecar_lock(self._path(authority)):
                        self._path(authority).unlink(missing_ok=True)
                    self._removed.discard(authority)
                except OSError:
                    ok = False
            for authority, status in list(self._pending.items()):
                try:
                    with sidecar_lock(self._path(authority)):
                        disk = self._get_disk(authority)
                        disk_at = finite_float(disk.get("last_checked_at"), -1.0)
                        pend_at = finite_float(status.get("last_checked_at"), -1.0)
                        if disk_at > pend_at:
                            # 他方已写入更新的状态，暂存作废不回退
                            del self._pending[authority]
                            continue
                        if not self._write(authority, status):
                            ok = False
                            continue
                    del self._pending[authority]
                except OSError:
                    ok = False
            return ok

    def _write(self, authority: str, current: dict[str, Any]) -> bool:
        # ADR-701：落盘前最后一道清洗，暂存/写回不带毒化字段
        current = sanitize_source_status(current, authority)
        try:
            path = self._path(authority)
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_write_text(
                path, json.dumps(current, ensure_ascii=False, indent=2), mode=0o600
            )
        except OSError:
            return False
        # ADR-667：状态文件 per-authority 无界累积且 list_all 全量
        # 读取——总量配额淘汰最旧者（淘汰只丢健康展示，不丢内容）。
        maybe_prune_cache(
            self._root,
            suffixes={".json"},
            max_bytes=SOURCE_STATUS_MAX_BYTES,
            max_files=SOURCE_STATUS_MAX_FILES,
            protect=path,
        )
        return True

    def _update_locked(
        self,
        authority: str,
        *,
        state: str,
        message: str = "",
        checked_at: float | None = None,
        source_label: str = "",
        source_type: str = "",
        repo_id: str = "",
        repo_name: str = "",
        repo_url: str = "",
        refresh_policy: dict | None = None,
    ) -> bool:
        """按 authority 更新健康状态（成功清零连续失败，失败累加）。"""
        current = self._mutate(
            authority,
            state=state,
            message=message,
            checked_at=checked_at,
            source_label=source_label,
            source_type=source_type,
            repo_id=repo_id,
            repo_name=repo_name,
            repo_url=repo_url,
            refresh_policy=refresh_policy,
        )
        if self._write(authority, current):
            self._pending.pop(authority, None)
            return True
        self._pending[authority] = current
        return False

    def _mutate(
        self,
        authority: str,
        *,
        state: str,
        message: str = "",
        checked_at: float | None = None,
        source_label: str = "",
        source_type: str = "",
        repo_id: str = "",
        repo_name: str = "",
        repo_url: str = "",
        refresh_policy: dict | None = None,
    ) -> dict[str, Any]:
        now = finite_float(
            checked_at if checked_at is not None else time.time(), time.time()
        )
        current = self.get(authority)
        failures = finite_int(current.get("consecutive_failures", 0) or 0, 0)
        if state == "ok":
            current.update(
                {
                    "state": "ok",
                    "message": "",
                    "last_checked_at": now,
                    "last_success_at": now,
                    "last_error": "",
                    "consecutive_failures": 0,
                }
            )
        else:
            failures += 1
            current.update(
                {
                    "state": "failed",
                    "message": str(message or "") or "刷新失败",
                    "last_checked_at": now,
                    "last_error_at": now,
                    "last_error": str(message or "") or "刷新失败",
                    "consecutive_failures": failures,
                }
            )
        # 元数据只在调用方显式提供时覆盖（避免失败状态丢失展示名）；
        # ADR-701：非 str 元数据不入状态，策略入参同口径归一
        for key, item in (
            ("source_label", source_label),
            ("source_type", source_type),
            ("repo_id", repo_id),
            ("repo_name", repo_name),
            ("repo_url", repo_url),
        ):
            if isinstance(item, str) and item:
                current[key] = _safe_text(item)
        if refresh_policy is not None:
            current["refresh_policy"] = _safe_policy(refresh_policy)
        return sanitize_source_status(current, authority)
