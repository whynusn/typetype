"""源健康状态存储端口（ADR-485，治 Application 直引 Integration 存储类）。

SnapshotCatalogService 不再直接持有 SourceStatusStore（integration），
per-authority 健康状态读写收敛到本端口，调用方只调协议方法。
实现类：integration.source_status_store.SourceStatusStore
（与本协议同名、不同模块；结构化类型，不必继承本协议）。
"""

from __future__ import annotations

from typing import Any, Protocol


class SourceStatusStore(Protocol):
    """源健康状态存储协议（JSON 文件实现见 integration 层）。"""

    def get(self, authority: str) -> dict[str, Any]:
        """读取状态；不存在或损坏 → 缺省状态。"""
        ...

    def list_all(self) -> dict[str, dict[str, Any]]:
        """返回全部 authority 状态映射（缺省状态不落盘，由 get 兜底）。"""
        ...

    def update(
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
        """按 authority 更新健康状态；落盘失败暂存待重试并回 False（ADR-685）。"""
        ...

    def remove(self, authority: str) -> None:
        """删除该源的状态记录（源随订阅删除 / 上游移除时清理）。"""
        ...

    def flush_pending(self) -> bool:
        """重试暂存的待落盘状态与待删除记录（ADR-685，退出前调用）。"""
        ...
