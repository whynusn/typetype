from ...domain.services.char_stats_service import CharStatsService
from ...domain.services.weak_practice_service import (
    WeakPracticeMaterial,
    WeakPracticeOptions,
    WeakPracticeService,
)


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
        stats = self._char_stats_service.get_weakest_chars(n, sort_mode, weights)
        return self._practice_service.generate(
            stats,
            WeakPracticeOptions(
                repetitions_per_char=repetitions_per_char,
                line_length=line_length,
                seed=seed,
                weighted_repetitions=weighted_repetitions,
            ),
        )
