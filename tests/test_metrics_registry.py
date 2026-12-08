"""指标注册表测试：注册表生成的两份输出必须与旧手工 dict 逐项一致，
且新增指标只需注册一处即可同时进入两份输出（治分析 E2）。"""

from src.backend.domain.metrics import (
    METRICS,
    Metric,
    MetricContext,
    PeakValues,
    build_history_record,
    build_slice_stats,
)
from src.backend.models.entity.session_stat import SessionStat


def _ctx() -> MetricContext:
    stat = SessionStat(
        time=60.0,
        key_stroke_count=300,
        char_count=100,
        wrong_char_count=5,
        backspace_count=10,
        correction_count=2,
        biao_ding_count=3,
        slow_chars=[("测", 1.5)],
    )
    return MetricContext(
        stat=stat,
        peaks=PeakValues(speed=120.5, key_stroke=6.25, code_length=float("inf")),
        word_typing_rate=42.5,
    )


def test_history_record_matches_legacy_dict():
    record = build_history_record(
        _ctx(), date="2026-10-24 12:00:00", slow_chars=[("测", 1.5)]
    )
    assert record == {
        "speed": 100.0,
        "keyStroke": 5.0,
        "codeLength": 3.0,
        "accuracy": 95.0,
        "wrongNum": 5,
        "correctionCount": 2,
        "backspaceCount": 10,
        "keyAccuracy": 94.67,
        "effectiveSpeed": 95.0,
        "charNum": 100,
        "keyStrokeCount": 300,
        "time": 60.0,
        "date": "2026-10-24 12:00:00",
        "peakSpeed": 120.5,
        "peakKeyStroke": 6.25,
        "peakCodeLength": 0.0,
        "slowChars": [("测", 1.5)],
        "wordTypingRate": 42.5,
        "biaoDingCount": 3,
        "penalizedCharCount": 75,
        "correctionRate": 2.0,
        "backspaceRate": 10.0,
        "biaoDingRate": 3.0,
        "slowestCharTime": 1.5,
        "slowCharCount": 1,
        "slowCharTotalTime": 1.5,
        "firstCharTime": 0.0,
        "fastestCharTime": 0.0,
        "longestCorrectStreak": 0,
        "longestWrongStreak": 0,
        "avgCorrectStreak": 0.0,
        "avgWrongStreak": 0.0,
    }
    # 键顺序与旧手工 dict 一致（历史文件可读性）
    assert list(record) == [
        "speed",
        "keyStroke",
        "codeLength",
        "accuracy",
        "wrongNum",
        "correctionCount",
        "backspaceCount",
        "keyAccuracy",
        "effectiveSpeed",
        "charNum",
        "keyStrokeCount",
        "time",
        "date",
        "peakSpeed",
        "peakKeyStroke",
        "peakCodeLength",
        "slowChars",
        "wordTypingRate",
        "biaoDingCount",
        "penalizedCharCount",
        "correctionRate",
        "backspaceRate",
        "biaoDingRate",
        "slowestCharTime",
        "slowCharCount",
        "slowCharTotalTime",
        "firstCharTime",
        "fastestCharTime",
        "longestCorrectStreak",
        "longestWrongStreak",
        "avgCorrectStreak",
        "avgWrongStreak",
    ]


def test_slice_stats_matches_legacy_dict():
    stats = build_slice_stats(_ctx(), slow_chars=[("测", 1.5)])
    assert stats == {
        "speed": 100.0,
        "keyStroke": 5.0,
        "codeLength": 3.0,
        "accuracy": 95.0,
        "keyAccuracy": 94.66666666666667,
        "effectiveSpeed": 95.0,
        "wrong_char_count": 5,
        "backspace_count": 10,
        "correction_count": 2,
        "char_count": 100,
        "key_stroke_count": 300,
        "time": 60.0,
        "peakSpeed": 120.5,
        "peakKeyStroke": 6.25,
        "peakCodeLength": 0.0,
        "penalized_char_count": 75,
        "correction_rate": 2.0,
        "backspace_rate": 10.0,
        "biao_ding_rate": 3.0,
        "slowest_char_time": 1.5,
        "slow_char_count": 1,
        "slow_char_total_time": 1.5,
        "first_char_time": 0.0,
        "fastest_char_time": 0.0,
        "longest_correct_streak": 0,
        "longest_wrong_streak": 0,
        "avg_correct_streak": 0.0,
        "avg_wrong_streak": 0.0,
        "slowChars": [("测", 1.5)],
    }


def test_finite_peak_code_length_passes_through():
    ctx = MetricContext(
        stat=SessionStat(time=10.0, char_count=10, key_stroke_count=25),
        peaks=PeakValues(code_length=2.5),
    )
    assert build_history_record(ctx)["peakCodeLength"] == 2.5
    assert build_slice_stats(ctx)["peakCodeLength"] == 2.5


def test_new_metric_registered_once_flows_to_both_outputs():
    """E2 回归：新增指标只需在注册表加一条，两份输出同时出现。"""
    extended = (
        *METRICS,
        Metric(
            history_key="demoMetric",
            slice_key="demo_metric",
            label="演示",
            value=lambda ctx: 7,
        ),
    )
    record = build_history_record(_ctx(), registry=extended)
    stats = build_slice_stats(_ctx(), registry=extended)
    assert record["demoMetric"] == 7
    assert stats["demo_metric"] == 7


def test_registry_covers_all_legacy_keys():
    history_keys = {m.history_key for m in METRICS if m.history_key}
    slice_keys = {m.slice_key for m in METRICS if m.slice_key}
    assert history_keys == {
        "speed",
        "keyStroke",
        "codeLength",
        "accuracy",
        "keyAccuracy",
        "effectiveSpeed",
        "wrongNum",
        "correctionCount",
        "backspaceCount",
        "charNum",
        "keyStrokeCount",
        "time",
        "peakSpeed",
        "peakKeyStroke",
        "peakCodeLength",
        "wordTypingRate",
        "biaoDingCount",
        "penalizedCharCount",
        "correctionRate",
        "backspaceRate",
        "biaoDingRate",
        "slowestCharTime",
        "slowCharCount",
        "slowCharTotalTime",
        "firstCharTime",
        "fastestCharTime",
        "longestCorrectStreak",
        "longestWrongStreak",
        "avgCorrectStreak",
        "avgWrongStreak",
    }
    assert slice_keys == {
        "speed",
        "keyStroke",
        "codeLength",
        "accuracy",
        "keyAccuracy",
        "effectiveSpeed",
        "wrong_char_count",
        "backspace_count",
        "correction_count",
        "char_count",
        "key_stroke_count",
        "time",
        "peakSpeed",
        "peakKeyStroke",
        "peakCodeLength",
        "penalized_char_count",
        "correction_rate",
        "backspace_rate",
        "biao_ding_rate",
        "slowest_char_time",
        "slow_char_count",
        "slow_char_total_time",
        "first_char_time",
        "fastest_char_time",
        "longest_correct_streak",
        "longest_wrong_streak",
        "avg_correct_streak",
        "avg_wrong_streak",
    }
