"""Phase 56 完成宣告收口门禁（见 ADR-260）。

审计 Phase 56 的既定范围是否全部落地：part1（ADR-259：个人中心
趋势图速度系列——历史记录自带单场速度 speed（字/分，经
_normalize_record 以 _safe_float 归一），统计卡片（Phase 50）已下发
平均 / 最高速度、最近成绩表（Phase 51）已补齐单场速度列、趋势图
（Phase 52）已下发逐周期总耗时、（Phase 53）已下发逐周期错误字数、
（Phase 54）已下发逐周期正确字数、（Phase 55）已下发逐周期正确率，
但个人中心趋势图仍没有速度指标：同字数同耗时不同速度的两天在趋势
图上看不出差别（例如两天各打 100 字、耗时各 300 秒，一天平均
60 字/分、一天 180 字/分，字数与耗时两柱同高，速度仍需心算）。
本轮：TypingHistoryGateway 趋势四粒度（小时 / 天 / 周 / 月）逐周期
新增 speed（周期内各场 speed 原值的均值，取整 1 位小数；无有效速度
的周期为 0.0，不由字数或总耗时反推，与 get_summary() 的
average_speed 同口径，仅取整位数不同：摘要 2 位、趋势 1 位），趋势
项键集恰八项；ProfileTrendChart 指标切换补第六项“速度”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度，缺省字数），同一柱状图按
指标切换绘图值、轴上限（速度轴底 10、无 100 上限）与刻度格式
（一位小数）与柱色（速度系列用主色 primaryColor，速率量纲，不另设
专色）；范围切换、横轴标签、无数据占位均不动；Bridge / 快照 /
页面零改动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 56 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 56 的 ADR 是连续的——259（part1），本收口为 260。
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
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
AVG_TIME_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryMetricChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
ERROR_RATE_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryChart.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase56_part1_profile_trend_speed.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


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


class TestPhase56Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(259)
        assert "趋势图" in part1
        assert "speed" in part1
        assert "_mean_speed" in part1
        closure = _read_adr(260)
        assert "完成" in closure
        assert "趋势图" in closure
        assert "speed" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 56-part1 测试文件必须仍在"

    def test_architecture_declares_phase56_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 56 已收口完成" in arch
        assert "ADR-260" in arch


class TestTrendSpeedCarrierInvariants:
    def _gateway(self, records):
        return TypingHistoryGateway(
            InMemoryTypingHistoryStore(records),
            today_provider=lambda: date(2026, 7, 9),
        )

    def test_same_chars_same_time_different_speed_distinguished(self) -> None:
        # 鉴别例：字数同为 100、耗时同为 300 秒的两天，一天 60 字/分、
        # 一天 180 字/分，speed 一短一长，趋势图速度指标下不再同高。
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
                    "charNum": 100,
                    "time": 300.0,
                    "wrongNum": 0,
                    "speed": 180.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        today, yesterday = trend[-1], trend[-2]
        assert today["chars"] == yesterday["chars"] == 100
        assert today["timeSeconds"] == yesterday["timeSeconds"] == 300.0
        assert yesterday["speed"] == 60.0
        assert today["speed"] == 180.0
        assert isinstance(today["speed"], float)
        assert isinstance(yesterday["speed"], float)

    def test_speed_is_mean_not_derived_from_chars_and_time(self) -> None:
        # 同日两场 60.0 与 120.0 字/分 → 逐周期速度为均值 90.0，
        # 不是字数 / 总耗时反推（100 字 / 225 秒 × 60 ≈ 26.7）。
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
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["chars"] == 100
        assert trend[-1]["timeSeconds"] == 225.0
        assert trend[-1]["speed"] == 90.0

    def test_speed_rounds_to_one_decimal(self) -> None:
        # (100.0 + 100.0 + 101.0) / 3 = 100.333… → 100.3，不是 100.33。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 100.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 100.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 10,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 101.0,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["speed"] == 100.3

    def test_speed_zero_when_no_valid_speeds(self) -> None:
        gateway = self._gateway([])
        trend = gateway.get_trend("day")
        assert all(item["speed"] == 0.0 for item in trend)
        assert all(item["chars"] == 0 for item in trend)

    def test_speed_ignores_missing_invalid_negative(self) -> None:
        # 仅 60.0 一场有效：缺失 / 非法 / 负值 speed 不计入均值分母。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": 60.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "wrongNum": 0,
                },  # 缺失 speed
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": "bad",
                },  # 非法 speed
                {
                    "date": "2026-07-09 13:00:00",
                    "charNum": 10,
                    "time": 60.0,
                    "wrongNum": 0,
                    "speed": -5.0,
                },  # 负值 speed
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["chars"] == 40
        assert trend[-1]["speed"] == 60.0

    def test_trend_item_key_set_exactly_nine(self) -> None:
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 120.0,
                    "wrongNum": 2,
                    "speed": 60.0,
                }
            ]
        )
        for period in ("hour", "day", "week", "month"):
            trend = gateway.get_trend(period)
            # 趋势项键集自 ADR-259 起恰八项，含逐周期 speed
            # （各场 speed 原值的均值，取整 1 位小数）。
            # Phase 61 演进：趋势项键集自 ADR-269 起恰九项，新增逐周期
            # sessions（落入该周期的记录条数）。
            # Phase 62 演进：趋势项键集自 ADR-271 起恰十项，新增逐周期
            # maxSpeed（周期内各场 speed 原值的最大值，取整 1 位小数）。
            # Phase 64 演进：趋势项键集自 ADR-275 起恰十二项，新增逐周期
            # peakSpeed（周期内各场 peakSpeed 原值的最大值，取整 1 位小数）。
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

    def test_speed_is_derived_from_mean_speed_guard(self) -> None:
        code = _read(GATEWAY)
        # speed 由 _mean_speed 静态守卫派生，四粒度各一处调用；
        # 守卫：无有效速度的周期为 0.0，取整 1 位小数。
        assert code.count("self._mean_speed(") == 4
        assert "def _mean_speed(speeds: list[float]) -> float:" in code
        assert "if not speeds:" in code
        assert "round(sum(speeds) / len(speeds), 1)" in code
        # _normalize_record 归一 speed 时用同一守卫。
        assert code.count('_safe_float(record.get("speed"))') == 1

    def test_speed_matches_summary_average_speed_caliber(self) -> None:
        # 趋势 speed 与摘要 average_speed 同口径（各场 speed 原值均值），
        # 仅取整位数不同：摘要 2 位、趋势 1 位。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 100.0,
                },
                {
                    "date": "2026-07-09 11:00:00",
                    "charNum": 10,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 100.0,
                },
                {
                    "date": "2026-07-09 12:00:00",
                    "charNum": 10,
                    "time": 100.0,
                    "wrongNum": 0,
                    "speed": 101.0,
                },
            ]
        )
        summary = gateway.get_summary()
        trend = gateway.get_trend("day")
        assert summary["average_speed"] == 100.33
        assert trend[-1]["speed"] == 100.3
        assert trend[-1]["speed"] == round(summary["average_speed"], 1)


class TestTrendChartSpeedMetricToggle:
    def test_metric_selector_has_six_items_and_defaults_to_chars(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        assert 'SegmentedItem { text: qsTr("字数") }' in code
        assert 'SegmentedItem { text: qsTr("耗时") }' in code
        assert 'SegmentedItem { text: qsTr("错误字") }' in code
        assert 'SegmentedItem { text: qsTr("正确字") }' in code
        assert 'SegmentedItem { text: qsTr("正确率") }' in code
        assert 'SegmentedItem { text: qsTr("速度") }' in code
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code
        # 指标切换在范围切换之前：头部先指标、后范围。
        assert code.index("id: trendMetricSelector") < code.index(
            "id: trendRangeSelector"
        )

    def test_speed_axis_floor_10_and_one_decimal_ticks(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxSpeed" in code
        assert "Number(displayData[i].speed)" in code
        # 速度轴上限走自己的 max(10, ceil(max * 1.15))，与字数 / 耗时
        # 同款轴底 10（字/分量纲，无 100 上限），不共轴、不双轴。
        assert "Math.max(10, Math.ceil(maxSpeed * 1.15))" in code
        # 耗时刻度、正确率刻度与速度刻度一位小数，字数、错误字与正确字
        # 均为整数 "%d"。
        assert (
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code
        assert (
            "                            : trendChart.metricIndex === 4\n"
            '                            ? qsTr("正确率")\n'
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
        # 速度分支读逐周期 speed 原值，缺失以 0 兜底。
        assert "values.push(item && item.speed ? Number(item.speed) : 0)" in code

    def test_speed_bars_use_primary_color(self) -> None:
        code = _code(_read(TREND))
        # 速度分支以 metricIndex === 5 标识（轴刻度格式分支），
        # 柱色三元以“非错误字、非正确字即主色”兜底速度。
        assert "metricIndex === 5" in code
        # 速度系列用主色（柱色 + 边框色，恰两处）；错误字仍用警示色
        # （恰两处），正确字仍用成功色（恰两处），字数 / 耗时 /
        # 正确率仍用主色。
        assert code.count("primaryColor") == 2  # 柱色 + 边框色
        assert code.count("systemSuccessColor") == 2  # 柱色 + 边框色
        assert code.count("systemCriticalColor") == 2  # 柱色 + 边框色

    def test_other_metric_branches_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxChars" in code
        assert "Math.ceil(maxChars * 1.15)" in code
        assert "property real maxTimeSeconds" in code
        assert "Number(displayData[i].timeSeconds)" in code
        assert "Math.ceil(maxTimeSeconds * 1.15)" in code
        assert "property real maxErrorChars" in code
        assert "Math.max(5, Math.ceil(maxErrorChars * 1.15))" in code
        assert "property real maxCorrectChars" in code
        assert "Math.max(5, Math.ceil(maxCorrectChars * 1.15))" in code
        assert "property real maxAccuracy" in code
        assert "Math.min(100, Math.max(5, Math.ceil(maxAccuracy * 1.15)))" in code
        assert "id: trendRangeSelector" in code
        assert "currentIndex: 1" in code
        assert '["hour", "day", "week", "month"][currentIndex]' in code
        assert "appBridge.setTrendRange(range)" in code
        assert "function formatAxisLabel(item, index)" in code
        assert "displayData.length > 30 ? 0.45 : 0.72" in code
        assert "Layout.preferredHeight: 180" in code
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


class TestNeighbouringSurfacesUntouched:
    def test_stats_cards_speed_cards_still_present(self) -> None:
        # Phase 50 的平均 / 最高速度卡片与第七张总耗时卡片原样不动：
        # 趋势图只加指标切换，不动卡片。
        code = _read(CARDS)
        assert "平均速度" in code
        assert "最高速度" in code
        assert "总耗时" in code

    def test_recent_results_speed_and_time_columns_still_present(self) -> None:
        # Phase 51 的最近成绩表速度列与耗时列原样不动：趋势图只加
        # 指标切换，不动该表。
        code = _read(RECENT)
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("耗时")' in code

    def test_settings_daily_trend_total_ms_and_avg_ms_still_present(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图与平均耗时分图原样不动：
        # 本轮只收口个人中心趋势图，不碰设置页；逐周期 speed（字/分）
        # 与按日平均耗时（ms）分属两处展示面，不互相替代。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code

    def test_single_char_avg_time_chart_untouched(self) -> None:
        # Phase 31 的单字轨迹平均耗时折线图只被 part1 复用为量纲分图
        # 先例，组件本身一行不动：仍以 metricField "avgMs" 画平均耗时
        # 单线（主色），与击键数分支共用同一通用组件。
        assert AVG_TIME_CHART.exists()
        code = _read(AVG_TIME_CHART)
        assert 'property string metricField: "avgMs"' in code
        assert 'qsTr("平均耗时")' in code

    def test_single_char_correct_count_chart_untouched(self) -> None:
        # Phase 35 的单字轨迹正确字数折线图原样不动：仍用成功色画
        # 正确字数单线。
        assert CORRECT_COUNT_CHART.exists()
        code = _read(CORRECT_COUNT_CHART)
        assert "systemSuccessColor" in code

    def test_single_char_error_rate_chart_untouched(self) -> None:
        # Phase 30 的单字轨迹错误率折线图原样不动：仍只读逐日 errorRate。
        assert ERROR_RATE_CHART.exists()
        code = _read(ERROR_RATE_CHART)
        assert "errorRate" in code

    def test_trend_chart_does_not_touch_other_components_or_export(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileRecentResults {" not in code
        assert "ProfileStatsCards {" not in code
        assert "export" not in code.lower()
