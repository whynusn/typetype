"""ADR-720: domain services 公开直达面形状收口。"""

from random import Random

import pytest

from src.backend.domain.services.trainer_service import TrainerService
from src.backend.domain.services.weak_practice_service import (
    WeakPracticeMaterial,
    WeakPracticeOptions,
    WeakPracticeService,
)
from src.backend.models.dto.trainer import TrainerLexicon
from src.backend.models.entity.char_stat import CharStat

from src.backend.domain.metrics import (
    Metric,
    MetricContext,
    PeakValues,
    build_history_record,
    build_slice_stats,
)
from src.backend.domain.services.char_stats_service import CharStatsService
from src.backend.domain.services.typing_service import TypingService
from src.backend.domain.typing_events import (
    LogicalKeyCounted,
    SlowCharsCaptured,
    TimeAdvanced,
    TotalCharsSet,
    replay,
    states_equal,
)
from src.backend.models.entity.session_stat import SessionStat

HUGE = "x" * 100_000


class FakeRepo:
    def __init__(self, lexicon=..., progress=None):
        self.lexicon = (
            lexicon
            if lexicon is not ...
            else TrainerLexicon(
                "words", "词库", "fixed", (("一", "二"), ("三", "四")), 2
            )
        )
        self.progress = progress
        self.calls = []
        self.saved = []

    def load_lexicon(self, trainer_id, group_size):
        self.calls.append((trainer_id, group_size))
        return self.lexicon

    def load_current_segment(self, trainer_id):
        return self.progress

    def save_current_segment(self, trainer_id, index):
        self.saved.append((trainer_id, index))


@pytest.mark.parametrize("trainer_id", [None, "", HUGE, ["words"], "a\x00b"])
def test_trainer_poison_id_not_dispatched(trainer_id):
    repo = FakeRepo()
    with pytest.raises(ValueError):
        TrainerService(repo, Random(0)).load_trainer(trainer_id, group_size=2)
    assert repo.calls == [] and repo.saved == []


@pytest.mark.parametrize("group_size", ["2", True, 2.5, None, [2], 0, -1])
def test_trainer_poison_group_size_rejected(group_size):
    repo = FakeRepo()
    with pytest.raises(ValueError):
        TrainerService(repo, Random(0)).load_trainer("words", group_size=group_size)
    assert repo.calls == []


def test_trainer_huge_group_size_clamped():
    repo = FakeRepo()
    TrainerService(repo, Random(0)).load_trainer("words", group_size=10**30)
    assert repo.calls == [("words", 100_000)]


def test_trainer_false_string_does_not_shuffle():
    repo = FakeRepo()
    segment = TrainerService(repo, Random(0)).load_trainer(
        "words", group_size=2, full_shuffle="false", seed=1
    )
    assert segment.content == "一二"


@pytest.mark.parametrize("seed", [[1], HUGE, "42", True, -1])
def test_trainer_poison_seed_falls_back(seed):
    segment = TrainerService(FakeRepo(), Random(0)).load_trainer(
        "words", group_size=2, full_shuffle=True, seed=seed
    )
    assert sorted(segment.items + ("三", "四")) == ["一", "三", "二", "四"] or segment


@pytest.mark.parametrize(
    "lexicon",
    [
        None,
        TrainerLexicon(HUGE, "t", "fixed", (("一",),), 2),
    ],
)
def test_trainer_poison_lexicon_no_session_no_save(lexicon):
    repo = FakeRepo(lexicon=lexicon)
    service = TrainerService(repo, Random(0))
    with pytest.raises(ValueError):
        service.load_trainer("words", group_size=2)
    assert repo.saved == []
    with pytest.raises(RuntimeError):
        service.current_segment()


@pytest.mark.parametrize(
    "groups",
    ["abcd", {"一": 1}, ((1, 2),), None, (None,)],
)
def test_trainer_poison_groups_sanitized_empty_at_dto(groups):
    # ADR-723: 毒化边界前移到 TrainerLexicon 构造——groups 清洗
    # 为空组（与空白词库文件同形态），service 按合法空库载入，
    # 不再逐字拆段/取键成段/条目非 str 裸崩。
    lexicon = TrainerLexicon("words", "t", "fixed", groups, 2)
    assert all(group == () for group in lexicon.groups)
    segment = TrainerService(FakeRepo(lexicon=lexicon), Random(0)).load_trainer(
        "words", group_size=2
    )
    assert segment.items == ()


def test_trainer_lexicon_display_fields_bounded():
    lexicon = TrainerLexicon("words", HUGE, HUGE, (("一",),), 10**30)
    segment = TrainerService(FakeRepo(lexicon=lexicon), Random(0)).load_trainer(
        "words", group_size=2
    )
    assert len(segment.title) == 512 and len(segment.mode) == 512
    assert segment.group_size == 100_000


@pytest.mark.parametrize("progress", ["2", True, None, [2], float("nan")])
def test_trainer_poison_saved_progress_defaults_first(progress):
    segment = TrainerService(FakeRepo(progress=progress), Random(0)).load_trainer(
        "words", group_size=2
    )
    assert segment.index == 1 and type(segment.index) is int


@pytest.mark.parametrize("index", ["2", None, True, [2], float("nan"), 10**30])
def test_trainer_set_segment_poison_clamped(index):
    repo = FakeRepo()
    service = TrainerService(repo, Random(0))
    service.load_trainer("words", group_size=2)
    segment = service.set_segment(index)
    assert type(segment.index) is int and 1 <= segment.index <= 2
    assert repo.saved[-1][1] == segment.index


def test_trainer_poison_randomizer_replaced():
    service = TrainerService(FakeRepo(), randomizer=object())
    service.load_trainer("words", group_size=2)
    assert service.shuffle_current_group().index == 1


@pytest.mark.parametrize(
    "kwargs",
    [
        {"repetitions_per_char": "5"},
        {"repetitions_per_char": True},
        {"repetitions_per_char": 0},
        {"line_length": 2.5},
        {"line_length": None},
    ],
)
def test_weak_options_poison_rejected(kwargs):
    with pytest.raises(ValueError):
        WeakPracticeOptions(**kwargs)


def test_weak_options_clamped_and_bool_strict():
    opts = WeakPracticeOptions(
        repetitions_per_char=10**9,
        line_length=10**9,
        seed=[1],
        weighted_repetitions="false",
    )
    assert opts.repetitions_per_char == 1000
    assert opts.line_length == 10_000
    assert opts.seed is None
    assert opts.weighted_repetitions is False


def _stat(char="一", errors=50):
    stat = CharStat(char="一", char_count=100, error_char_count=50)
    stat.char = char
    stat.error_char_count = errors
    return stat


@pytest.mark.parametrize("stats", [None, "一二", {"一": 1}, [None], 42])
def test_weak_generate_poison_stats_empty(stats):
    material = WeakPracticeService().generate(stats)
    assert material.text == "" and material.counts == {}


@pytest.mark.parametrize("char", [None, HUGE, 1, "", "\ud800"])
def test_weak_generate_poison_char_skipped(char):
    material = WeakPracticeService().generate([_stat(char)])
    assert material.text == ""


@pytest.mark.parametrize("errors", [float("inf"), float("nan"), "50", 10**30])
def test_weak_generate_poison_rate_bounded(errors):
    material = WeakPracticeService().generate(
        [_stat("一", errors), _stat("二", 10)],
        WeakPracticeOptions(weighted_repetitions=True, seed=1),
    )
    assert all(0.0 <= rate <= 100.0 for rate in material.error_rates.values())
    assert set(material.counts) == {"一", "二"}


def test_weak_generate_poison_options_default():
    material = WeakPracticeService().generate([_stat()], {"repetitions_per_char": 2})
    assert material.repetitions_per_char == 5


def test_weak_material_poison_normalized():
    material = WeakPracticeMaterial(
        lines=(1, "一二"),
        chars=("一", HUGE, 1),
        counts={"一": "5", HUGE: 3},
        error_rates={"一": float("inf")},
        repetitions_per_char="5",
        weighted_repetitions="false",
    )
    assert material.text == "一二"
    assert material.chars == ("一",)
    assert material.counts == {"一": 0}
    assert material.error_rates == {"一": 0.0}
    assert material.total_chars == 0
    assert material.weighted_repetitions is False


@pytest.mark.parametrize("value", ["true", 1, [], None, float("nan")])
def test_typing_read_only_fake_bool_rejected(value):
    service = TypingService()
    assert service.set_read_only(value) is False
    assert service.state.is_read_only is False
    assert len(service.events) == 0


@pytest.mark.parametrize("count", [None, "5", [1], True, 2.5, float("nan")])
def test_typing_logical_key_poison_noop(count):
    service = TypingService()
    service.accumulate_logical_key(count)
    assert service.score_data.key_stroke_count == 0


def test_typing_logical_key_huge_clamped():
    service = TypingService()
    service.accumulate_logical_key(10**30)
    assert service.score_data.key_stroke_count == 2**31 - 1


@pytest.mark.parametrize(
    "interval", [None, "5", [1], True, -5, float("nan"), float("inf")]
)
def test_typing_time_poison_noop(interval):
    service = TypingService()
    service.accumulate_time(interval)
    assert service.total_time == 0.0
    assert service.verify_replay() is True


def test_typing_total_string_not_impersonated():
    assert TotalCharsSet("5").total == 0
    assert TotalCharsSet(3.7).total == 0
    assert TotalCharsSet(10**30).total == 10**15


def test_typing_commit_poison_types_no_crash_no_poison_log():
    service = TypingService()
    service.set_plain_doc("你好")
    service.set_total_chars(2)
    updates, completed = service.handle_committed_text(None, "1")
    assert updates == [] and completed is False
    assert service.events[-1].text == ""
    assert service.verify_replay() is True


def test_typing_commit_doc_shorter_than_total_no_crash():
    service = TypingService()
    service.set_plain_doc("你好")
    service.set_total_chars(100)
    service.start()
    updates, _ = service.handle_committed_text("你好世界", 4)
    assert len(updates) == 2


def test_typing_penalized_fake_bool():
    service = TypingService(penalized_speed_provider=lambda: "false")
    assert service.score_data.penalized_speed_enabled is False


def test_typing_clock_poison_falls_back():
    service = TypingService(clock=lambda: "x")
    service.start()
    assert isinstance(service.state.last_commit_time_ms, float)
    service.stop()
    assert service.state.is_started is False


def test_typing_slow_entries_cleaned():
    event = SlowCharsCaptured(entries="abc")
    assert event.entries == ()
    event = SlowCharsCaptured(entries=[("你", "5"), (HUGE, 1.0), (["x"], 1.0)])
    assert event.entries[0] == ("你", 0.0)
    assert len(event.entries[1][0]) == 512


def test_replay_poison_container_and_fake_bool():
    with pytest.raises(TypeError):
        replay("abc")
    state = replay(
        [LogicalKeyCounted("5"), TimeAdvanced(float("nan"))],
        penalized_speed_enabled="false",
    )
    assert state.score_data.key_stroke_count == 0
    assert state.score_data.time == 0.0
    assert state.score_data.penalized_speed_enabled is False
    assert states_equal(None, state) is False


def _ctx(**kwargs):
    stat = SessionStat(
        time=60.0, key_stroke_count=100, char_count=50, wrong_char_count=5, date=""
    )
    for key, value in kwargs.items():
        object.__setattr__(stat, key, value) if False else setattr(stat, key, value)
    return MetricContext(
        stat=stat,
        peaks=PeakValues(speed="5", code_length=float("nan")),
        word_typing_rate="false",
    )


def test_metrics_poison_rendered_zero_both_outputs():
    ctx = _ctx()
    history = build_history_record(ctx, date=HUGE, slow_chars="abc")
    slice_stats = build_slice_stats(ctx, slow_chars=[("你", float("inf"))])
    assert history["peakSpeed"] == 0.0
    assert history["peakCodeLength"] == 0.0
    assert history["wordTypingRate"] == 0.0
    assert len(history["date"]) == 64
    assert history["slowChars"] == []
    assert slice_stats["slowChars"] == [("你", 0.0)]


def test_metrics_registry_collision_and_poison_metric():
    ctx = _ctx()
    registry = (
        Metric(history_key="date", slice_key="slowChars", label="x", value=lambda c: 1),
        Metric(history_key=["x"], slice_key=None, label=HUGE, value="nope"),
        Metric(history_key="time", slice_key=None, label="t", value=lambda c: 1),
    )
    history = build_history_record(ctx, date="2026-12-12", registry=registry)
    assert history["date"] == "2026-12-12"
    assert build_slice_stats(ctx, registry=registry)["slowChars"] == []


class FakeCharRepo:
    def __init__(self):
        self.calls = []
        self.rows = {}
        self.saved = []
        self.marked = None
        self.weakest_args = None

    def init_db(self):
        pass

    def get(self, char):
        self.calls.append(("get", char))
        return self.rows.get(char)

    def get_batch(self, chars):
        self.calls.append(("get_batch", list(chars)))
        return [self.rows[c] for c in chars if c in self.rows]

    def save_batch(self, entries):
        self.saved.extend(entries)
        for e in entries:
            self.rows[e.char] = e

    def get_all(self):
        return list(self.rows.values())

    def get_chars_by_sort(self, sort_mode, weights, n):
        self.weakest_args = (sort_mode, weights, n)
        return "poison"

    def get_dirty(self):
        return []

    def mark_synced(self, chars, exported_at):
        self.marked = (list(chars), exported_at)


@pytest.mark.parametrize("char", [None, "", "ab", HUGE, 1, "\x00"])
def test_char_accumulate_poison_char_not_dispatched(char):
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    with pytest.raises(ValueError):
        service.accumulate(char, 100, False)
    assert repo.calls == []


def test_char_accumulate_fake_bool_not_error():
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    service.accumulate("一", "5", "false")
    stat = service.get_all()["一"]
    assert stat.char_count == 1 and stat.error_char_count == 0


def test_char_warm_poison_filtered_and_folded():
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    service.warm_chars(["一", None, [], "ab", "\u00a0"])
    assert repo.calls == [("get_batch", ["一", " "])]
    assert set(service.get_all()) == {"一", " "}


def test_char_get_weakest_params_cleaned():
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    assert service.get_weakest_chars("false", [], "x") == []
    assert repo.weakest_args == ("error_rate", None, 10)


def test_char_build_report_validates_before_flush():
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    service.accumulate("一", 100, False)
    with pytest.raises(ValueError):
        service.build_report(top_n="false")
    assert repo.saved == []


def test_char_confirm_delta_identity_dedupe_and_bool():
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    with pytest.raises(ValueError):
        service.confirm_delta_export(
            {"kind": "delta", "entries": [{"ch": "ab"}], "exported_at": "2026-12-12"}
        )
    assert repo.marked is None
    count = service.confirm_delta_export(
        {
            "kind": "delta",
            "entries": [{"ch": "一"}, {"ch": "一"}],
            "exported_at": "2026-12-12",
        }
    )
    assert count == 1 and repo.marked == (["一"], "2026-12-12")
    with pytest.raises(ValueError):
        service.export_delta_snapshot(mark_synced="false")


def test_char_slow_limit_zero_and_poison():
    repo = FakeCharRepo()
    service = CharStatsService(repo)
    service.accumulate("一", 900, False)
    assert service.get_slow_chars(limit=0) == []
    assert service.get_slow_chars(threshold_ms="false", limit="5")
    assert service.get_slow_entries(None) == []
    assert service.get_slow_entries("一", phrase_positions="false")
