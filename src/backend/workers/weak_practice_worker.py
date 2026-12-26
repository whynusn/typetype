from ..application.usecases.generate_weak_practice_usecase import (
    GenerateWeakPracticeUseCase,
)
from ..utils.safe_numbers import clamp_integral
from .base_worker import BaseWorker
from .weak_chars_query_worker import clean_sort_mode, clean_weights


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
        # ADR-723：构造期清洗快照（界限与 usecase ADR-719 对齐），
        # bool 只认真 bool，weights 拷贝断开别名；毒化不原样派发。
        self._usecase = usecase
        self._n = clamp_integral(n, 0, 100_000, 10)
        self._sort_mode = clean_sort_mode(sort_mode)
        self._weights = clean_weights(weights)
        self._repetitions_per_char = clamp_integral(repetitions_per_char, 1, 1000, 5)
        self._line_length = clamp_integral(line_length, 1, 10_000, 20)
        clean_seed = None if seed is None else clamp_integral(seed, 0, 2**63 - 1, -1)
        self._seed = clean_seed if clean_seed is not None and clean_seed >= 0 else None
        self._weighted_repetitions = weighted_repetitions is True
        super().__init__(task=self._generate, error_prefix="生成薄弱字练习失败")

    def _generate(self) -> dict:
        result = self._usecase.generate(
            n=self._n,
            sort_mode=self._sort_mode,
            weights=self._weights,
            repetitions_per_char=self._repetitions_per_char,
            line_length=self._line_length,
            seed=self._seed,
            weighted_repetitions=self._weighted_repetitions,
        )
        # ADR-723：回包 to_dict 只认 dict——非 dict 不进 succeeded
        # 冒充材料（adapter 侧亦有同口径兜底）。
        to_dict = getattr(result, "to_dict", None)
        data = to_dict() if callable(to_dict) else None
        if not isinstance(data, dict):
            raise TypeError("weak practice result is not a dict")
        return data
