"""分片进度存储端口（Phase 3a，治 Bridge 直持 Integration 对象）。

Bridge 不再直接持有 TextSliceProgressStore；存储编排收敛到
application/usecases/slice_progress_usecase.py，Bridge 只调 UseCase。
实现类：integration.text_slice_progress_store.TextSliceProgressStore。
"""

from __future__ import annotations

from typing import Any, Protocol


class SliceProgressStore(Protocol):
    """分片进度存储协议（JSON 文件实现见 integration 层）。"""

    def load(self) -> dict[str, Any]:
        """读出全部进度条目（key 为 SHA-256 hex）。"""
        ...

    def save_progress(self, text: str, title: str, progress: dict[str, Any]) -> bool:
        """按文本（实为进度 key）保存一条进度。

        落盘失败返回 False 并暂存待重试，不抛 OSError（ADR-683）。
        """
        ...

    def get_progress(self, text: str) -> dict[str, Any] | None:
        """按文本取一条进度（内部按文本 hash 查找）。"""
        ...

    def delete_by_hash_key(self, hash_key: str) -> bool:
        """直接按 JSON 中的 hash key 删除（不经二次 hash）。"""
        ...

    def flush_pending(self) -> bool:
        """重试暂存的待落盘进度（ADR-683）；无暂存返回 True。"""
        ...
