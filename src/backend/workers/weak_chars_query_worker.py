from typing import Any

from ..domain.services.char_stats_service import CharStatsService
from ..utils.safe_numbers import clamp_integral, is_finite_number
from .base_worker import BaseWorker

# ADR-723：界限与 char_stats adapter（ADR-717）/ service / usecase
# （ADR-719）对齐——构造期清洗快照，毒化参数不原样派发，weights
# 拷贝断开别名（构造后外部改写不影响已排队查询）。
SORT_MODES = frozenset({"error_rate", "error_count", "weighted"})


def clean_weights(weights: Any) -> dict[str, float] | None:
    """weights 清洗拷贝：键 ≤64 字 str、值有限非 bool 数值。"""
    if not isinstance(weights, dict) or len(weights) > 64:
        return None
    cleaned: dict[str, float] = {}
    for key, weight in weights.items():
        if not isinstance(key, str) or not key or len(key) > 64:
            continue
        if not is_finite_number(weight):
            continue
        cleaned[key] = float(weight)
    return cleaned or None


def clean_sort_mode(sort_mode: Any) -> str:
    return (
        sort_mode
        if isinstance(sort_mode, str) and sort_mode in SORT_MODES
        else "error_rate"
    )


class WeakCharsQueryWorker(BaseWorker):
    """后台从数据库查询薄弱字，避免阻塞 UI 线程。"""

    def __init__(
        self,
        char_stats_service: CharStatsService,
        n: int = 10,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
    ):
        self._char_stats_service = char_stats_service
        self._n = clamp_integral(n, 0, 100_000, 10)
        self._sort_mode = clean_sort_mode(sort_mode)
        self._weights = clean_weights(weights)
        super().__init__(task=self._query, error_prefix="加载薄弱字失败")

    def _query(self) -> list[dict]:
        stats = self._char_stats_service.get_weakest_chars(
            self._n, self._sort_mode, self._weights
        )
        # ADR-723：回包只认 list/tuple——dict/str 迭代不冒充行集；
        # 每行 to_dict 只认 dict 回包，非 dict 不进 succeeded。
        if not isinstance(stats, (list, tuple)):
            raise TypeError("weak chars result is not a list")
        rows: list[dict] = []
        for stat in stats[:100_000]:
            to_dict = getattr(stat, "to_dict", None)
            row = to_dict() if callable(to_dict) else None
            if not isinstance(row, dict):
                raise TypeError("weak chars row is not a dict")
            rows.append(row)
        return rows
