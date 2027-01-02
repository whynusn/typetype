"""Phase 62 完成宣告收口门禁（见 ADR-272）。

审计 Phase 62 的既定范围是否全部落地：part1（ADR-271：个人中心
趋势图最高速度系列——统计卡片已在 Phase 50-part1 下发平均速度，
统计卡片亦有最高速度（get_summary() 的 max_speed——各场 speed
原值的最大值），个人中心趋势图已在 Phase 52-part1 下发逐周期总耗时、
在 Phase 53-part1 下发逐周期错误字数、在 Phase 54-part1 下发逐周期
正确字数、在 Phase 55-part1 下发逐周期正确率、在 Phase 56-part1
下发逐周期速度、在 Phase 61-part1 下发逐周期场次，但趋势图仍没有
最高速度指标：同字数同平均速度不同峰值的两天在趋势图上看不出差别
（例如两天各打 100 字、平均速度同为 90 字/分，一天两场 60 与 120、
一天一场 90，平均速度两柱同高，峰值仍需心算）。本轮：网关趋势四粒度
逐周期新增 maxSpeed——周期内各场 speed 原值的最大值，取整 1 位小数；
无有效速度的周期为 0.0，不由字数或总耗时反推，与 get_summary() 的
max_speed 同口径（摘要最高速度即全部记录 speed 的最大值）；趋势项键集
自此恰为 {date, period, chars, timeSeconds, errorChars, correctChars,
accuracy, speed, maxSpeed, sessions} 十项；ProfileTrendChart 指标切换
补第八项“最高速度”（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 /
场次 / 最高速度，缺省字数，纯展示切换、不调桥接）→ 同一柱状图按指标
切换：绘图值（最高速度读逐周期 maxSpeed 原值，缺失以 0 兜底）、轴上限
（最高速度走自己的 max(10, ceil(max × 1.15))，与速度同款轴底 10、
刻度一位小数，无 100 上限，不共轴、不双轴）、刻度格式（最高速度刻度
为一位小数 "%.1f"，与耗时、正确率与速度同款；字数、错误字、正确字与
场次仍为整数 "%d"）、柱标签（字数 / 耗时 / 错误字 / 正确字 / 正确率 /
速度 / 场次 / 最高速度）与柱色（最高速度系列用主色 primaryColor——
速率量纲，不另设专色；错误字仍用警示色，正确字仍用成功色，字数 /
耗时 / 正确率 / 速度 / 场次仍用主色）。既有行为不动：范围切换四项与
缺省按天、横轴标签 formatAxisLabel 按 period 分支、柱宽按条数分档
（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、
快照下发链路（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面
零改动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 62 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 62 的 ADR 是连续的——271（part1），本收口为 272。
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
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
PART1_TEST = REPO_ROOT / "tests/test_phase62_part1_profile_trend_max_speed.py"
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
TREND_KEYS = {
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


class TestPhase62Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(271)
        assert "最高速度" in part1
        assert "maxSpeed" in part1
        assert "Phase 62-part1" in part1
        closure = _read_adr(272)
        assert "完成" in closure
        assert "最高速度" in closure
        assert "maxSpeed" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 62-part1 测试文件必须仍在"

    def test_architecture_declares_phase62_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 62 已收口完成" in arch
        assert "ADR-272" in arch


class TestGatewayTrendMaxSpeedCaliber:
    def _gateway(self, records):
        return TypingHistoryGateway(
            InMemoryTypingHistoryStore(records),
            today_provider=lambda: date(2026, 7, 9),
        )

    def test_same_chars_same_avg_speed_different_max_speed_differs(self) -> None:
        # 鉴别例：两天各打 100 字、平均速度同为 90 字/分，一天两场
        # 60 与 120、一天一场 90——平均速度两柱同高时最高速度 120
        # 与 90 不再同高。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 50,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-08 11:00:00",
                    "charNum": 50,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 120.0,
                },
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 200.0,
                    "wrongNum": 0,
                    "speed": 90.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-2]["chars"] == trend[-1]["chars"] == 100
        assert trend[-2]["speed"] == trend[-1]["speed"] == 90.0
        assert trend[-2]["maxSpeed"] == 120.0
        assert trend[-1]["maxSpeed"] == 90.0

    def test_max_over_periods_matches_summary_max_speed_in_window(self) -> None:
        # 逐周期最高速度的最大值（同一窗口内）与摘要 max_speed 同口径：
        # 三场全在天粒度 30 天窗口内，摘要 120.0，趋势逐日 maxSpeed
        # 的最大值亦为 120.0（本例速度均为整数，摘要 2 位与趋势 1 位
        # 取整无差）。
        gateway = self._gateway(
            [
                {"date": "2026-07-08 10:00:00", "charNum": 50, "speed": 60.0},
                {"date": "2026-07-08 11:00:00", "charNum": 50, "speed": 120.0},
                {"date": "2026-07-09 10:00:00", "charNum": 100, "speed": 90.0},
            ]
        )
        assert gateway.get_summary()["max_speed"] == 120.0
        trend = gateway.get_trend("day")
        assert max(item["maxSpeed"] for item in trend) == 120.0
        assert trend[-2]["maxSpeed"] == 120.0
        assert trend[-1]["maxSpeed"] == 90.0

    def test_max_speed_is_not_peak_speed(self) -> None:
        # 最高速度取各场 speed 原值的最大值，不是记录 peakSpeed
        # （场内峰值）的最大值：两场 peakSpeed 各 300 与 500，
        # speed 各 60 与 80，maxSpeed 为 80.0。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "speed": 60.0,
                    "peakSpeed": 300.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "speed": 80.0,
                    "peakSpeed": 500.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["maxSpeed"] == 80.0
        assert trend[-1]["speed"] == 70.0

    def test_trend_key_set_exactly_ten_items_all_granularities(self) -> None:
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
            assert all(set(item) == TREND_KEYS for item in trend)


class TestTrendChartMaxSpeedMetric:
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
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code

    def test_max_speed_axis_max_and_tick_format(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxMaxSpeed" in code
        assert "Math.max(10, Math.ceil(maxMaxSpeed * 1.15))" in code
        # 最高速度刻度为一位小数 "%.1f"：耗时 / 正确率 / 速度亦然，
        # 字数、错误字、正确字与场次仍为整数 "%d"。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "Number(displayData[i].maxSpeed)" in code
        assert "values.push(item && item.maxSpeed ? Number(item.maxSpeed) : 0)" in code

    def test_max_speed_bar_label_last_and_primary_color(self) -> None:
        code = _code(_read(TREND))
        # Phase 75 演进：柱标签链末位为总标顶次数；总退格次数自 ADR-297 起为
        # metricIndex === 14 显式分支，总修正次数为 metricIndex === 13 显式分支，总击键数为 metricIndex === 12 显式分支，平均正确率为 metricIndex === 11 显式分支，平均峰值速度为 metricIndex === 10 显式分支，峰值速度仍为 metricIndex === 9。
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
        # 柱色链只有错误字（2）警示色、正确字（3）成功色，其余
        # （含最高速度）均走主色 primaryColor。
        assert "color: trendChart.metricIndex === 2" in code
        assert "systemCriticalColor" in code
        assert "systemSuccessColor" in code
        color_block = code[code.index("color: trendChart.metricIndex === 2") :]
        assert "Theme.currentTheme.colors.primaryColor" in color_block[:400]

    def test_other_seven_branches_unchanged(self) -> None:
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


class TestNeighbouringSurfacesUntouched:
    def test_stats_cards_nine_cards_with_max_speed(self) -> None:
        # Phase 50 的统计卡片最高速度卡片原样不动；Phase 62 本轮不碰统计卡片。
        code = _code(_read(CARDS))
        assert 'qsTr("最高速度")' in code
        assert 'qsTr("总场次")' in code
        assert 'qsTr("总耗时")' in code
        assert 'qsTr("总错误字数")' in code
        assert 'qsTr("总正确字数")' in code
        assert code.index('qsTr("最高速度")') < code.index('qsTr("总场次")')
        assert "columns: width >= 760 ? 3 : 2" in code

    def test_recent_results_ten_columns_unchanged(self) -> None:
        # Phase 58 / 60 / 65 的最近成绩表十列原样不动：趋势图只补最高速度指标，
        # 不动最近成绩表（速度列为单场速度、峰值速度列为单场峰值速度，
        # 不设最高速度列）。
        code = _code(_read(RECENT))
        for label in [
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
        ]:
            assert f'text: qsTr("{label}")' in code
        assert "function _formatCorrectChars(charNum, wrongNum)" in code
        assert "function _formatErrorChars(count)" in code
        assert "function _formatPeakSpeed(value)" in code
        assert "function _formatAccuracy(charNum, wrongNum)" in code

    def test_settings_daily_trend_total_ms_still_present(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图原样不动。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code

    def test_single_char_count_charts_untouched(self) -> None:
        # Phase 34 / 35 的单字轨迹错误字数与正确字数折线图原样不动。
        assert ERROR_COUNT_CHART.exists()
        assert "systemCriticalColor" in _read(ERROR_COUNT_CHART)
        assert CORRECT_COUNT_CHART.exists()
        assert "systemSuccessColor" in _read(CORRECT_COUNT_CHART)

    def test_trend_chart_does_not_touch_other_components_or_export(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileStatsCards {" not in code
        assert "ProfileRecentResults {" not in code
        assert "export" not in code.lower()
