"""Phase 54 完成宣告收口门禁（见 ADR-256）。

审计 Phase 54 的既定范围是否全部落地：part1（ADR-255：个人中心
趋势图正确字数系列——历史记录自带单场字数 charNum 与错误字数
wrongNum（均经 _normalize_record 以 _safe_int 归一），统计卡片
（Phase 50）已下发总耗时、最近成绩表（Phase 51）已补单场耗时列、
趋势图（Phase 52）已下发逐周期总耗时、（Phase 53）已下发逐周期
错误字数，但个人中心趋势图仍没有正确字数指标：同字数同耗时、
正确量不同的两天在趋势图上看不出差别。本轮：
TypingHistoryGateway 趋势四粒度（小时 / 天 / 周 / 月）逐周期新增
correctChars（已归一的逐周期字数减错误字数，下限钳制为 0，
防脏数据 wrongNum 大于 charNum；int，不由字数或平均速度反推，
与 Phase 35 正确字数折线图同款派生口径），趋势项键集恰六项；
ProfileTrendChart 指标切换补第四项“正确字”（字数 / 耗时 /
错误字 / 正确字，缺省字数），同一柱状图按指标切换绘图值、轴上限
（正确字轴底 5、刻度取整）与柱色（正确字系列用成功色
systemSuccessColor，与 Phase 35 正确字数折线图同款）；范围切换、
横轴标签、无数据占位均不动；Bridge / 快照 / 页面零改动；
Phase 52/53 收口断言同步演进）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 54 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 54 的 ADR 是连续的——255（part1），本收口为 256。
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
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase54_part1_profile_trend_correct_chars.py"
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


class TestPhase54Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(255)
        assert "趋势图" in part1
        assert "correctChars" in part1
        assert "_safe_int" in part1
        closure = _read_adr(256)
        assert "完成" in closure
        assert "趋势图" in closure
        assert "correctChars" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 54-part1 测试文件必须仍在"

    def test_architecture_declares_phase54_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 54 已收口完成" in arch
        assert "ADR-256" in arch


class TestTrendCorrectCarrierInvariants:
    def _gateway(self, records):
        return TypingHistoryGateway(
            InMemoryTypingHistoryStore(records),
            today_provider=lambda: date(2026, 7, 9),
        )

    def test_same_chars_and_time_different_correct_distinguished(self) -> None:
        # 鉴别例：字数与耗时同为 100 字 / 300 秒的两天，正确字数
        # 99 与 75 在 correctChars 上一长一短，趋势图正确字指标下
        # 不再同高。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 100,
                    "time": 300.0,
                    "wrongNum": 1,
                },
                {
                    "date": "2026-07-08 10:00:00",
                    "charNum": 100,
                    "time": 300.0,
                    "wrongNum": 25,
                },
            ]
        )
        trend = gateway.get_trend("day")
        today, yesterday = trend[-1], trend[-2]
        assert today["chars"] == yesterday["chars"] == 100
        assert today["timeSeconds"] == yesterday["timeSeconds"] == 300.0
        assert today["errorChars"] == 1
        assert yesterday["errorChars"] == 25
        assert today["correctChars"] == 99
        assert yesterday["correctChars"] == 75
        assert isinstance(today["correctChars"], int)
        assert isinstance(yesterday["correctChars"], int)

    def test_correct_chars_never_negative_on_dirty_data(self) -> None:
        # 脏数据：wrongNum 大于 charNum 时 correctChars 钳制为 0。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 5,
                    "time": 100.0,
                    "wrongNum": 9,
                },
            ]
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["chars"] == 5
        assert trend[-1]["errorChars"] == 9
        assert trend[-1]["correctChars"] == 0

    def test_trend_item_key_set_exactly_nine(self) -> None:
        # Phase 55 演进：趋势项键集自 ADR-257 起恰七项，新增逐周期
        # Phase 56 演进：趋势项键集自 ADR-259 起恰八项，新增逐周期
        # speed（各场 speed 原值的均值，取整 1 位小数）。
        # accuracy（正确字数 / 字数 × 100，取整 1 位小数）。
        gateway = self._gateway(
            [
                {
                    "date": "2026-07-09 10:00:00",
                    "charNum": 10,
                    "time": 120.0,
                    "wrongNum": 2,
                }
            ]
        )
        for period in ("hour", "day", "week", "month"):
            trend = gateway.get_trend(period)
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

    def test_trend_correct_is_derived_from_normalized_aggregates(self) -> None:
        code = _read(GATEWAY)
        # correctChars 由已归一的逐周期 chars 减 errorChars 派生，
        # 四粒度各一处，下限钳制为 0。
        assert code.count("correctChars") >= 4
        assert "max(" in code
        # _normalize_record 归一 charNum / wrongNum 时用同一守卫。
        assert code.count('_safe_int(record.get("charNum"))') == 1
        assert code.count('_safe_int(record.get("wrongNum"))') == 1


class TestTrendChartCorrectMetricToggle:
    def test_metric_selector_has_four_items_and_defaults_to_chars(self) -> None:
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        assert "currentIndex: 0" in code
        assert 'SegmentedItem { text: qsTr("字数") }' in code
        assert 'SegmentedItem { text: qsTr("耗时") }' in code
        assert 'SegmentedItem { text: qsTr("错误字") }' in code
        assert 'SegmentedItem { text: qsTr("正确字") }' in code
        assert "property int metricIndex: trendMetricSelector.currentIndex" in code
        # 指标切换在范围切换之前：头部先指标、后范围。
        assert code.index("id: trendMetricSelector") < code.index(
            "id: trendRangeSelector"
        )

    def test_correct_axis_floor_five_and_integer_ticks(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxCorrectChars" in code
        assert "Number(displayData[i].correctChars)" in code
        # 正确字轴上限走自己的 max(5, ceil(max * 1.15))，与 Phase 35
        # 正确字数折线图同款轴底 5、刻度取整、无 100 上限。
        assert "Math.max(5, Math.ceil(maxCorrectChars * 1.15))" in code
        # Phase 55 演进：刻度格式自 ADR-257 起耗时与正确率刻度一位小数，字数、错误字与正确字均为整数 "%d"。
        assert (
            # Phase 56 演进：刻度格式自 ADR-259 起耗时、正确率与速度刻度一位小数，字数、错误字与正确字均为整数 "%d"。
            'property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"'
            in code
        )
        assert "labelFormat: trendChart.axisLabelFormat" in code
        assert (
            # Phase 56 演进：柱标签自 ADR-259 起为六分支嵌套三元式，末位为速度。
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
        # 正确字分支读逐周期 correctChars 原值，缺失以 0 兜底。
        assert (
            "values.push(item && item.correctChars ? Number(item.correctChars) : 0)"
            in code
        )

    def test_correct_bars_use_success_color(self) -> None:
        code = _code(_read(TREND))
        assert "trendChart.metricIndex === 3" in code
        assert "Theme.currentTheme.colors.systemSuccessColor" in code
        # 字数 / 耗时仍用主色，错误字仍用警示色，正确字才用成功色。
        assert code.count("systemSuccessColor") == 2  # 柱色 + 边框色
        assert code.count("systemCriticalColor") == 2  # 柱色 + 边框色

    def test_chars_time_and_error_branches_unchanged(self) -> None:
        code = _code(_read(TREND))
        assert "property real maxChars" in code
        assert "Math.ceil(maxChars * 1.15)" in code
        assert "property real maxTimeSeconds" in code
        assert "Number(displayData[i].timeSeconds)" in code
        assert "Math.ceil(maxTimeSeconds * 1.15)" in code
        assert "property real maxErrorChars" in code
        assert "Math.max(5, Math.ceil(maxErrorChars * 1.15))" in code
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
    def test_stats_cards_total_time_card_still_present(self) -> None:
        # Phase 50 的第七张总耗时卡片原样不动：趋势图只加指标切换，不动卡片。
        code = _read(CARDS)
        assert "总耗时" in code

    def test_recent_results_time_column_still_present(self) -> None:
        # Phase 51 的最近成绩表耗时列原样不动：趋势图只加指标切换，不动该表。
        code = _read(RECENT)
        assert 'text: qsTr("耗时")' in code

    def test_settings_daily_trend_total_ms_and_error_rate_still_present(self) -> None:
        # Phase 38 的设置页按日趋势总耗时分图与错误率分图原样不动：
        # 本轮只补个人中心趋势图，不碰设置页；正确字数（绝对量）
        # 与正确率（相对量）分属两处展示面，不互相替代。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField: "error_rate"' in code

    def test_single_char_correct_count_chart_untouched(self) -> None:
        # Phase 35 的单字轨迹正确字数折线图只被本轮复用轴规则与
        # 派生口径，组件本身一行不动：仍用成功色画正确字数单线。
        assert CORRECT_COUNT_CHART.exists()
        code = _read(CORRECT_COUNT_CHART)
        assert "systemSuccessColor" in code

    def test_single_char_error_count_chart_untouched(self) -> None:
        # Phase 34 的单字轨迹错误字数折线图原样不动：仍用警示色
        # 画错误字数单线。
        assert ERROR_COUNT_CHART.exists()
        code = _read(ERROR_COUNT_CHART)
        assert "systemCriticalColor" in code

    def test_trend_chart_does_not_touch_other_components_or_export(self) -> None:
        code = _code(_read(TREND))
        assert "ProfileRecentResults {" not in code
        assert "ProfileStatsCards {" not in code
        assert "export" not in code.lower()
