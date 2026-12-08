"""条目快照存储端口（ADR-485，治 Application 直引 Integration 存储类）。

SnapshotCatalogService 不再直接持有 EntrySnapshotStore（integration），
快照读写编排收敛到本端口，调用方只调协议方法。
实现类：integration.entry_snapshot_store.EntrySnapshotStore
（与本协议同名、不同模块；结构化类型，不必继承本协议）。
"""

from __future__ import annotations

from typing import Protocol

from ..ott_sdk.refresh_policy import RefreshPolicy


class EntrySnapshotStore(Protocol):
    """条目快照存储协议（JSON 文件实现见 integration 层）。"""

    def get(self, authority: str, entry_id: str) -> dict | None:
        """读单条快照；不存在返回 None。"""
        ...

    def list_all(self) -> list[dict]:
        """读全部 authority 的全部快照。"""
        ...

    def save(
        self,
        entry: dict,
        captured_at: float,
        policy: RefreshPolicy,
        fingerprint: str | None = None,
        last_checked_at: float | None = None,
    ) -> None:
        """写快照（原子写；fingerprint 为内容指纹，last_checked_at 为检查时间）。"""
        ...

    def prune_stale(
        self,
        authority: str,
        live_ids: set[str],
        max_per_source: int | None = None,
    ) -> None:
        """只清理不再活跃的旧快照（保留最近 N 条；live_ids 中的条目永不删除）。"""
        ...

    def due_for_refresh(self, now: float) -> list[tuple[str, str]]:
        """返回 (authority, entry_id)：interval 模式已到期的快照。"""
        ...

    def clear_authority(self, authority: str) -> None:
        """删除某 authority 的全部快照（删除订阅时清理残留）。"""
        ...
