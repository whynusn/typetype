from ..application.usecases.generate_weak_practice_usecase import (
    GenerateWeakPracticeUseCase,
)
from .base_worker import BaseWorker


class WeakPracticeWorker(BaseWorker):
    """后台生成薄弱字练习材料，避免薄弱字查询阻塞 UI 线程。"""

    def __init__(
        self,
        usecase: GenerateWeakPracticeUseCase,
        n: int = 10,
        sort_mode: str = "error_rate",
        weights: dict | None = None,
        repetitions_per_char: int = 5,
        line_length: int = 20,
        seed: int | None = None,
        weighted_repetitions: bool = False,
    ):
        self._usecase = usecase
        self._n = n
        self._sort_mode = sort_mode
        self._weights = weights
        self._repetitions_per_char = repetitions_per_char
        self._line_length = line_length
        self._seed = seed
        self._weighted_repetitions = weighted_repetitions
        super().__init__(task=self._generate, error_prefix="生成薄弱字练习失败")

    def _generate(self) -> dict:
        return self._usecase.generate(
            n=self._n,
            sort_mode=self._sort_mode,
            weights=self._weights,
            repetitions_per_char=self._repetitions_per_char,
            line_length=self._line_length,
            seed=self._seed,
            weighted_repetitions=self._weighted_repetitions,
        ).to_dict()
