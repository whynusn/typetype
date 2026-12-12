"""Phase 83 完成宣告收口门禁（见 ADR-314）。

审计 Phase 83 的既定范围是否全部落地：part1（ADR-313：峰值码长注册表
label 正名——`peakCodeLength` 的取值语义自 Phase 78 起已锁死为最小值：
`typing_events.PeaksUpdated` 仅当本次提交的 `codeLength` 小于当前峰值
时才更新（1 秒峰值守卫之后才计入，见 ADR-143），即单场最佳（最短）
码长——码长越低越好；未出现峰值时 inf 转 0.0。逐周期趋势口径同款：
Phase 78-part1 的逐周期峰值码长是各场 `peakCodeLength` 原值的最小值
（ADR-303），Phase 79-part1 的平均峰值码长是各场峰值的均值（ADR-305）。
但注册表里该指标的展示 label 自治分析 E2 起一直是“最长码长”——与
最小值语义事实相反。最大值语义的量是 `peakSpeed`（label“最高速度”）
与 `peakKeyStroke`（label“最高击键”），码长取最小值却标“最长”，任何
按 label 读数的人都会把该值理解为单场最差码长。part1 只正名 label：
`metrics.py` 注册表 `peakCodeLength` 的 label 由“最长码长”正名为
“最短码长”（单位“键/字”不变，history_key / slice_key 不变），并在
注册条目上加注释言明最小值语义与旧 label 错误的原因；键名 / 取值 /
精度 / 键顺序 / 成绩文本 / 趋势图指标名均不动；历史 ADR（303–312）中
“最长码长”的记述是当时的既有文案，不改写历史。

本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 83 完成：门禁覆盖 ADR-313/314 各一篇、label 恰为
“最短码长”且全注册表无“最长码长”label、其余十六 label 原样不动且
全表 label 唯一、最小值语义（驱动真实 TypingService：码长 3.0 → 1.5 →
3.0，峰值 3.0 → 1.5 后保持 1.5，变大不抬高峰值）、未出现峰值时两份
输出均为 0.0、有限峰值 1.5 两份输出直通、历史记录键顺序
`peakKeyStroke → peakCodeLength → slowChars` 不动、趋势图第十九项
“峰值码长”指标名与四十九指标 / 五十一键原样不动、成绩文本“峰值…”
组合项原样不动、既有十二卡与十列与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 83 的 ADR 是连续的——313（part1），本收口为 314。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)
from src.backend.domain.metrics import (
    METRICS,
    MetricContext,
    PeakValues,
    build_history_record,
    build_slice_stats,
)
from src.backend.domain.services.typing_service import TypingService
from src.backend.models.entity.session_stat import SessionStat

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
METRICS_PY = REPO_ROOT / "src/backend/domain/metrics.py"
SCORE_DTO = REPO_ROOT / "src/backend/models/dto/score_dto.py"
PART1_TEST = REPO_ROOT / "tests/test_phase83_part1_peak_code_length_label.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

DOC = "你好世界这是一个测试文本"

EXPECTED_LABELS = [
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

METRIC_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "正确率",
    "速度",
    "场次",
    "最高速度",
    "键准",
    "峰值速度",
    "平均峰值速度",
    "平均正确率",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "平均码长",
    "平均打词率",
    "峰值码长",
    "平均峰值码长",
    "峰值击键",
    "平均峰值击键",
    "平均击键",
    "平均有效速度",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "平均错字",
    "峰值错字",
    "平均修正",
    "峰值修正",
    "平均退格",
    "峰值退格",
    "平均标顶",
    "峰值标顶",
    "平均耗时",
    "峰值耗时",
    "平均字数",
    "峰值字数",
    "平均正确字数",
    "峰值正确字数",
    "平均击键总数",
    "峰值击键总数",
    "总击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "峰值最长连对",
]

# ADR-468：指标条已按统计口径分组（总量 / 速率 / 平均 / 峰值 / 平均峰值）；
# 文件内文案顺序是组顺序，扁平顺序由 metricGroupFlatIndices 还原——
# 顺序断言用此表，集合与缺省仍以 METRIC_LABELS 为准。
GROUP_ORDER_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "场次",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "总击键总数",
    "正确率",
    "速度",
    "键准",
    "平均正确率",
    "平均码长",
    "平均打词率",
    "平均击键",
    "平均有效速度",
    "平均错字",
    "平均修正",
    "平均退格",
    "平均标顶",
    "平均耗时",
    "平均字数",
    "平均正确字数",
    "平均击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "最高速度",
    "峰值速度",
    "峰值码长",
    "峰值击键",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "峰值错字",
    "峰值修正",
    "峰值退格",
    "峰值标顶",
    "峰值耗时",
    "峰值字数",
    "峰值正确字数",
    "峰值击键总数",
    "峰值最长连对",
    "平均峰值速度",
    "平均峰值码长",
    "平均峰值击键",
]

CARD_LABELS = [
    "今日字数",
    "总字数",
    "平均速度",
    "最高速度",
    "平均键准",
    "总场次",
    "总耗时",
    "总错误字数",
    "总正确字数",
    "最高峰值速度",
    "平均正确率",
    "平均峰值速度",
]

HEADER_LABELS = [
    "日期",
    "段",
    "速度",
    "键准",
    "字数",
    "耗时",
    "错字",
    "正确字",
    "峰值速度",
    "正确率",
]

TREND_KEY_SET = {
    "date",
    "period",
    "chars",
    "timeSeconds",
    "errorChars",
    "correctChars",
    "accuracy",
    "speed",
    "maxSpeed",
    "sessions",
    "keyAccuracy",
    "peakSpeed",
    "avgPeakSpeed",
    "avgAccuracy",
    "keyStrokes",
    "corrections",
    "backspaces",
    "avgBackspaces",
    "peakBackspaces",
    "biaoDings",
    "avgBiaoDings",
    "peakBiaoDings",
    "avgTime",
    "peakTime",
    "avgChars",
    "peakChars",
    "avgCorrectChars",
    "peakCorrectChars",
    "avgKeyStrokeCount",
    "peakKeyStrokeCount",
    "totalKeyStrokeCount",
    "avgSlowestCharTime",
    "avgLongestCorrectStreak",
    "avgLongestWrongStreak",
    "peakLongestCorrectStreak",
    "avgCodeLength",
    "avgWordTypingRate",
    "peakCodeLength",
    "avgPeakCodeLength",
    "peakKeyStroke",
    "avgPeakKeyStroke",
    "avgKeyStroke",
    "avgEffectiveSpeed",
    "peakEffectiveSpeed",
    "peakAccuracy",
    "peakWordTypingRate",
    "peakKeyAccuracy",
    "avgErrorChars",
    "peakErrorChars",
    "avgCorrections",
    "peakCorrections",
}


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _peak_code_length_metric():
    return next(m for m in METRICS if m.history_key == "peakCodeLength")


class InMemoryTypingHistoryStore:
    def __init__(self, records=None):
        self.data = {"version": 1, "records": records or []}

    def load(self):
        return {
            "version": self.data.get("version", 1),
            "records": list(self.data.get("records", [])),
        }

    def save(self, data):
        self.data = data


class TestPhase83Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(313)
        assert "最短码长" in part1
        assert "peakCodeLength" in part1
        assert "Phase 83-part1" in part1
        closure = _read_adr(314)
        assert "完成" in closure
        assert "最短码长" in closure
        assert "peakCodeLength" in closure
        assert "Phase 83" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure
        assert "最长码长" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 83-part1 测试文件必须仍在"

    def test_architecture_declares_phase83_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 83 已收口完成" in arch
        assert "ADR-314" in arch


class TestPeakCodeLengthLabelGate:
    def test_label_is_shortest_not_longest(self) -> None:
        metric = _peak_code_length_metric()
        assert metric.label == "最短码长"
        assert metric.unit == "键/字"
        assert metric.history_key == "peakCodeLength"
        assert metric.slice_key == "peakCodeLength"
        # 全注册表没有任何一个 label 是旧的“最长码长”。
        assert all(m.label != "最长码长" for m in METRICS)

    def test_all_labels_unchanged_and_unique(self) -> None:
        assert [m.label for m in METRICS] == EXPECTED_LABELS
        assert len({m.label for m in METRICS}) == len(METRICS)

    def test_registry_comment_explains_rename(self) -> None:
        # metrics.py 注册条目上的注释须言明最小值语义与旧 label 错误的原因，
        # 旧文案只允许出现在解释性注释里，不允许再成为任何 label 值。
        source = _read(METRICS_PY)
        assert "最短码长" in source
        assert "旧 label" in source
        assert "最长码长" in source
        assert 'label="最短码长"' in source
        assert 'label="最长码长"' not in source


class TestPeakCodeLengthMinSemantics:
    def test_peak_is_session_minimum_not_maximum(self) -> None:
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

    def test_no_peak_yet_is_zero_in_both_outputs(self) -> None:
        ctx = MetricContext(
            stat=SessionStat(time=10.0, char_count=10, key_stroke_count=25),
            peaks=PeakValues(code_length=float("inf")),
        )
        assert build_history_record(ctx)["peakCodeLength"] == 0.0
        assert build_slice_stats(ctx)["peakCodeLength"] == 0.0

    def test_finite_peak_code_length_passes_through_both_outputs(self) -> None:
        ctx = MetricContext(
            stat=SessionStat(time=10.0, char_count=10, key_stroke_count=25),
            peaks=PeakValues(code_length=1.5),
        )
        assert build_history_record(ctx)["peakCodeLength"] == 1.5
        assert build_slice_stats(ctx)["peakCodeLength"] == 1.5

    def test_history_and_slice_key_order_unchanged(self) -> None:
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
        assert list(record).index("slowChars") == (
            list(record).index("peakCodeLength") + 1
        )
        assert record["peakCodeLength"] == 2.5
        stats = build_slice_stats(ctx, slow_chars=[("测", 1.5)])
        assert stats["peakCodeLength"] == 2.5


class TestTrendChartPeakCodeLengthMetricUntouched:
    def test_metric_selector_still_has_forty_nine_items_in_order(
        self,
    ) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        positions = [
            code.index(f'SegmentedItem {{ text: qsTr("{label}") }}')
            for label in GROUP_ORDER_LABELS
        ]
        assert positions == sorted(positions), (
            "ADR-468：指标条已按统计口径分组，文件内文案顺序须为组顺序"
            "（总量 / 速率 / 平均 / 峰值 / 平均峰值）；扁平顺序由 "
            "metricGroupFlatIndices 还原，见 test_adr468_trend_metric_grouping.py"
        )
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_peak_code_length_axis_max_and_label_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxPeakCodeLength" in code
        assert "Number(displayData[i].peakCodeLength)" in code
        # 峰值码长轴上限仍为 metricIndex === 18 显式分支、轴底 5；
        # 平均峰值码长仍为 metricIndex === 19 显式分支、轴底 5。
        assert "Math.max(5, Math.ceil(maxPeakCodeLength * 1.15))" in code
        assert "Math.max(5, Math.ceil(maxAvgPeakCodeLength * 1.15))" in code
        assert (
            "                : metricIndex === 18\n"
            "                ? Math.max(5, Math.ceil(maxPeakCodeLength * 1.15))\n"
            "                : metricIndex === 19\n"
            "                ? Math.max(5, Math.ceil(maxAvgPeakCodeLength * 1.15))"
            in code
        )
        # 峰值码长刻度仍为两位小数 "%.2f"：metricIndex === 18 走 "%.2f" 分支；
        # 平均峰值码长仍为 metricIndex === 19 走 "%.2f" 分支；
        # 平均码长仍为 metricIndex === 16 走 "%.2f" 分支。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code

    def test_peak_code_length_bar_label_and_values(self) -> None:
        code = _code(_read(TREND))
        # 柱标签：峰值码长为 metricIndex === 18 显式分支、平均峰值码长
        # 为 metricIndex === 19 显式分支。
        assert (
            "                            : trendChart.metricIndex === 18\n"
            '                            ? qsTr("峰值码长")\n'
            "                            : trendChart.metricIndex === 19\n"
            '                            ? qsTr("平均峰值码长")' in code
        )
        # 绘图值：峰值码长取逐周期 peakCodeLength 原值，缺失以 0 兜底。
        assert (
            "values.push(item && item.peakCodeLength ? Number(item.peakCodeLength) : 0)"
            in code
        )
        assert (
            "values.push(item && item.avgPeakCodeLength ? Number(item.avgPeakCodeLength) : 0)"
            in code
        )
        assert code.index(
            "values.push(item && item.peakCodeLength ? Number(item.peakCodeLength) : 0)"
        ) < code.index(
            "values.push(item && item.avgPeakCodeLength ? Number(item.avgPeakCodeLength) : 0)"
        )

    def test_trend_key_set_still_exactly_fifty_one(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    {
                        "date": "2026-07-08 10:00:00",
                        "charNum": 50,
                        "time": 100.0,
                        "wrongNum": 2,
                        "speed": 60.0,
                        "keyStroke": 5.0,
                        "correctionCount": 7,
                        "backspaceCount": 5,
                        "biaoDingCount": 12,
                        "codeLength": 2.0,
                        "wordTypingRate": 50.0,
                        "peakCodeLength": 1.5,
                        "peakSpeed": 120.0,
                        "peakKeyStroke": 12.0,
                    }
                ]
            ),
            today_provider=lambda: date(2026, 7, 9),
        )
        for period in ("day", "week", "month", "year"):
            trend = gateway.get_trend(period)
            assert trend, f"{period} 粒度趋势不得为空"
            assert all(set(item) == TREND_KEY_SET for item in trend)
            # 仅含记录的那个周期 peakCodeLength 为 1.5（原值直通），
            # 其余空周期为 0.0（无有效峰值哨兵）。
            values = [item["peakCodeLength"] for item in trend]
            assert values.count(1.5) == 1
            assert set(values) == {0.0, 1.5}


class TestTrendSnapshotChain:
    def test_trend_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _code(_read(TREND))
        assert "property var typingHistoryDailyTrend: []" in code
        assert "appBridge.typingHistoryDailyTrend" not in code
        assert (
            "typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend"
            in _code(_read(PAGE))
        )
        bridge = _read(BRIDGE)
        assert "def typingHistoryDailyTrend" in bridge
        assert "period = self._trend_period" in bridge
        assert "get_trend(period)" in bridge


class TestNeighbouringSurfacesUntouched:
    def test_score_text_peak_combo_unchanged(self) -> None:
        # 成绩文本不走注册表 label：ScoreDTO 的峰值组合项仍为硬编码
        # “峰值 speed/keyStroke/codeLength”，正名不改成绩文本。
        code = _read(SCORE_DTO)
        assert (
            'f"峰值{metric(self.peak_speed):.2f}/{metric(self.peak_key_stroke):.2f}/{metric(self.peak_code_length):.2f}"'
            in code
        )
        assert '("peak", "峰值")' in code
        assert "最短码长" not in code
        assert "最长码长" not in code

    def test_stats_cards_twelve_cards_unchanged(self) -> None:
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为今日字数 / 总字数 / 平均速度 / 最高速度 / "
            "平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数 / "
            "最高峰值速度 / 平均正确率 / 平均峰值速度，平均峰值速度末位"
        )
        assert "columns: width >= 760 ? 3 : 2" in code
        assert "typingHistoryMaxPeakSpeed.toFixed(1)" in code
        assert "typingHistoryAverageAccuracy.toFixed(1)" in code
        assert "typingHistoryAveragePeakSpeed.toFixed(1)" in code

    def test_recent_results_ten_columns_unchanged(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        assert (
            code.index("id: hDate")
            < code.index("id: hSeg")
            < code.index("id: hSpeed")
            < code.index("id: hAcc")
            < code.index("id: hChars")
            < code.index("id: hTime")
            < code.index("id: hErr")
            < code.index("id: hCorrect")
            < code.index("id: hPeak")
            < code.index("id: hAccuracy")
        )
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
