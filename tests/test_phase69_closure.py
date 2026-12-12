"""Phase 69 完成宣告收口门禁（见 ADR-286）。

审计 Phase 69 的既定范围是否全部落地：part1（ADR-285：个人中心
趋势图平均峰值速度系列——个人中心趋势图已在 Phase 64-part1 下发
逐周期场内峰值速度（peakSpeed——周期内各场 peakSpeed 原值的
最大值），但趋势图仍没有平均峰值速度指标：同字数同平均速度同最高
速度同场内峰值速度的两天在趋势图上看不出各场峰值的典型爆发水平
差别（例如两天各打 100 字、平均速度与最高速度同为 60、场内峰值
速度同为 150，一天两场 peakSpeed 120 与 150、一天一场 150，
峰值速度两柱同高，典型爆发 135.0 与 150.0 仍需心算）。
本轮：网关趋势四粒度逐周期新增 avgPeakSpeed——周期内各场
peakSpeed 原值的均值，取整 1 位小数；无有效峰值的周期为 0.0，
不由字数或总耗时反推，与逐周期 speed 同款均值口径（见 ADR-259），
不是场内峰值速度 peakSpeed；ProfileTrendChart 指标切换补第十一项
“平均峰值速度”（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 /
场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度，缺省字数，纯展示
切换、不调桥接）→ 同一柱状图按指标切换：绘图值（平均峰值速度读
逐周期 avgPeakSpeed 原值，缺失以 0 兜底）、轴上限（平均峰值速度走
自己的 max(10, ceil(max × 1.15))，与速度、最高速度、峰值速度同款
轴底 10、无 100 上限）、刻度格式（平均峰值速度刻度为一位小数
"%.1f"，与耗时、正确率、速度、最高速度、键准与峰值速度同款）、
柱标签（qsTr("平均峰值速度")）与柱色（平均峰值速度系列用主色
primaryColor——速率量纲，不另设专色；错误字仍用警示色，正确字
仍用成功色）。既有行为不动：范围切换四项与缺省按天、横轴标签
formatAxisLabel 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 69 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 69 的 ADR 是连续的——285（part1），本收口为 286。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
PART1_TEST = REPO_ROOT / "tests/test_phase69_part1_profile_trend_avg_peak_speed.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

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
    # Phase 70-part1 演进：卡片随平均峰值速度下发而扩为十二张（见 ADR-287），
    # 平均峰值速度末位。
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


class TestPhase69Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(285)
        assert "平均峰值速度" in part1
        assert "avgPeakSpeed" in part1
        assert "_mean_peak_speed" in part1
        assert "Phase 69-part1" in part1
        closure = _read_adr(286)
        assert "完成" in closure
        assert "平均峰值速度" in closure
        assert "avgPeakSpeed" in closure
        assert "maxAvgPeakSpeed" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 69-part1 测试文件必须仍在"

    def test_architecture_declares_phase69_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 69 已收口完成" in arch
        assert "ADR-286" in arch


class TestGatewayAvgPeakSpeedCaliber:
    def _gateway(self, records):
        return TypingHistoryGateway(
            InMemoryTypingHistoryStore(records),
            today_provider=lambda: date(2026, 7, 9),
        )

    def test_same_chars_speed_peak_different_avg_peak_differs(self) -> None:
        # 鉴别例：两天字数同为 100、平均速度与最高速度同为 60.0、
        # 场内峰值速度同为 150.0，一天两场 peakSpeed 120 与 150、
        # 一天一场 150——peakSpeed 两柱同高，avgPeakSpeed 135.0
        # 与 150.0 不再同高。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 50,
                    "time": 100.0,
                    "wrongNum": 5,
                    "speed": 60.0,
                    "peakSpeed": 120.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 50,
                    "time": 100.0,
                    "wrongNum": 5,
                    "speed": 60.0,
                    "peakSpeed": 150.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 200.0,
                    "wrongNum": 10,
                    "speed": 60.0,
                    "peakSpeed": 150.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 100
        assert trend[-2]["maxSpeed"] == trend[-1]["maxSpeed"] == 60.0
        assert trend[-2]["peakSpeed"] == trend[-1]["peakSpeed"] == 150.0
        assert trend[-2]["avgPeakSpeed"] == 135.0
        assert trend[-1]["avgPeakSpeed"] == 150.0

    def test_avg_peak_speed_is_not_peak_speed(self) -> None:
        # 平均峰值速度取各场 peakSpeed 原值的均值，不是各场 peakSpeed
        # 原值的最大值：两场 peakSpeed 各 100 与 200，场内峰值速度为
        # 200.0，平均峰值速度为 150.0。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 50,
                    "speed": 60.0,
                    "peakSpeed": 100.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 50,
                    "speed": 60.0,
                    "peakSpeed": 200.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["peakSpeed"] == 200.0
        assert trend[-1]["avgPeakSpeed"] == 150.0
        assert TypingHistoryGateway._mean_peak_speed(
            [100.0, 200.0]
        ) != TypingHistoryGateway._max_peak_speed([100.0, 200.0])
        assert TypingHistoryGateway._mean_peak_speed([100.0, 200.0]) == 150.0
        assert TypingHistoryGateway._max_peak_speed([100.0, 200.0]) == 200.0

    def test_avg_peak_speed_uses_same_mean_caliber_as_speed(self) -> None:
        # 与逐周期 speed 同款均值口径：_mean_peak_speed 与 _mean_speed
        # 同形，只字段不同；空列表均为 0.0。
        assert (
            TypingHistoryGateway._mean_peak_speed([60.0, 60.0])
            == TypingHistoryGateway._mean_speed([60.0, 60.0])
            == 60.0
        )
        assert TypingHistoryGateway._mean_peak_speed([]) == 0.0
        assert TypingHistoryGateway._mean_speed([]) == 0.0

    def test_avg_peak_speed_ignores_missing_invalid_negative_values(self) -> None:
        # 缺失 / 非法 / 负值不计入均值分母——与平均速度同款守卫；
        # 只有非法峰值的周期平均峰值速度为 0.0。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "peakSpeed": 200.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "peakSpeed": -5.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 10,
                    "peakSpeed": "bad",
                },
                {"date": "2026-07-09 13:00:00", "charNum": 10},
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 10,
                    "peakSpeed": -1.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["avgPeakSpeed"] == 200.0
        assert trend[-2]["avgPeakSpeed"] == 0.0

    def test_avg_peak_speed_zero_when_no_records(self) -> None:
        gateway = self._gateway([])
        trend = gateway.get_trend("day")
        assert all(item["avgPeakSpeed"] == 0.0 for item in trend)
        assert all(item["peakSpeed"] == 0.0 for item in trend)

    def test_avg_peak_speed_rounds_to_one_decimal(self) -> None:
        gateway = self._gateway(
            [
                {"date": "2026-07-09 10:00:00", "charNum": 10, "peakSpeed": 123.06},
                {"date": "2026-07-09 11:00:00", "charNum": 10, "peakSpeed": 120.0},
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["avgPeakSpeed"] == 121.5

    def test_all_four_granularities_carry_thirteen_key_set(self) -> None:
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 120.0,
                    "wrongNum": 2,
                    "speed": 60.0,
                    "keyAccuracy": 80.0,
                    "peakSpeed": 120.0,
                },
            ]
        )
        for period, expected_len in (
            ("hour", 24),
            ("day", 30),
            ("week", 12),
            ("month", 12),
        ):
            trend = gateway.get_trend(period)
            assert len(trend) == expected_len
            assert all(set(item) == TREND_KEY_SET for item in trend)


class TestTrendChartAvgPeakSpeedMetric:
    def test_metric_selector_has_seventeen_items_in_order_defaults_to_chars(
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
        # 指标切换是纯展示切换，不调桥接、不改范围。
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_avg_peak_speed_axis_max_and_label_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxAvgPeakSpeed" in code
        assert "Number(displayData[i].avgPeakSpeed)" in code
        assert "property real axisMax: metricIndex === 0" in code
        # 平均峰值速度轴上限走自己的 max(10, ceil(max × 1.15))，与速度、
        # 最高速度、峰值速度同款轴底 10（速率量纲，无 100 上限）。
        assert "Math.max(10, Math.ceil(maxAvgPeakSpeed * 1.15))" in code
        # 平均峰值速度刻度为一位小数 "%.1f"：metricIndex === 10 进
        # "%.1f" 分支；字数、错误字、正确字与场次仍为整数 "%d"。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code

    def test_avg_peak_speed_bar_label_and_values_and_color(self) -> None:
        code = _code(_read(TREND))
        # 柱标签：峰值速度为 metricIndex === 9 显式分支、平均峰值速度为
        # metricIndex === 10 显式分支、平均正确率为 metricIndex === 11 显式分支、总击键数为 metricIndex === 12 显式分支、总修正次数为 metricIndex === 13 显式分支、总退格次数为 metricIndex === 14 显式分支、总标顶次数为 metricIndex === 15 显式分支、平均码长为 metricIndex === 16 显式分支、平均打词率为 metricIndex === 17 显式分支、峰值码长为 metricIndex === 18 显式分支、平均峰值码长为 metricIndex === 19 显式分支、峰值击键为 metricIndex === 20 显式分支、平均峰值击键为 metricIndex === 21 显式分支、平均击键为 metricIndex === 22 显式分支、平均有效速度为 metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为 metricIndex === 26 显式分支、峰值键准为 metricIndex === 27 显式分支、平均错字为 metricIndex === 28 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、末位 else 为峰值字数。
        assert (
            "                            : trendChart.metricIndex === 9\n"
            '                            ? qsTr("峰值速度")\n'
            "                            : trendChart.metricIndex === 10\n"
            '                            ? qsTr("平均峰值速度")\n'
            "                            : trendChart.metricIndex === 11\n"
            '                            ? qsTr("平均正确率")\n'
            "                            : trendChart.metricIndex === 12\n"
            '                            ? qsTr("总击键数")\n'
            "                            : trendChart.metricIndex === 13\n"
            '                            ? qsTr("总修正次数")\n'
            "                            : trendChart.metricIndex === 14\n"
            '                            ? qsTr("总退格次数")\n'
            "                            : trendChart.metricIndex === 15\n"
            '                            ? qsTr("总标顶次数")\n'
            "                            : trendChart.metricIndex === 16\n"
            '                            ? qsTr("平均码长")\n'
            "                            : trendChart.metricIndex === 17\n"
            '                            ? qsTr("平均打词率")\n'
            "                            : trendChart.metricIndex === 18\n"
            '                            ? qsTr("峰值码长")\n'
            "                            : trendChart.metricIndex === 19\n"
            '                            ? qsTr("平均峰值码长")\n'
            "                            : trendChart.metricIndex === 20\n"
            '                            ? qsTr("峰值击键")\n'
            "                            : trendChart.metricIndex === 21\n"
            '                            ? qsTr("平均峰值击键")\n'
            "                            : trendChart.metricIndex === 22\n"
            '                            ? qsTr("平均击键")\n'
            "                            : trendChart.metricIndex === 23\n"
            '                            ? qsTr("平均有效速度")\n'
            "                            : trendChart.metricIndex === 24\n"
            '                            ? qsTr("峰值有效速度")\n'
            "                            : trendChart.metricIndex === 25\n"
            '                            ? qsTr("峰值正确率")\n'
            "                            : trendChart.metricIndex === 26\n"
            '                            ? qsTr("峰值打词率")\n'
            "                            : trendChart.metricIndex === 27\n"
            '                            ? qsTr("峰值键准")\n'
            "                            : trendChart.metricIndex === 28\n"
            '                            ? qsTr("平均错字")\n'
            "                            : trendChart.metricIndex === 29\n"
            '                            ? qsTr("峰值错字")\n'
            "                            : trendChart.metricIndex === 30\n"
            '                            ? qsTr("平均修正")\n'
            "                            : trendChart.metricIndex === 31\n"
            '                            ? qsTr("峰值修正")\n'
            "                            : trendChart.metricIndex === 32\n"
            '                            ? qsTr("平均退格")\n'
            "                            : trendChart.metricIndex === 33\n"
            '                            ? qsTr("峰值退格")\n'
            "                            : trendChart.metricIndex === 34\n"
            '                            ? qsTr("平均标顶")\n'
            "                            : trendChart.metricIndex === 35\n"
            '                            ? qsTr("峰值标顶")\n'
            "                            : trendChart.metricIndex === 36\n"
            '                            ? qsTr("平均耗时")\n'
            "                            : trendChart.metricIndex === 37\n"
            '                            ? qsTr("峰值耗时")\n'
            "                            : trendChart.metricIndex === 38\n"
            '                            ? qsTr("平均字数")\n'
            "                            : trendChart.metricIndex === 39\n"
            '                            ? qsTr("峰值字数")\n'
            "                            : trendChart.metricIndex === 40\n"
            '                            ? qsTr("平均正确字数")\n'
            "                            : trendChart.metricIndex === 41\n"
            '                            ? qsTr("峰值正确字数")\n'
            "                            : trendChart.metricIndex === 42\n"
            '                            ? qsTr("平均击键总数")\n'
            "                            : trendChart.metricIndex === 43\n"
            '                            ? qsTr("峰值击键总数")\n'
            "                            : trendChart.metricIndex === 44\n"
            '                            ? qsTr("总击键总数")\n'
            "                            : trendChart.metricIndex === 45\n"
            '                            ? qsTr("平均最慢字耗时")\n'
            "                            : trendChart.metricIndex === 46\n"
            '                            ? qsTr("平均最长连对")\n'
            "                            : trendChart.metricIndex === 47\n"
            '                            ? qsTr("平均最长连错")\n'
            '                            : qsTr("峰值最长连对")' in code
        )
        # 绘图值：峰值速度为 metricIndex === 9 显式分支、平均峰值速度为
        # metricIndex === 10 显式分支、平均正确率为 metricIndex === 11 显式分支、总击键数为 metricIndex === 12 显式分支、总修正次数为 metricIndex === 13 显式分支、总退格次数为 metricIndex === 14 显式分支、总标顶次数为 metricIndex === 15 显式分支、平均码长为 metricIndex === 16 显式分支、平均打词率为 metricIndex === 17 显式分支、峰值码长为 metricIndex === 18 显式分支、平均峰值码长为 metricIndex === 19 显式分支、峰值击键为 metricIndex === 20 显式分支、平均峰值击键为 metricIndex === 21 显式分支、平均击键为 metricIndex === 22 显式分支、平均有效速度为 metricIndex === 23 显式分支、峰值有效速度为 metricIndex === 24 显式分支、峰值正确率为 metricIndex === 25 显式分支、峰值打词率为 metricIndex === 26 显式分支、峰值键准为 metricIndex === 27 显式分支、平均错字为 metricIndex === 28 显式分支、平均修正为 metricIndex === 30 显式分支、峰值修正为 metricIndex === 31 显式分支、平均退格为 metricIndex === 32 显式分支、峰值退格为 metricIndex === 33 显式分支、平均标顶为 metricIndex === 34 显式分支、峰值标顶为 metricIndex === 35 显式分支、平均耗时为 metricIndex === 36 显式分支、峰值耗时为 metricIndex === 37 显式分支、平均字数为 metricIndex === 38 显式分支、峰值字数为 metricIndex === 39 显式分支、平均正确字数为 metricIndex === 40 显式分支、峰值正确字数为 metricIndex === 41 显式分支、平均击键总数为 metricIndex === 42 显式分支、峰值击键总数为 metricIndex === 43 显式分支、总击键总数为 metricIndex === 44 显式分支、平均最慢字耗时为 metricIndex === 45 显式分支、平均最长连对为 metricIndex === 46 显式分支、平均最长连错为 metricIndex === 47 显式分支、末位 else 读逐周期 peakLongestCorrectStreak 原值，缺失以 0 兜底。
        assert "else if (metricIndex === 9)" in code
        assert "else if (metricIndex === 10)" in code
        assert (
            "values.push(item && item.avgPeakSpeed ? Number(item.avgPeakSpeed) : 0)"
            in code
        )
        assert code.index(
            "values.push(item && item.peakSpeed ? Number(item.peakSpeed) : 0)"
        ) < code.index(
            "values.push(item && item.avgPeakSpeed ? Number(item.avgPeakSpeed) : 0)"
        )
        # 柱色：平均峰值速度系列用主色（速率量纲，不另设专色），
        # 错误字仍用警示色，正确字仍用成功色。
        color = code[code.index("color: trendChart.metricIndex === 2") :]
        color = color[: color.index("borderColor")]
        assert (
            color.index("systemCriticalColor")
            < color.index("systemSuccessColor")
            < color.index("primaryColor")
        )

    def test_other_ten_metric_branches_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxChars" in code
        assert "Math.ceil(maxChars * 1.15)" in code
        assert "property real maxTimeSeconds" in code
        assert "Math.ceil(maxTimeSeconds * 1.15)" in code
        assert "property real maxErrorChars" in code
        assert "Math.max(5, Math.ceil(maxErrorChars * 1.15))" in code
        assert "property real maxCorrectChars" in code
        assert "Math.max(5, Math.ceil(maxCorrectChars * 1.15))" in code
        assert "property real maxAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxAccuracy * 1.15)))" in code
        assert "property real maxSpeed" in code
        assert "Math.max(10, Math.ceil(maxSpeed * 1.15))" in code
        assert "property real maxSessions" in code
        assert "Math.max(5, Math.ceil(maxSessions * 1.15))" in code
        assert "property real maxMaxSpeed" in code
        assert "Math.max(10, Math.ceil(maxMaxSpeed * 1.15))" in code
        assert "property real maxKeyAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxKeyAccuracy * 1.15)))" in code
        assert "property real maxPeakSpeed" in code
        assert "Math.max(10, Math.ceil(maxPeakSpeed * 1.15))" in code

    def test_range_axis_label_bar_width_empty_state_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "Layout.preferredHeight: 180" in code
        assert "暂无趋势数据" in code


class TestTrendSnapshotChain:
    def test_trend_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _code(_read(TREND))
        assert "property var typingHistoryDailyTrend: []" in code
        assert "appBridge.typingHistoryDailyTrend" not in code
        assert (
            "typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend"
            in _code(_read(PAGE))
        )
        bridge = _read(REPO_ROOT / "src/backend/presentation/bridge.py")
        assert "def typingHistoryDailyTrend" in bridge
        assert "period = self._trend_period" in bridge
        assert "get_trend(period)" in bridge


class TestNeighbouringSurfacesUntouched:
    def test_stats_cards_twelve_cards_unchanged(self) -> None:
        # Phase 70-part1 演进：统计卡片十二卡，平均峰值速度在平均正确率
        # 之后、模型末位；趋势图只补平均峰值速度指标，不动统计卡片
        # （统计卡片最高峰值速度是各场 peakSpeed 原值的最大值、趋势
        # 平均峰值速度是各场峰值的均值，口径见 ADR-279/285）。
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
        # Phase 68 的最近成绩表十列原样不动：趋势图只补平均峰值速度
        # 指标，不动最近成绩表（最近成绩表峰值速度列是单场峰值、
        # 趋势平均峰值速度是逐周期各场峰值的均值，口径见 ADR-277/285）。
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

    def test_settings_daily_trend_and_single_char_charts_untouched(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图原样不动。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code
        # Phase 34 / 35 的单字轨迹错误字数与正确字数折线图原样不动。
        assert ERROR_COUNT_CHART.exists()
        assert "systemCriticalColor" in _read(ERROR_COUNT_CHART)
        assert CORRECT_COUNT_CHART.exists()
        assert "systemSuccessColor" in _read(CORRECT_COUNT_CHART)

    def test_trend_chart_does_not_touch_other_components(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
