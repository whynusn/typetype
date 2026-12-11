"""分片指标偏好编排用例（ADR-482，方案 B）。

原先在 Bridge 的 9 参数 → dict 组装与存储透传收敛于此：
- load_prefs：读出上次保存的指标偏好（缺文件/解析失败时实现返回默认值）
- save_prefs：9 个 QML 入参组装为偏好 dict 后保存

Bridge 只负责转发 QML Slot 调用，QML Slot 签名保持不变。UseCase 为纯
Python，不依赖 Qt，可直接单测。
"""

from __future__ import annotations

from typing import Any

from ...ports.slice_metrics_prefs_store import SliceMetricsPrefsStore
from ...utils.logger import log_warning


class SliceMetricsPrefsUseCase:
    """分片指标偏好存储编排：9 参数组装 + 存取转发。"""

    def __init__(self, store: SliceMetricsPrefsStore):
        self._store = store

    def load_prefs(self) -> dict[str, Any]:
        """读出上次保存的指标偏好。"""
        return self._store.load()

    def save_prefs(
        self,
        *,
        key_stroke_min: float,
        speed_min: int,
        accuracy_min: int,
        pass_count_min: int,
        on_fail_action: str,
        auto_decrease_enabled: bool,
        key_stroke_decrease: float,
        speed_decrease: int,
        accuracy_decrease: int,
        condition_on: bool = False,
    ) -> bool:
        """把 9 个指标参数组装为偏好 dict 后保存。

        落盘失败返回 False 并暂存待重试（ADR-683），不抛穿槽函数。
        """
        result = self._store.save(
            {
                "key_stroke_min": key_stroke_min,
                "speed_min": speed_min,
                "accuracy_min": accuracy_min,
                "pass_count_min": pass_count_min,
                "on_fail_action": on_fail_action,
                "auto_decrease_enabled": auto_decrease_enabled,
                "key_stroke_decrease": key_stroke_decrease,
                "speed_decrease": speed_decrease,
                "accuracy_decrease": accuracy_decrease,
                # ADR-696：达标开关显式落盘，0 阈值不再靠反推
                "condition_on": condition_on,
            }
        )
        if result is False:
            log_warning("分片指标偏好暂未落盘，将在下次保存时重试")
            return False
        return True

    def flush_pending(self) -> bool:
        """重试暂存的待落盘偏好（ADR-683，退出前调用）。"""
        flush = getattr(self._store, "flush_pending", None)
        return True if flush is None else flush() is not False
