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
