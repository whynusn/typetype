"""Phase 83-part1：峰值码长注册表 label 正名（ADR-313）。

peakCodeLength 是单场最佳（最短）码长：会话内逐次提交 codeLength 的
最小值（typing_events.PeaksUpdated 仅当 codeLength 更小时才更新，
1 秒峰值守卫之后才计入；未出现峰值时 inf 转 0.0）。旧注册表 label
“最长码长”与该语义相反——最大值语义的量是 peakSpeed / peakKeyStroke，
码长越低越好。本轮只正名 label，不改任何键名、取值、精度与键顺序；
趋势图“峰值码长”指标名与成绩文本“峰值…”组合项不在本轮范围内。
"""

from src.backend.domain.metrics import (
    METRICS,
    MetricContext,
    PeakValues,
    build_history_record,
    build_slice_stats,
)
from src.backend.domain.services.typing_service import TypingService
from src.backend.models.entity.session_stat import SessionStat

DOC = "你好世界这是一个测试文本"


def _peak_code_length_metric():
    return next(m for m in METRICS if m.history_key == "peakCodeLength")


def test_peak_code_length_label_is_shortest_not_longest():
    metric = _peak_code_length_metric()
    assert metric.label == "最短码长"
    assert metric.unit == "键/字"
    assert metric.history_key == "peakCodeLength"
    assert metric.slice_key == "peakCodeLength"
    assert all(m.label != "最长码长" for m in METRICS)


def test_all_other_labels_unchanged_and_unique():
    assert [m.label for m in METRICS] == [
        "速度",
        "击键",
        "码长",
        "字准",
        "错字",
        "回改",
        "退格",
        "键准",
        "有效速度",
        "字数",
        "键数",
        "时间",
        "最高速度",
        "最高击键",
        "最短码长",
        "打词率",
        "标顶",
        "有效字数",
        "回改率",
        "退格率",
        "标顶率",
        "最慢字耗时",
        "慢字个数",
        "慢字总耗时",
        "首字耗时",
        "最快字耗时",
        "最长连对",
        "最长连错",
        "平均连对",
        "平均连错",
    ]
    assert len({m.label for m in METRICS}) == len(METRICS)


def test_peak_code_length_is_session_minimum_not_maximum():
    """码长 3.0 → 1.5 → 3.0：峰值只取最小值，后一次变大不抬高峰值。"""
    service = TypingService()
    service.set_plain_doc(DOC)
    service.set_total_chars(len(DOC))
    service.start()
    service.accumulate_time(1.0)
    service.handle_committed_text("你好", 2)
    for _ in range(6):
        service.accumulate_key()
    assert service.state.score_data.codeLength == 3.0
    service.update_peaks()
    assert service.state.peak_code_length == 3.0
    service.handle_committed_text("世界", 2)
    assert service.state.score_data.codeLength == 1.5
    service.update_peaks()
    assert service.state.peak_code_length == 1.5
    for _ in range(6):
        service.accumulate_key()
    assert service.state.score_data.codeLength == 3.0
    service.update_peaks()
    assert service.state.peak_code_length == 1.5
    assert service.verify_replay()


def test_no_peak_yet_is_zero_in_both_outputs():
    ctx = MetricContext(
        stat=SessionStat(time=10.0, char_count=10, key_stroke_count=25),
        peaks=PeakValues(code_length=float("inf")),
    )
    assert build_history_record(ctx)["peakCodeLength"] == 0.0
    assert build_slice_stats(ctx)["peakCodeLength"] == 0.0


def test_finite_peak_code_length_passes_through_both_outputs():
    ctx = MetricContext(
        stat=SessionStat(time=10.0, char_count=10, key_stroke_count=25),
        peaks=PeakValues(code_length=1.5),
    )
    assert build_history_record(ctx)["peakCodeLength"] == 1.5
    assert build_slice_stats(ctx)["peakCodeLength"] == 1.5


def test_history_and_slice_key_order_unchanged():
    ctx = MetricContext(
        stat=SessionStat(
            time=60.0,
            key_stroke_count=300,
            char_count=100,
            wrong_char_count=5,
            backspace_count=10,
            correction_count=2,
            biao_ding_count=3,
            slow_chars=[("测", 1.5)],
        ),
        peaks=PeakValues(speed=120.5, key_stroke=6.25, code_length=2.5),
        word_typing_rate=42.5,
    )
    record = build_history_record(
        ctx, date="2026-10-24 12:00:00", slow_chars=[("测", 1.5)]
    )
    assert list(record).index("peakCodeLength") == (
        list(record).index("peakKeyStroke") + 1
    )
    assert list(record).index("slowChars") == (list(record).index("peakCodeLength") + 1)
    assert record["peakCodeLength"] == 2.5
    stats = build_slice_stats(ctx, slow_chars=[("测", 1.5)])
    assert stats["peakCodeLength"] == 2.5
