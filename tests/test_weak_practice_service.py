import pytest

from src.backend.domain.services.weak_practice_service import (
    WeakPracticeMaterial,
    WeakPracticeOptions,
    WeakPracticeService,
)
from src.backend.models.entity.char_stat import CharStat


def _stat(char: str) -> CharStat:
    return CharStat(char=char, char_count=10, error_char_count=5)


@pytest.fixture
def service() -> WeakPracticeService:
    return WeakPracticeService()


class TestCoverage:
    def test_each_char_appears_exactly_repetitions_times(self, service):
        stats = [_stat(c) for c in "打字练习"]
        material = service.generate(
            stats, WeakPracticeOptions(repetitions_per_char=3, line_length=7, seed=42)
        )
        assert material.counts == {c: 3 for c in "打字练习"}
        assert material.total_chars == 12
        assert "".join(material.lines) == material.text.replace("\n", "")
        assert all(len(line) <= 7 for line in material.lines)
        assert material.lines[-1] != "" and len(material.lines) == 2

    def test_empty_input_yields_empty_material(self, service):
        material = service.generate([])
        assert material == WeakPracticeMaterial(repetitions_per_char=5, line_length=20)
        assert material.text == "" and material.total_chars == 0

    def test_single_char_material_is_all_that_char(self, service):
        material = service.generate(
            [_stat("的")],
            WeakPracticeOptions(repetitions_per_char=4, line_length=3, seed=1),
        )
        assert material.lines == ("的的的", "的")
        assert material.counts == {"的": 4}


class TestDeterminism:
    def test_same_seed_same_material_regardless_of_input_order(self, service):
        opts = WeakPracticeOptions(repetitions_per_char=5, line_length=20, seed=7)
        forward = service.generate([_stat(c) for c in "薄弱字跟打"], opts)
        reversed_stats = service.generate([_stat(c) for c in "打跟字弱薄"], opts)
        assert forward == reversed_stats

    def test_different_seed_changes_order(self, service):
        stats = [_stat(c) for c in "薄弱字跟打练习材料生成"]
        a = service.generate(stats, WeakPracticeOptions(seed=1))
        b = service.generate(stats, WeakPracticeOptions(seed=2))
        assert a.text != b.text
        assert a.counts == b.counts

    def test_no_adjacent_repeats_for_multi_char_sets(self, service):
        stats = [_stat(c) for c in "薄弱字跟打"]
        for seed in range(20):
            material = service.generate(
                stats, WeakPracticeOptions(repetitions_per_char=4, seed=seed)
            )
            text = "".join(material.lines)
            assert all(a != b for a, b in zip(text, text[1:]))


class TestOptions:
    def test_invalid_options_raise(self):
        with pytest.raises(ValueError):
            WeakPracticeOptions(repetitions_per_char=0)
        with pytest.raises(ValueError):
            WeakPracticeOptions(line_length=0)

    def test_to_dict_shape(self, service):
        material = service.generate(
            [_stat("错"), _stat("字")],
            WeakPracticeOptions(repetitions_per_char=2, line_length=10, seed=3),
        )
        data = material.to_dict()
        assert data["lines"] == list(material.lines)
        assert data["chars"] == sorted("错字")
        assert data["counts"] == {"错": 2, "字": 2}
        assert data["totalChars"] == 4
        assert data["repetitionsPerChar"] == 2
        assert data["lineLength"] == 10


class TestWeightedRepetitions:
    def _rated_stat(self, char: str, errors: int) -> CharStat:
        return CharStat(char=char, char_count=10, error_char_count=errors)

    def test_weighted_scales_by_error_rate(self, service):
        # 基准 4 遍：错误率 100% → 4 遍，50% → 3 遍，0% → 2 遍。
        stats = [
            self._rated_stat("错", 10),
            self._rated_stat("字", 5),
            self._rated_stat("的", 0),
        ]
        material = service.generate(
            stats,
            WeakPracticeOptions(
                repetitions_per_char=4,
                line_length=20,
                seed=7,
                weighted_repetitions=True,
            ),
        )
        assert material.counts == {"错": 4, "字": 3, "的": 2}
        assert material.total_chars == 9
        assert material.weighted_repetitions is True
        assert material.to_dict()["weightedRepetitions"] is True
        assert material.to_dict()["repetitionsPerChar"] == 4

    def test_weighted_equal_rates_degenerate_to_equal(self, service):
        stats = [self._rated_stat(c, 5) for c in "打字练习"]
        material = service.generate(
            stats,
            WeakPracticeOptions(
                repetitions_per_char=3, seed=7, weighted_repetitions=True
            ),
        )
        assert material.counts == {c: 3 for c in "打字练习"}

    def test_weighted_zero_rates_degenerate_to_equal(self, service):
        stats = [self._rated_stat(c, 0) for c in "打字练习"]
        material = service.generate(
            stats,
            WeakPracticeOptions(
                repetitions_per_char=3, seed=7, weighted_repetitions=True
            ),
        )
        assert material.counts == {c: 3 for c in "打字练习"}

    def test_unweighted_ignores_error_rates(self, service):
        stats = [
            self._rated_stat("错", 10),
            self._rated_stat("字", 0),
        ]
        material = service.generate(
            stats,
            WeakPracticeOptions(repetitions_per_char=3, seed=7),
        )
        assert material.counts == {"错": 3, "字": 3}
        assert material.weighted_repetitions is False
        assert material.to_dict()["weightedRepetitions"] is False

    def test_weighted_is_deterministic_for_same_seed(self, service):
        stats = [
            self._rated_stat("错", 10),
            self._rated_stat("字", 5),
            self._rated_stat("的", 0),
        ]
        opts = WeakPracticeOptions(
            repetitions_per_char=4, seed=11, weighted_repetitions=True
        )
        assert service.generate(stats, opts) == service.generate(
            list(reversed(stats)), opts
        )

    def test_weighted_never_drops_a_char(self, service):
        # 基准 1 遍时加权下限 1 遍兜底：错误率为零的字仍出现。
        stats = [self._rated_stat("错", 10), self._rated_stat("字", 0)]
        material = service.generate(
            stats,
            WeakPracticeOptions(
                repetitions_per_char=1, seed=3, weighted_repetitions=True
            ),
        )
        assert material.counts == {"错": 1, "字": 1}


class TestErrorRates:
    def _rated_stat(self, char: str, errors: int) -> CharStat:
        return CharStat(char=char, char_count=10, error_char_count=errors)

    def test_error_rates_capture_max_per_char(self, service):
        # 同一字出现多次取最高错误率（百分比单位，与 CharStat 一致）。
        stats = [
            self._rated_stat("错", 4),
            self._rated_stat("错", 10),
            self._rated_stat("字", 5),
        ]
        material = service.generate(stats, WeakPracticeOptions(seed=3))
        assert material.error_rates == {"错": 100.0, "字": 50.0}
        assert material.to_dict()["errorRates"] == {"错": 100.0, "字": 50.0}

    def test_error_rates_present_without_weighting(self, service):
        # 明细不依赖加权开关：等遍数下仍可展示各字错误率。
        material = service.generate(
            [self._rated_stat("错", 10), self._rated_stat("字", 0)],
            WeakPracticeOptions(repetitions_per_char=3, seed=3),
        )
        assert material.error_rates == {"错": 100.0, "字": 0.0}
        assert material.counts == {"错": 3, "字": 3}

    def test_empty_material_has_empty_error_rates(self, service):
        material = service.generate([])
        assert material.error_rates == {}
        assert material.to_dict()["errorRates"] == {}

    def test_error_rates_match_weighted_counts(self, service):
        # 加权材料：错误率与缩放后遍数成对出现，明细可据此核对加权。
        material = service.generate(
            [
                self._rated_stat("错", 10),
                self._rated_stat("字", 5),
                self._rated_stat("的", 0),
            ],
            WeakPracticeOptions(
                repetitions_per_char=4, seed=7, weighted_repetitions=True
            ),
        )
        assert material.error_rates == {"错": 100.0, "字": 50.0, "的": 0.0}
        assert material.counts == {"错": 4, "字": 3, "的": 2}
