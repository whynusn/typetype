"""Phase 61-part1：个人中心趋势图场次系列（见 ADR-269）。

背景：历史记录自带单场条数（每条记录即一场），统计卡片（Phase 50）
已下发总场次，趋势图（Phase 52）已下发逐周期总耗时、（Phase 53）
已下发逐周期错误字数、（Phase 54）已下发逐周期正确字数、（Phase 55）
已下发逐周期正确率、（Phase 56）已下发逐周期速度，但个人中心趋势图
仍没有场次指标：同字数同耗时不同场次的两天在趋势图上看不出差别
（例如两天各打 100 字、耗时各 300 秒，一天 1 场、一天 3 场，字数与
耗时两柱同高，练习密度仍需心算）。本轮：
TypingHistoryGateway 趋势四粒度（小时 / 天 / 周 / 月）逐周期新增
sessions（落入该周期的记录条数，int；无记录的周期为 0，不由字数
或总耗时反推，与 get_summary() 的 total_sessions 同口径——
total_sessions 即全部记录条数）→ ProfileTrendChart 指标切换补第七项
“场次”（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次，
缺省字数），同一柱状图按指标切换绘图值、轴上限（场次走自己的
max(5, ceil(max × 1.15))，与错误字 / 正确字同款轴底 5、刻度取整）、
刻度格式（整数 "%d"，与字数、错误字与正确字同款）与柱色（场次系列
用主色）；范围切换、横轴标签、无数据占位均不动；Bridge / 快照 /
页面链路原样不动（typingHistoryDailyTrend 仍走快照下发，组件不直绑
桥接）。

不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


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


class TestGatewayTrendCarriesSessions:
    def _gateway(self, records):
        return TypingHistoryGateway(
            InMemoryTypingHistoryStore(records),
            today_provider=lambda: date(2026, 7, 9),
        )

    def test_all_four_granularities_carry_sessions(self) -> None:
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 120.0,
                    "wrongNum": 2,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 5,
                    "time": 60.0,
                    "wrongNum": 1,
                    "speed": 30.0,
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
            # Phase 71 演进：趋势项键集自 ADR-289 起恰十四项，新增逐周期
            # avgAccuracy（周期内各场正确率原值的均值，取整 1 位小数）。
            # Phase 72 演进：趋势项键集自 ADR-291 起恰十五项，新增逐周期
            # keyStrokes（周期内各场 keyStroke 原值的和，int）。
            # Phase 73 演进：趋势项键集自 ADR-293 起恰十六项，新增逐周期
            # corrections（周期内各场 correctionCount 原值的和，int）。
            # Phase 74 演进：趋势项键集自 ADR-295 起恰十七项，新增逐周期
            # backspaces（周期内各场 backspaceCount 原值的和，int）。
            # Phase 75 演进：趋势项键集自 ADR-297 起恰十八项，新增逐周期
            # biaoDings（周期内各场 biaoDingCount 原值的和，int）。
            # Phase 76 演进：趋势项键集自 ADR-299 起恰十九项，新增逐周期
            # avgCodeLength（周期内各场 codeLength 原值的均值，取整 2 位小数）。
            # Phase 77 演进：趋势项键集自 ADR-301 起恰二十项，新增逐周期
            # avgWordTypingRate（周期内各场 wordTypingRate 原值的均值，取整 1 位小数）。
            # Phase 78 演进：趋势项键集自 ADR-303 起恰二十一项，新增逐周期
            # peakCodeLength（周期内各场 peakCodeLength 原值的最小值，取整 2 位小数）。
            # Phase 79 演进：趋势项键集自 ADR-305 起恰二十二项，新增逐周期
            # avgPeakCodeLength（周期内各场 peakCodeLength 原值的均值，取整 2 位小数）。
            # Phase 80 演进：趋势项键集自 ADR-307 起恰二十三项，新增逐周期
            # peakKeyStroke（周期内各场 peakKeyStroke 原值的最大值，取整 1 位小数）。
            # Phase 81 演进：趋势项键集自 ADR-309 起恰二十四项，新增逐周期
            # avgPeakKeyStroke（周期内各场 peakKeyStroke 原值的均值，取整 1 位小数）。
            # Phase 82 演进：趋势项键集自 ADR-311 起恰二十五项，新增逐周期
            # avgKeyStroke（周期内各场 keyStroke 原值的均值，取整 1 位小数）。
            # Phase 84 演进：趋势项键集自 ADR-315 起恰二十六项，新增逐周期
            # avgEffectiveSpeed（周期内各场有效速度派生值的均值，取整 1 位小数）。
            # Phase 85 演进：趋势项键集自 ADR-317 起恰二十七项，新增逐周期
            # peakEffectiveSpeed（周期内各场有效速度派生值的最大值，取整 1 位小数）。
            # Phase 86 演进：趋势项键集自 ADR-319 起恰二十八项，新增逐周期
            # peakAccuracy（周期内各场正确率派生值的最大值，取整 1 位小数）。
            # Phase 87 演进：趋势项键集自 ADR-321 起恰二十九项，新增逐周期
            # peakWordTypingRate（周期内各场 wordTypingRate 原值的最大值，取整 1 位小数）。
            # Phase 88 演进：趋势项键集自 ADR-323 起恰三十项，新增逐周期
            # peakKeyAccuracy（周期内各场 keyAccuracy 原值的最大值，取整 1 位小数）。
            # Phase 89 演进：趋势项键集自 ADR-325 起恰三十一项，新增逐周期
            # avgErrorChars（周期内各场 wrongNum 原值的均值，取整 1 位小数）。
            # Phase 90 演进：趋势项键集自 ADR-327 起恰三十二项，新增逐周期
            # peakErrorChars（周期内各场 wrongNum 原值的最大值，取整 1 位小数）。
            # Phase 91 演进：趋势项键集自 ADR-329 起恰三十三项，新增逐周期
            # avgCorrections（周期内各场 correctionCount 原值的均值，取整 1 位小数）。
            # Phase 92 演进：趋势项键集自 ADR-331 起恰三十四项，新增逐周期
            # peakCorrections（周期内各场 correctionCount 原值的最大值，取整 1 位小数）。
            # Phase 93 演进：趋势项键集自 ADR-333 起恰三十五项，新增逐周期
            # avgBackspaces（周期内各场 backspaceCount 原值的均值，取整 1 位小数）。
            # Phase 94 演进：趋势项键集自 ADR-335 起恰三十六项，新增逐周期
            # peakBackspaces（周期内各场 backspaceCount 原值的最大值，取整 1 位小数）。
            # Phase 95 演进：趋势项键集自 ADR-337 起恰三十七项，新增逐周期
            # avgBiaoDings（周期内各场 biaoDingCount 原值的均值，取整 1 位小数）。
            # Phase 96 演进：趋势项键集自 ADR-339 起恰三十八项，新增逐周期
            # peakBiaoDings（周期内各场 biaoDingCount 原值的最大值，取整 1 位小数）。
            # Phase 97 演进：趋势项键集自 ADR-341 起恰三十九项，新增逐周期
            # avgTime（周期内各场 time 原值的均值，取整 1 位小数）。
            # Phase 98 演进：趋势项键集自 ADR-343 起恰四十项，新增逐周期
            # peakTime（周期内各场 time 原值的最大值，取整 1 位小数）。
            # Phase 99 演进：趋势项键集自 ADR-345 起恰四十一项，新增逐周期
            # avgChars（周期内各场 charNum 原值的均值，取整 1 位小数）。
            # Phase 100 演进：趋势项键集自 ADR-347 起恰四十二项，新增逐周期
            # peakChars（周期内各场 charNum 原值的最大值，取整 1 位小数）。
            # Phase 101 演进：趋势项键集自 ADR-349 起恰四十三项，新增逐周期
            # avgCorrectChars（周期内各场正确字数原值的均值，取整 1 位小数）。
            # Phase 102 演进：趋势项键集自 ADR-351 起恰四十四项，新增逐周期
            # peakCorrectChars（周期内各场正确字数原值的最大值，取整 1 位小数）。
            # Phase 103 演进：趋势项键集自 ADR-353 起恰四十五项，新增逐周期
            # avgKeyStrokeCount（周期内各场击键总数原值的均值，取整 1 位小数）。
            # Phase 104 演进：趋势项键集自 ADR-355 起恰四十六项，新增逐周期
            # peakKeyStrokeCount（周期内各场击键总数原值的最大值，取整 1 位小数）。
            # Phase 105 演进：趋势项键集自 ADR-357 起恰四十七项，新增逐周期
            # totalKeyStrokeCount（周期内各场 keyStrokeCount 原值之和，取整 1 位小数）。
            # Phase 127 演进：趋势项键集自 ADR-401 起恰四十八项，新增逐周期
            # avgSlowestCharTime（周期内各场 slowestCharTime 原值的均值，取整 1 位小数）。
            # Phase 131 演进：趋势项键集自 ADR-409 起恰四十九项，新增逐周期
            # avgLongestCorrectStreak（周期内各场 longestCorrectStreak 原值的均值，取整 1 位小数）。
            # Phase 132 演进：趋势项键集自 ADR-411 起恰五十项，新增逐周期
            # avgLongestWrongStreak（周期内各场 longestWrongStreak 原值的均值，取整 1 位小数）。
            # Phase 133 演进：趋势项键集自 ADR-413 起恰五十一项，新增逐周期
            # peakLongestCorrectStreak（周期内各场 longestCorrectStreak 原值的最大值，取整 1 位小数）。
            assert all(
                set(item)
                == {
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
                for item in trend
            )

    def test_sessions_counts_records_per_period(self) -> None:
        # 同日两场、隔日一场：逐周期场次为落入该周期的记录条数，
        # 不是字数 / 总耗时反推（两场 50 + 50 字与一场 100 字
        # 字数相同，场次 2 与 1 不同）。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 50,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 50,
                    "time": 125.0,
                    "wrongNum": 0,
                    "speed": 120.0,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 225.0,
                    "wrongNum": 0,
                    "speed": 90.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["chars"] == 100
        assert trend[-1]["sessions"] == 2
        assert isinstance(trend[-1]["sessions"], int)
        assert trend[-2]["chars"] == 100
        assert trend[-2]["sessions"] == 1

    def test_sessions_zero_when_no_records(self) -> None:
        gateway = self._gateway([])
        trend = gateway.get_trend("day")
        assert all(item["sessions"] == 0 for item in trend)
        assert all(item["chars"] == 0 for item in trend)

    def test_sessions_counts_zero_char_records(self) -> None:
        # 字数为 0 的记录仍是一场：场次只计条数，不看字数。
        gateway = self._gateway(
            [
                {"date": "2026-07-09 10:00:00", "charNum": 0, "time": 60.0},
                {"date": "2026-07-09 11:00:00", "charNum": 0, "time": 60.0},
                {"date": "2026-07-09 12:00:00", "charNum": 0, "time": 60.0},
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["chars"] == 0
        assert trend[-1]["sessions"] == 3

    def test_sessions_ignores_records_without_valid_date(self) -> None:
        # 日期无法解析的记录不落入任何周期：与字数 / 耗时等聚合
        # 口径一致，不计入场次。
        gateway = self._gateway(
            [
                {"date": "2026-07-09 10:00:00", "charNum": 10, "time": 60.0},
                {"date": "bad", "charNum": 99, "time": 60.0},
                {"date": "", "charNum": 99, "time": 60.0},
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["chars"] == 10
        assert trend[-1]["sessions"] == 1

    def test_same_chars_same_time_different_sessions_differs(self) -> None:
        # 鉴别例：两天字数同为 100、耗时同为 300 秒，场次 1 与 3，
        # sessions 一短一长，字数与耗时两柱同高。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 300.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 40,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 30,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 30,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 100
        assert trend[-2]["timeSeconds"] == trend[-1]["timeSeconds"] == 300.0
        assert trend[-2]["sessions"] == 1
        assert trend[-1]["sessions"] == 3


class TestTrendChartSessionsMetricToggle:
    def test_metric_selector_has_seven_items_and_defaults_to_chars(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        assert 'SegmentedItem { text: qsTr("字数") }' in code
        assert 'SegmentedItem { text: qsTr("耗时") }' in code
        assert 'SegmentedItem { text: qsTr("错误字") }' in code
        assert 'SegmentedItem { text: qsTr("正确字") }' in code
        assert 'SegmentedItem { text: qsTr("正确率") }' in code
        assert 'SegmentedItem { text: qsTr("速度") }' in code
        assert 'SegmentedItem { text: qsTr("场次") }' in code
        # 指标切换是纯展示切换，不调桥接、不改范围。
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_sessions_axis_values_and_label_branch_on_metric(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxSessions" in code
        assert "Number(displayData[i].sessions)" in code
        assert "property real axisMax: metricIndex === 0" in code
        # 场次轴上限走自己的 max(5, ceil(max * 1.15))，与错误字 /
        # 正确字同款轴底 5（计数，无 100 上限）。
        assert "Math.max(5, Math.ceil(maxSessions * 1.15))" in code
        # 场次刻度为整数 "%d"，与字数、错误字与正确字同款；耗时、
        # 正确率与速度仍为一位小数。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code
        assert (
            "                            : trendChart.metricIndex === 5\n"
            '                            ? qsTr("速度")\n'
            "                            : trendChart.metricIndex === 6\n"
            '                            ? qsTr("场次")\n'
            "                            : trendChart.metricIndex === 7\n"
            '                            ? qsTr("最高速度")\n'
            "                            : trendChart.metricIndex === 8\n"
            '                            ? qsTr("键准")\n'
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
        # 场次分支读逐周期 sessions 原值，缺失以 0 兜底。
        assert "values.push(item && item.sessions ? Number(item.sessions) : 0)" in code
        # 场次系列用主色（计数，不另设专色），错误字仍用警示色，
        # 正确字仍用成功色；场次是三条链（轴上限 / 绘图值 / 柱标签）
        # 的末位 else 分支，不另设 metricIndex === 6 显式分支。
        assert "systemSuccessColor" in code
        assert "systemCriticalColor" in code

    def test_other_six_branches_unchanged(self) -> None:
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
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "暂无趋势数据" in code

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

    def test_architecture_mentions_phase61(self) -> None:
        arch = _read(ARCH)
        assert "Phase 61-part1" in arch
        assert "ADR-269" in arch
