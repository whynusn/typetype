"""分片指标偏好存储端口（ADR-482，治 Bridge 直持 Integration 对象）。

Bridge 不再直接持有 SliceMetricsPrefsStore；偏好存取编排收敛到
application/usecases/slice_metrics_prefs_usecase.py，Bridge 只调 UseCase。
实现类：integration.slice_metrics_prefs_store.SliceMetricsPrefsStore
（与本协议同名、不同模块；结构化类型，不必继承本协议）。
"""

from __future__ import annotations

from typing import Any, Protocol


class SliceMetricsPrefsStore(Protocol):
    """分片指标偏好存储协议（JSON 文件实现见 integration 层）。"""

    def load(self) -> dict[str, Any]:
        """读出上次保存的指标偏好；文件不存在或解析失败时返回默认值。"""
        ...

    def save(self, prefs: dict[str, Any]) -> bool:
        """保存指标偏好；落盘失败返回 False 并暂存待重试（ADR-683）。"""
        ...

    def flush_pending(self) -> bool:
        """重试暂存的待落盘偏好（ADR-683）；无暂存返回 True。"""
        ...
