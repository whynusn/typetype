"""Phase 70 完成宣告收口门禁（见 ADR-288）。

审计 Phase 70 的既定范围是否全部落地：part1（ADR-287：个人中心
统计卡片平均峰值速度——历史记录自带单场峰值速度 `peakSpeed`（单场内
的峰值速度 `ctx.peaks.speed`，经 `_normalize_record` 以 `_safe_float`
归一：缺失 / 非法归一为 0.0，负值不钳制、由消费侧守卫），
`get_summary()` 已在 Phase 66-part1 下发最高峰值速度（各场
`peakSpeed` 原值的最大值，取整 1 位小数，见 ADR-279），趋势图已在
Phase 69-part1 下发逐周期 `avgPeakSpeed`（周期内各场峰值速度原值的
均值，取整 1 位小数，见 ADR-285），但个人中心统计卡片十一张（今日字数 /
总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 /
总错误字数 / 总正确字数 / 最高峰值速度 / 平均正确率）只看得到
最高峰值速度（各场 `peakSpeed` 原值的最大值），同最高峰值速度
不同各场峰值典型爆发水平的两库在个人中心看不出差别（例如两库
各场 `speed` 同为 60.0、最高峰值速度同为 200.0，一库两场峰值
100 与 200、一库一场峰值 200，最高峰值速度卡片同高，典型爆发
150.0 与 200.0 仍需进趋势图或逐场心算）。
本轮：`get_summary()` 新增 `average_peak_speed`（各场 `peakSpeed`
原值的均值，取整 1 位小数；缺失 / 非法 / 负值不计入，空库或无有效峰值
0.0，不由字数或总耗时反推，与逐周期 `avgPeakSpeed` 同款取均值口径，
见 ADR-285，仅聚合粒度不同）→ Bridge 新增
`typingHistoryAveragePeakSpeed` 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第十二张卡片“平均峰值速度”
（平均正确率之后、模型末位，数值 1 位小数、单位“字/分”，图标复用
字体索引已有的 `ic_fluent_arrow_trending_20_regular`，与最高峰值速度
卡片同款——峰值速度量纲，不另设专标）；既有十一卡顺序、取值与列数
判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 70 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 70 的 ADR 是连续的——287（part1），本收口为 288。
"""

import re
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
PART1_TEST = REPO_ROOT / "tests/test_phase70_part1_profile_average_peak_speed.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

SUMMARY_KEYS = [
    "total_sessions",
    "average_speed",
    "max_speed",
    "average_key_accuracy",
    "total_chars",
    "total_time_seconds",
    "total_error_chars",
    "total_correct_chars",
    "max_peak_speed",
    "average_accuracy",
    "average_peak_speed",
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


def _record(**fields):
    record = {"date": "2026-11-07 10:00:00", "charNum": 100}
    record.update(fields)
    return record


class TestPhase70Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(287)
        assert "平均峰值速度" in part1
        assert "average_peak_speed" in part1
        assert "Phase 70-part1" in part1
        closure = _read_adr(288)
        assert "完成" in closure
        assert "平均峰值速度" in closure
        assert "average_peak_speed" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 70-part1 测试文件必须仍在"

    def test_architecture_declares_phase70_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 70 已收口完成" in arch
        assert "ADR-288" in arch


class TestGatewayAveragePeakSpeedCaliber:
    def _gateway(self, records):
        return TypingHistoryGateway(InMemoryTypingHistoryStore(records))

    def test_same_max_peak_speed_different_average_peak_speed_differs(self) -> None:
        # 鉴别例：两库各场 speed 同为 60.0、最高峰值速度同为 200.0，
        # 一库两场峰值 100 与 200、一库一场峰值 200——最高峰值速度卡片
        # 同高，平均峰值速度 150.0 与 200.0 不再同高。
        low_avg = self._gateway(
            [
                _record(speed=60.0, peakSpeed=100.0),
                _record(speed=60.0, peakSpeed=200.0),
            ]
        ).get_summary()
        high_avg = self._gateway([_record(speed=60.0, peakSpeed=200.0)]).get_summary()
        assert low_avg["max_peak_speed"] == high_avg["max_peak_speed"] == 200.0
        assert low_avg["average_peak_speed"] == 150.0
        assert high_avg["average_peak_speed"] == 200.0

    def test_average_peak_speed_is_not_max_peak_speed(self) -> None:
        # 平均峰值速度是各场 peakSpeed 原值的均值，不是最大值：
        # 两场峰值 100 与 200，最高峰值速度 200.0、平均峰值速度 150.0。
        summary = self._gateway(
            [
                _record(speed=60.0, peakSpeed=100.0),
                _record(speed=60.0, peakSpeed=200.0),
            ]
        ).get_summary()
        assert summary["max_peak_speed"] == 200.0
        assert summary["average_peak_speed"] == 150.0

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = self._gateway([_record(speed=60.0, peakSpeed=100.0)]).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS

    def test_average_peak_speed_rounded_to_one_decimal(self) -> None:
        # 单场峰值 123.46，取整 1 位小数；摘要值是 float。
        summary = self._gateway([_record(speed=60.0, peakSpeed=123.46)]).get_summary()
        assert summary["average_peak_speed"] == 123.5
        assert isinstance(summary["average_peak_speed"], float)

    def test_missing_invalid_negative_fields_contribute_nothing(self) -> None:
        # 缺失 / 非法 / 负值不计入均值分母——与速度同款守卫；
        # 只有一条有效峰值 150.0，均值仍为 150.0。
        summary = self._gateway(
            [
                _record(speed=60.0, peakSpeed=150.0),
                _record(speed=60.0),
                _record(speed=60.0, peakSpeed="bad"),
                _record(speed=60.0, peakSpeed=-5),
                _record(speed=60.0, peakSpeed=None),
            ]
        ).get_summary()
        assert summary["average_peak_speed"] == 150.0

    def test_only_invalid_peak_speeds_report_zero(self) -> None:
        summary = self._gateway(
            [
                _record(speed=60.0, peakSpeed="bad"),
                _record(speed=60.0, peakSpeed=-5),
            ]
        ).get_summary()
        assert summary["average_peak_speed"] == 0.0
        assert summary["max_peak_speed"] == 0.0

    def test_average_peak_speed_not_derived_from_speed(self) -> None:
        # 平均峰值速度不由平均速度反推：单场 speed 200.0、peakSpeed
        # 100.0——摘要 average_speed 200.0，average_peak_speed 仍为 100.0。
        summary = self._gateway([_record(speed=200.0, peakSpeed=100.0)]).get_summary()
        assert summary["average_speed"] == 200.0
        assert summary["average_peak_speed"] == 100.0

    def test_empty_library_reports_zero_average_peak_speed(self) -> None:
        summary = self._gateway([]).get_summary()
        assert summary["average_peak_speed"] == 0.0
        assert summary["max_peak_speed"] == 0.0
        assert summary["average_speed"] == 0.0


class TestCardsAveragePeakSpeed:
    def test_twelve_cards_in_order_with_average_peak_speed_last(self) -> None:
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为今日字数 / 总字数 / 平均速度 / 最高速度 / "
            "平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数 / "
            "最高峰值速度 / 平均正确率 / 平均峰值速度，平均峰值速度末位"
        )
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        assert "columns: width >= 760 ? 3 : 2" in code

    def test_average_peak_speed_card_one_decimal_chars_per_minute(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("平均峰值速度"), value: typingHistoryAveragePeakSpeed.toFixed(1), unit: qsTr("字/分"), icon: "ic_fluent_arrow_trending_20_regular" }'
            in code
        )

    def test_bridge_snapshot_page_wiring_unchanged(self) -> None:
        bridge = _read(BRIDGE)
        assert "def typingHistoryAveragePeakSpeed(self) -> float:" in bridge
        assert '_typing_history_summary().get("average_peak_speed")' in bridge
        assert "self._typing_history_gateway.get_summary()" in bridge
        assert "Property(float, notify=typingHistorySummaryChanged)" in bridge
        snapshot = _read(SNAPSHOT)
        assert "property real typingHistoryAveragePeakSpeed: 0" in snapshot
        assert (
            "typingHistoryAveragePeakSpeed = appBridge.typingHistoryAveragePeakSpeed;"
            in snapshot
        )
        page = _read(PAGE)
        assert (
            "typingHistoryAveragePeakSpeed: profileSnapshot.typingHistoryAveragePeakSpeed"
            in page
        )
        # 平均峰值速度卡片不直绑桥接属性，取值仍走页面下发的快照。
        assert "appBridge.typingHistoryAveragePeakSpeed" not in _read(CARDS)

    def test_average_peak_speed_and_max_peak_speed_cards_use_distinct_properties(
        self,
    ) -> None:
        # 平均峰值速度与最高峰值速度两卡同为 1 位小数、“字/分”单位、同款
        # 图标，但取值属性不同：漂移时报红的是本轮收口测试，而不是
        # 悄悄把平均峰值速度画成最高峰值速度。
        code = _read(CARDS)
        assert "typingHistoryMaxPeakSpeed.toFixed(1)" in code
        assert "typingHistoryAveragePeakSpeed.toFixed(1)" in code
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均峰值速度")')

    def test_existing_eleven_cards_order_values_untouched(self) -> None:
        code = _read(CARDS)
        assert "typingHistoryAverageSpeed.toFixed(0)" in code
        assert "typingHistoryMaxSpeed.toFixed(0)" in code
        assert "typingHistoryAverageKeyAccuracy.toFixed(1)" in code
        assert "typingHistoryTotalErrorChars" in code
        assert "typingHistoryTotalCorrectChars" in code
        assert "typingHistoryMaxPeakSpeed.toFixed(1)" in code
        assert "typingHistoryAverageAccuracy.toFixed(1)" in code
        assert 'qsTr("总耗时")' in code
        assert "_totalTimeValue(typingHistoryTotalTimeSeconds)" in code


class TestNeighbouringSurfacesUntouched:
    def test_trend_chart_seventeen_metrics_unchanged(self) -> None:
        # Phase 133 的趋势图四十九指标原样不动：统计卡片只补平均峰值速度
        # 卡片，不动趋势图（趋势逐周期平均峰值速度是周期内各场峰值
        # 取均值、摘要平均峰值速度是全库各场峰值取均值，口径见
        # ADR-285/287，仅聚合粒度不同）。
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        positions = [
            code.index(f'SegmentedItem {{ text: qsTr("{label}") }}')
            for label in GROUP_ORDER_LABELS
        ]
        assert positions == sorted(positions), (
            "ADR-468：指标条已按统计口径分组，文件内文案顺序须为组顺序"
            "（总量 / 速率 / 平均 / 峰值 / 平均峰值）；扁平顺序由 "
            "metricGroupFlatIndices 还原，见 test_adr468_trend_metric_grouping.py"
        )
        assert "property real maxAvgPeakSpeed" in code
        assert "Number(displayData[i].avgPeakSpeed)" in code

    def test_recent_results_ten_columns_unchanged(self) -> None:
        # Phase 68 的最近成绩表十列原样不动：统计卡片只补平均峰值速度
        # 卡片，不动最近成绩表（最近成绩表单场峰值速度是单场峰值、
        # 摘要平均峰值速度是全库各场峰值取均值，口径见 ADR-277/287）。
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

    def test_stats_cards_do_not_touch_other_components(self) -> None:
        code = _code(_read(CARDS))
        assert "ProfileTrendChart {" not in code
        assert "ProfileRecentResults {" not in code
