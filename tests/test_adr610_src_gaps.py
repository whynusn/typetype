"""ADR-610: char_stat.py 与 char_daily_stat.py 剩余单点盲区目标测试收口。

缺口来源：ADR-609 轮全量覆盖报告（coverage --branch --source=src）：
src/backend/models/entity/char_stat.py 82%（55 句 / 7 缺失 / 7 未走完弧）：
  24 空 char 校验；26 多字 char 校验；28 char_count 负值钳制；
  30 error_char_count 负值钳制；32 total_ms 负值钳制；
  65 error_rate 零计数；74 merge 异字校验。
src/backend/models/entity/char_daily_stat.py 82%（54 句 / 7 缺失 / 7 未走完弧）：
  31 空 char 校验；33 多字 char 校验；35 char_count 负值钳制；
  37 error_char_count 负值钳制；39 total_ms 负值钳制；
  62 avg_ms 零计数；68 error_rate 零计数。
分类结论：全部可测，无平台/网络残留——两实体均为纯 dataclass，
无 I/O、无平台分支、无时间/随机依赖（last_seen 只断言格式）。
生产代码零改动；QML 一字未动。
"""

from datetime import datetime

import pytest

from src.backend.models.entity.char_daily_stat import DailyCharStat
from src.backend.models.entity.char_stat import CharStat


def _accumulated(*steps: tuple[float, bool]) -> CharStat:
    stat = CharStat(char="a")
    for ms, is_error in steps:
        stat.accumulate(ms, is_error)
    return stat


def _daily_accumulated(*steps: tuple[float, bool]) -> DailyCharStat:
    stat = DailyCharStat(day="2026-12-07", char="a")
    for ms, is_error in steps:
        stat.accumulate(ms, is_error)
    return stat


# ---------------------------------------------------------------- A: CharStat 缺口直锁
def test_a1_empty_char_raises() -> None:
    with pytest.raises(ValueError, match="char cannot be empty"):
        CharStat(char="")


def test_a2_multi_char_raises() -> None:
    with pytest.raises(ValueError, match="char must be exactly one character"):
        CharStat(char="ab")


def test_a3_negative_char_count_clamped_to_zero() -> None:
    assert CharStat(char="a", char_count=-5).char_count == 0


def test_a4_negative_error_char_count_clamped_to_zero() -> None:
    assert CharStat(char="a", error_char_count=-2).error_char_count == 0


def test_a5_negative_total_ms_clamped_to_zero() -> None:
    assert CharStat(char="a", total_ms=-3.5).total_ms == 0.0


def test_a6_error_rate_zero_count_returns_zero() -> None:
    assert CharStat(char="a").error_rate == 0.0


def test_a7_merge_different_chars_raises() -> None:
    with pytest.raises(ValueError, match="Cannot merge different chars"):
        CharStat(char="a").merge(CharStat(char="b"))


# ---------------------------------------------------------------- B: DailyCharStat 缺口直锁
def test_b1_empty_char_raises() -> None:
    with pytest.raises(ValueError, match="char cannot be empty"):
        DailyCharStat(day="2026-12-07", char="")


def test_b2_multi_char_raises() -> None:
    with pytest.raises(ValueError, match="char must be exactly one character"):
        DailyCharStat(day="2026-12-07", char="ab")


def test_b3_negative_char_count_clamped_to_zero() -> None:
    assert DailyCharStat(day="2026-12-07", char="a", char_count=-5).char_count == 0


def test_b4_negative_error_char_count_clamped_to_zero() -> None:
    assert (
        DailyCharStat(day="2026-12-07", char="a", error_char_count=-2).error_char_count
        == 0
    )


def test_b5_negative_total_ms_clamped_to_zero() -> None:
    assert DailyCharStat(day="2026-12-07", char="a", total_ms=-3.5).total_ms == 0.0


def test_b6_avg_ms_zero_count_returns_zero() -> None:
    assert DailyCharStat(day="2026-12-07", char="a").avg_ms == 0.0


def test_b7_error_rate_zero_count_returns_zero() -> None:
    assert DailyCharStat(day="2026-12-07", char="a").error_rate == 0.0


# ---------------------------------------------------------------- C: CharStat 其余表面直锁
def test_c1_accumulate_correct_first_keystroke() -> None:
    stat = _accumulated((100.0, False))
    assert stat.char_count == 1
    assert stat.total_ms == 100.0
    assert stat.min_ms == 100.0
    assert stat.max_ms == 100.0
    assert stat.error_char_count == 0
    datetime.strptime(stat.last_seen, "%Y-%m-%d %H:%M:%S")


def test_c2_accumulate_correct_smaller_updates_min() -> None:
    stat = _accumulated((100.0, False), (80.0, False))
    assert stat.char_count == 2
    assert stat.total_ms == 180.0
    assert stat.min_ms == 80.0
    assert stat.max_ms == 100.0


def test_c3_accumulate_correct_larger_updates_max_not_min() -> None:
    stat = _accumulated((100.0, False), (120.0, False))
    assert stat.min_ms == 100.0
    assert stat.max_ms == 120.0
    assert stat.total_ms == 220.0


def test_c4_accumulate_error_adds_penalty_and_skips_min() -> None:
    stat = _accumulated((100.0, False), (50.0, True))
    assert stat.char_count == 2
    assert stat.error_char_count == 1
    assert stat.total_ms == 650.0  # 100 + 50 + 500 罚时
    assert stat.min_ms == 100.0  # 错误击键不更新 min
    assert stat.max_ms == 100.0


def test_c5_accumulate_error_big_keystroke_updates_max() -> None:
    stat = _accumulated((100.0, False), (500.0, True))
    assert stat.total_ms == 1100.0  # 100 + 500 + 500 罚时
    assert stat.max_ms == 500.0
    assert stat.min_ms == 100.0


def test_c6_avg_ms_zero_count_returns_zero() -> None:
    assert CharStat(char="a").avg_ms == 0.0


def test_c7_avg_ms_nonzero() -> None:
    assert CharStat(char="a", char_count=4, total_ms=850.0).avg_ms == 212.5


def test_c8_error_rate_nonzero() -> None:
    assert CharStat(char="a", char_count=4, error_char_count=1).error_rate == 25.0


def test_c9_merge_takes_max_counts_total_and_max() -> None:
    stat = CharStat(
        char="a",
        char_count=10,
        error_char_count=2,
        total_ms=1000.0,
        min_ms=50.0,
        max_ms=200.0,
    )
    stat.merge(
        CharStat(
            char="a",
            char_count=8,
            error_char_count=5,
            total_ms=800.0,
            min_ms=50.0,
            max_ms=150.0,
        )
    )
    assert stat.char_count == 10
    assert stat.error_char_count == 5
    assert stat.total_ms == 1000.0
    assert stat.min_ms == 50.0
    assert stat.max_ms == 200.0


@pytest.mark.parametrize(
    "self_min, other_min, expected",
    [
        (0.0, 120.0, 120.0),
        (100.0, 0.0, 100.0),
        (100.0, 80.0, 80.0),
        (100.0, 150.0, 100.0),
    ],
)
def test_c10_merge_min_ignores_zero_and_takes_smaller(
    self_min: float, other_min: float, expected: float
) -> None:
    stat = CharStat(char="a", min_ms=self_min)
    stat.merge(CharStat(char="a", min_ms=other_min))
    assert stat.min_ms == expected


def test_c11_merge_last_seen_takes_latest() -> None:
    stat = CharStat(char="a", last_seen="2026-01-01 00:00:00")
    stat.merge(CharStat(char="a", last_seen="2026-01-02 00:00:00"))
    assert stat.last_seen == "2026-01-02 00:00:00"
    stat.merge(CharStat(char="a", last_seen="2026-01-01 00:00:00"))
    assert stat.last_seen == "2026-01-02 00:00:00"


def test_c12_to_dict_rounds_to_one_decimal() -> None:
    stat = CharStat(
        char="a",
        char_count=3,
        error_char_count=1,
        total_ms=100.0,
        min_ms=12.34,
        max_ms=56.78,
        last_seen="2026-12-07 10:00:00",
    )
    assert stat.to_dict() == {
        "ch": "a",
        "charCount": 3,
        "errorCharCount": 1,
        "errorRate": 33.3,
        "avgMs": 33.3,
        "totalMs": 100.0,
        "minMs": 12.3,
        "maxMs": 56.8,
        "lastSeen": "2026-12-07 10:00:00",
    }


# ---------------------------------------------------------------- D: DailyCharStat 其余表面直锁
def test_d1_accumulate_correct_first_keystroke() -> None:
    stat = _daily_accumulated((100.0, False))
    assert stat.char_count == 1
    assert stat.total_ms == 100.0
    assert stat.min_ms == 100.0
    assert stat.max_ms == 100.0
    assert stat.error_char_count == 0


def test_d2_accumulate_correct_smaller_updates_min() -> None:
    stat = _daily_accumulated((100.0, False), (80.0, False))
    assert stat.char_count == 2
    assert stat.total_ms == 180.0
    assert stat.min_ms == 80.0
    assert stat.max_ms == 100.0


def test_d3_accumulate_correct_larger_updates_max_not_min() -> None:
    stat = _daily_accumulated((100.0, False), (120.0, False))
    assert stat.min_ms == 100.0
    assert stat.max_ms == 120.0
    assert stat.total_ms == 220.0


def test_d4_accumulate_error_adds_penalty_and_skips_min() -> None:
    stat = _daily_accumulated((100.0, False), (50.0, True))
    assert stat.char_count == 2
    assert stat.error_char_count == 1
    assert stat.total_ms == 650.0  # 100 + 50 + 500 罚时
    assert stat.min_ms == 100.0  # 错误击键不更新 min
    assert stat.max_ms == 100.0


def test_d5_accumulate_error_big_keystroke_updates_max() -> None:
    stat = _daily_accumulated((100.0, False), (500.0, True))
    assert stat.total_ms == 1100.0  # 100 + 500 + 500 罚时
    assert stat.max_ms == 500.0
    assert stat.min_ms == 100.0


def test_d6_avg_ms_nonzero() -> None:
    assert (
        DailyCharStat(day="2026-12-07", char="a", char_count=4, total_ms=850.0).avg_ms
        == 212.5
    )


def test_d7_error_rate_nonzero() -> None:
    assert (
        DailyCharStat(
            day="2026-12-07", char="a", char_count=4, error_char_count=1
        ).error_rate
        == 25.0
    )


def test_d8_add_sums_counts_and_total() -> None:
    stat = DailyCharStat(
        day="2026-12-07",
        char="a",
        char_count=3,
        error_char_count=1,
        total_ms=300.0,
        min_ms=100.0,
        max_ms=200.0,
    )
    stat.add(
        DailyCharStat(
            day="2026-12-07",
            char="a",
            char_count=2,
            error_char_count=2,
            total_ms=150.0,
            min_ms=80.0,
            max_ms=250.0,
        )
    )
    assert stat.char_count == 5
    assert stat.error_char_count == 3
    assert stat.total_ms == 450.0
    assert stat.min_ms == 80.0
    assert stat.max_ms == 250.0


@pytest.mark.parametrize(
    "self_min, other_min, expected",
    [
        (0.0, 120.0, 120.0),
        (100.0, 0.0, 100.0),
        (100.0, 80.0, 80.0),
        (100.0, 150.0, 100.0),
    ],
)
def test_d9_add_min_ignores_zero_and_takes_smaller(
    self_min: float, other_min: float, expected: float
) -> None:
    stat = DailyCharStat(day="2026-12-07", char="a", min_ms=self_min)
    stat.add(DailyCharStat(day="2026-12-07", char="a", min_ms=other_min))
    assert stat.min_ms == expected


def test_d10_add_different_day_raises() -> None:
    with pytest.raises(ValueError, match="Cannot add different daily rows"):
        DailyCharStat(day="2026-12-07", char="a").add(
            DailyCharStat(day="2026-12-08", char="a")
        )


def test_d11_add_different_char_raises() -> None:
    with pytest.raises(ValueError, match="Cannot add different daily rows"):
        DailyCharStat(day="2026-12-07", char="a").add(
            DailyCharStat(day="2026-12-07", char="b")
        )


@pytest.mark.parametrize(
    "bad_day",
    [
        "",
        "2026-12-0",  # 只触犯长度校验（[4]/[7] 位合法）
        "2026-12-07x",  # 只触犯长度校验（[4]/[7] 位合法）
        "2026/12-07",  # 只触犯 day[4] 校验
        "2026-12/07",  # 只触犯 day[7] 校验
        "20261207",  # 长度 + [4] 位同犯
    ],
)
def test_d12_day_validation_rejects_bad_formats(bad_day: str) -> None:
    with pytest.raises(ValueError, match="day must be YYYY-MM-DD"):
        DailyCharStat(day=bad_day, char="a")


def test_d13_day_validation_accepts_valid() -> None:
    stat = DailyCharStat(day="2026-12-07", char="a")
    assert stat.day == "2026-12-07"


def test_d14_to_dict_rounds_to_one_decimal() -> None:
    stat = DailyCharStat(
        day="2026-12-07",
        char="a",
        char_count=3,
        error_char_count=1,
        total_ms=123.46,
        min_ms=12.34,
        max_ms=56.78,
    )
    assert stat.to_dict() == {
        "day": "2026-12-07",
        "ch": "a",
        "charCount": 3,
        "errorCharCount": 1,
        "errorRate": 33.3,
        "avgMs": 41.2,
        "totalMs": 123.5,
        "minMs": 12.3,
        "maxMs": 56.8,
    }
