from ...domain.services.char_stats_service import CharStatsService
from ...domain.services.weak_practice_service import (
    WeakPracticeMaterial,
    WeakPracticeOptions,
    WeakPracticeService,
)
from ...utils.safe_numbers import clamp_integral, is_finite_number

# ADR-719：界限与 char_stats adapter（ADR-717）对齐——毒化参数
# 清洗后才派发取字/生成，bool 只认真 bool，weights 非 dict 不
# 直达仓储排序（sorted(keys) 裸崩/十万字值）。
_SORT_MODES = frozenset({"error_rate", "error_count", "weighted"})


def _clean_weights(weights: dict | None) -> dict | None:
    if weights is None or not isinstance(weights, dict) or len(weights) > 64:
        return None
    cleaned: dict[str, float] = {}
    for key, weight in weights.items():
        if not isinstance(key, str) or not key or len(key) > 64:
            continue
        if isinstance(weight, bool) or not is_finite_number(weight):
            continue
        cleaned[key] = float(weight)
    return cleaned or None


class GenerateWeakPracticeUseCase:
    """薄弱字练习材料生成用例——取字与生成的编排入口。

    职责：按排序取前 N 个薄弱字，再交纯领域服务生成练习材料。
    不负责：Qt 信号、Worker 调度、数据库实现（均由调用方/服务层承担）。
    """

    def __init__(
        self,
        char_stats_service: CharStatsService,
        practice_service: WeakPracticeService | None = None,
    ) -> None:
        self._char_stats_service = char_stats_service
        self._practice_service = practice_service or WeakPracticeService()

    def generate(
        self,
        n: int = 10,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        repetitions_per_char: int = 5,
        line_length: int = 20,
        seed: int | None = None,
        weighted_repetitions: bool = False,
    ) -> WeakPracticeMaterial:
        clean_seed = None if seed is None else clamp_integral(seed, 0, 2**63 - 1, -1)
        stats = self._char_stats_service.get_weakest_chars(
            clamp_integral(n, 0, 100_000, 10),
            sort_mode
            if isinstance(sort_mode, str) and sort_mode in _SORT_MODES
            else "error_rate",
            _clean_weights(weights),
        )
        return self._practice_service.generate(
            stats if isinstance(stats, list) else [],
            WeakPracticeOptions(
                repetitions_per_char=clamp_integral(repetitions_per_char, 1, 1000, 5),
                line_length=clamp_integral(line_length, 1, 10_000, 20),
                seed=clean_seed if clean_seed is not None and clean_seed >= 0 else None,
                weighted_repetitions=weighted_repetitions is True,
            ),
        )
