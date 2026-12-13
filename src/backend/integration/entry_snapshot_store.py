"""动态源条目快照磁盘存储（纯存储，无网络）。

布局：registry_cache_dir()/snapshots/{authority_hash}/{entry_id}.json
- 列表展示的物化内容落盘，选中载入直接从快照取（不重新执行规则/脚本）
- 保留最近 N 条（prune），旧快照可回看/可继续打
- on_demand 快照虽立即过期，但不入自动调度（防无限刷新循环）

写路径纯核心已抽至 ott_sdk.snapshot_store（Phase 3b-part24）：
目录名/文件名、保留条数钳制、payload 组装与 last_checked_at
解析、prune 删除集与 interval 到期判定；本模块只剩磁盘遍历、
原子写与目录清理。
"""

from __future__ import annotations

import json
from pathlib import Path

from ..ott_sdk.snapshot import sanitize_snapshot_entry, sort_snapshots
from ..utils.atomic_write import atomic_write_text
from ..utils.cache_quota import (
    SNAPSHOT_CACHE_MAX_BYTES,
    SNAPSHOT_CACHE_MAX_FILES,
    maybe_prune_cache,
)
from ..utils.file_read import open_regular_file
from ..utils.safe_json import bounded_json_load
from ..ott_sdk.snapshot_store import (
    authority_dir_name,
    build_snapshot_payload,
    is_snapshot_due,
    normalize_prune_limit,
    select_prune_victims,
    select_stale_prune_victims,
    snapshot_file_name,
)
from ..ott_sdk.refresh_policy import RefreshPolicy

# 兼容别名：tests/test_entry_snapshot_store.py 仍从本模块导入
# _authority_hash；实现已抽至 ott_sdk.snapshot_store。
_authority_hash = authority_dir_name


class EntrySnapshotStore:
    def __init__(self, cache_dir: Path, max_per_source: int = 5) -> None:
        self._root = Path(cache_dir) / "snapshots"
        self._max_per_source = max(1, max_per_source)

    # ------------------------------------------------------------------
    # 内部：路径
    # ------------------------------------------------------------------

    def _dir(self, authority: str) -> Path:
        return self._root / authority_dir_name(authority)

    def _path(self, authority: str, entry_id: str) -> Path:
        return self._dir(authority) / snapshot_file_name(str(entry_id))

    # ------------------------------------------------------------------
    # 写
    # ------------------------------------------------------------------

    def save(
        self,
        entry: dict,
        captured_at: float,
        policy: RefreshPolicy,
        fingerprint: str | None = None,
        last_checked_at: float | None = None,
    ) -> bool:
        """写快照；fingerprint 为内容指纹（非 None 时写入 snap_fingerprint）。

        snap_fingerprint 供 revalidate / 手动刷新做「内容未变」判定：指纹
        相同且归属元数据未变时保留原 captured_at（freshness 不被虚刷）。
        旧快照无该字段 → 首次刷新视为已变并补写指纹（一次性）。

        last_checked_at 表示「最近一次网络检查成功时间」，与 captured_at
        （内容实际变化时间）分离。调用方显式传入时写入；未传入时保留
        已有快照的值（旧快照无该字段则回退其 captured_at），避免普通
        save 调用把检查时间一并虚刷。
        """
        if not isinstance(entry, dict):
            return False
        entry_id = entry.get("entry_id")
        authority = entry.get("_authority", "")
        if not entry_id or not authority:
            return False
        # payload 组装与 last_checked_at 解析已抽至
        # ott_sdk.snapshot_store.build_snapshot_payload（Phase 3b-part24）：
        # 旧快照只在显式与 entry 自带检查时间皆无时才读（原 save 的
        # 读盘分支口径），本方法只剩写盘。
        previous = None
        if last_checked_at is None and entry.get("last_checked_at") is None:
            previous = self.get(authority, str(entry_id))
        payload = build_snapshot_payload(
            entry,
            captured_at,
            policy.to_dict(),
            policy.next_refresh_at(captured_at),
            fingerprint=fingerprint,
            last_checked_at=last_checked_at,
            previous=previous,
        )
        path = self._path(authority, str(entry_id))
        try:
            path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            atomic_write_text(
                path, json.dumps(payload, ensure_ascii=False, indent=2), mode=0o600
            )
        except OSError:
            # ADR-685：写失败如实回 False——此前静默吞错，物化层
            # 照常报刷新成功、记源 ok，还 prune 掉旧快照，新条目
            # 却根本没落盘。条目内容可重新抓取，不暂存大 payload，
            # 失败真相交物化层（不 prune、记 failed、下轮重试）。
            return False
        # ADR-667：per-source 保留 N 条之外再加全库总量配额——
        # 源数无界时 N×源数同样无界；递归淘汰最旧快照并回收空目录。
        maybe_prune_cache(
            self._root,
            suffixes={".json"},
            max_bytes=SNAPSHOT_CACHE_MAX_BYTES,
            max_files=SNAPSHOT_CACHE_MAX_FILES,
            protect=path,
            recursive=True,
        )
        return True

    # ------------------------------------------------------------------
    # 读
    # ------------------------------------------------------------------

    def get(self, authority: str, entry_id: str) -> dict | None:
        try:
            path = self._path(authority, entry_id)
            if not path.exists():
                return None
            with open_regular_file(path, encoding="utf-8") as f:
                data = bounded_json_load(f)
        except (OSError, json.JSONDecodeError, ValueError, TypeError):
            return None
        # ADR-700：读出口统一清洗，毒化快照不再让文库列表崩
        clean = sanitize_snapshot_entry(data)
        if clean is None:
            return None
        clean.setdefault("_authority", authority)
        return clean

    def list(self, authority: str) -> list[dict]:
        directory = self._dir(authority)
        try:
            if not directory.exists():
                return []
            items = []
            for path in directory.iterdir():
                if not path.is_file() or not path.suffix == ".json":
                    continue
                data = self.get(authority, path.stem)
                if data is not None:
                    items.append(data)
        except OSError:
            return []
        # 薄壳：排序纯模型见 ott_sdk.snapshot.sort_snapshots。
        return sort_snapshots(items)

    def list_all(self) -> list[dict]:
        """遍历所有 authority 目录返回全部快照（按 captured_at 倒序）。

        供「进入开源文库先渲染已存快照」使用：零网络，纯磁盘读。
        """
        items: list[dict] = []
        try:
            if not self._root.exists():
                return []
            for authority_dir in self._root.iterdir():
                if not authority_dir.is_dir():
                    continue
                for path in authority_dir.glob("*.json"):
                    if not path.is_file():
                        continue
                    # authority 从快照内冗余字段反查（哈希目录不可逆推原值）
                    try:
                        with open_regular_file(path, encoding="utf-8") as f:
                            raw = bounded_json_load(f)
                    except (OSError, json.JSONDecodeError, ValueError, TypeError):
                        continue
                    if not isinstance(raw, dict):
                        continue
                    authority = str(raw.get("_authority", ""))
                    if not authority:
                        continue
                    data = self.get(authority, str(raw.get("entry_id", "")))
                    if data is not None:
                        items.append(data)
        except OSError:
            return []
        return sort_snapshots(items)

    # ------------------------------------------------------------------
    # prune / 调度
    # ------------------------------------------------------------------

    def prune(self, authority: str, max_per_source: int | None = None) -> None:
        # 保留条数钳制与删除集已抽至 ott_sdk.snapshot_store
        # （Phase 3b-part24）；本方法只剩磁盘删除。
        limit = normalize_prune_limit(max_per_source, self._max_per_source)
        for stale in select_prune_victims(self.list(authority), limit):
            try:
                self._path(authority, stale.get("entry_id", "")).unlink(missing_ok=True)
            except OSError:
                pass

    def prune_stale(
        self, authority: str, live_ids: set[str], max_per_source: int | None = None
    ) -> None:
        """只清理不再活跃的旧快照（保留最近 N 条；live_ids 中的条目永不删除）。"""
        limit = normalize_prune_limit(max_per_source, self._max_per_source)
        victims = select_stale_prune_victims(self.list(authority), live_ids, limit)
        for item in victims:
            try:
                self._path(authority, item.get("entry_id", "")).unlink(missing_ok=True)
            except OSError:
                pass

    def due_for_refresh(self, now: float) -> list[tuple[str, str]]:
        """返回 (authority, entry_id) 中 interval 模式已到期的快照（on_demand 不返回）。"""
        due: list[tuple[str, str]] = []
        try:
            if not self._root.exists():
                return []
            for authority_dir in self._root.iterdir():
                if not authority_dir.is_dir():
                    continue
                # authority 从哈希目录反查：快照内冗余 _authority 字段
                for path in authority_dir.glob("*.json"):
                    try:
                        with open_regular_file(path, encoding="utf-8") as f:
                            data = bounded_json_load(f)
                    except (OSError, json.JSONDecodeError, ValueError, TypeError):
                        continue
                    data = sanitize_snapshot_entry(data)
                    if data is None:
                        continue
                    # 单条到期判定已抽至 ott_sdk.snapshot_store.is_snapshot_due
                    # （Phase 3b-part24）：仅 interval 模式且到期时间数值 ≤ now；
                    # static / on_demand 永不返回，本循环只剩磁盘遍历。
                    if is_snapshot_due(
                        data.get("refresh_policy"),
                        data.get("next_refresh_at"),
                        now,
                    ):
                        due.append(
                            (
                                str(data.get("_authority", "")),
                                str(data.get("entry_id", "")),
                            )
                        )
        except OSError:
            return []
        return due

    def clear_cache(self) -> None:
        import shutil

        try:
            if self._root.exists():
                shutil.rmtree(self._root)
                self._root.mkdir(parents=True, exist_ok=True, mode=0o700)
        except OSError:
            pass

    def clear_authority(self, authority: str) -> None:
        """删除某 authority 的全部快照目录（删除订阅时清理残留）。"""
        import shutil

        try:
            directory = self._dir(authority)
            if directory.exists():
                shutil.rmtree(directory)
        except OSError:
            pass
