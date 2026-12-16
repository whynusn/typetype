"""Phase 67 完成宣告收口门禁（见 ADR-282）。

审计 Phase 67 的既定范围是否全部落地：part1（ADR-281：个人中心
统计卡片平均正确率——历史记录自带单场字数 charNum 与单场错误字数
wrongNum（网关 _normalize_record 以 _safe_int 归一：缺失 / 非法归一为
0，负值钳制为 0），趋势图已在 Phase 55-part1 下发逐周期 accuracy
（周期内正确字数 / 字数 × 100），最近成绩表有单场键准列，统计卡片有
平均键准卡，但 get_summary() 只聚合速度 / 键准 / 字数 / 总耗时 /
总错误字数 / 总正确字数 / 最高峰值速度，从未聚合全库平均正确率：
十张卡片只看得到平均键准（击键准确率），看不到字符正确率——同平均
键准、同总字数、同总正确字数的两库（例如一场全对一场全错 vs 两场各
对九成），平均正确率不同却在卡片上同高；全库正确字数 / 总字数的比值
虽可由总正确字数 / 总字数两卡心算，但那是全库比值，不是各场正确率
的均值，与 average_speed / average_key_accuracy 的“各场原值取均值”
口径也不一致——与 Phase 66 补齐统计卡片最高峰值速度的缺口同款，
只是位置在平均正确率（不是平均键准）。
本轮：get_summary() 新增 average_accuracy（各场正确率原值的均值，
取整 2 位小数；单场正确率 = 单场正确字数 / 单场字数 × 100，正确字数即
已归一的单场字数减错误字数、下限钳制为 0，字数为 0 的场不计入，空库或
无有效场 0.0，不由总正确字数 / 总字数反推，不是平均键准
average_key_accuracy）→ Bridge 新增 typingHistoryAverageAccuracy
属性 → ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards
新增第十一张卡片“平均正确率”（最高峰值速度之后、模型末位，数值 1 位
小数、单位“%”，图标用字体索引已有的
ic_fluent_checkmark_circle_20_regular）；既有十卡顺序、取值与列数判定
不动；趋势图、最近成绩、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 67 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 67 的 ADR 是连续的——281（part1），本收口为 282。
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
PART1_TEST = REPO_ROOT / "tests/test_phase67_part1_profile_average_accuracy.py"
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
    # Phase 70-part1 演进：摘要键集随平均峰值速度下发而扩为十一项
    # （见 ADR-287），average_peak_speed 末位。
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
    # Phase 70-part1 演进：卡片随平均峰值速度下发而扩为十二张（见 ADR-287），
    # 平均峰值速度末位。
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
    record = {"date": "2026-11-06 10:00:00", "charNum": 100}
    record.update(fields)
    return record


class TestPhase67Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(281)
        assert "平均正确率" in part1
        assert "average_accuracy" in part1
        assert "Phase 67-part1" in part1
        closure = _read_adr(282)
        assert "完成" in closure
        assert "平均正确率" in closure
        assert "average_accuracy" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 67-part1 测试文件必须仍在"

    def test_architecture_declares_phase67_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 67 已收口完成" in arch
        assert "ADR-282" in arch


class TestGatewayAverageAccuracyCaliber:
    def _gateway(self, records):
        return TypingHistoryGateway(InMemoryTypingHistoryStore(records))

    def test_same_totals_different_average_accuracy_differs(self) -> None:
        # 鉴别例：两库总字数 / 总正确字数完全相同（110 字 / 100 正确字，
        # 全库比值同为 90.91），但各场正确率的均值不同——平均正确率卡片
        # 不再同高。
        uneven = self._gateway(
            [
                _record(charNum=100, wrongNum=0),
                _record(charNum=10, wrongNum=10),
            ]
        ).get_summary()
        even = self._gateway(
            [
                _record(charNum=55, wrongNum=5),
                _record(charNum=55, wrongNum=5),
            ]
        ).get_summary()
        assert uneven["total_chars"] == even["total_chars"] == 110
        assert uneven["total_correct_chars"] == even["total_correct_chars"] == 100
        assert uneven["average_accuracy"] == 50.0
        assert even["average_accuracy"] == 90.91

    def test_average_accuracy_is_not_average_key_accuracy(self) -> None:
        # 平均正确率不是平均键准：同一场键准 80.0（击键准确率），正确率
        # 100.0（字符正确字数占比）。
        gateway = self._gateway([_record(charNum=100, wrongNum=0, keyAccuracy=80.0)])
        summary = gateway.get_summary()
        assert summary["average_accuracy"] == 100.0
        assert summary["average_key_accuracy"] == 80.0

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = self._gateway([_record(charNum=100, wrongNum=10)]).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS

    def test_average_accuracy_rounded_to_two_decimals(self) -> None:
        gateway = self._gateway([_record(charNum=3, wrongNum=1)])
        # 单场正确率 200/3 = 66.666…，取整 2 位小数。
        assert gateway.get_summary()["average_accuracy"] == 66.67

    def test_zero_char_and_clamped_sessions_contribute_nothing(self) -> None:
        gateway = self._gateway(
            [
                _record(charNum=0, wrongNum=0),
                _record(charNum=100, wrongNum=150),
                _record(charNum=100, wrongNum=0),
            ]
        )
        summary = gateway.get_summary()
        # 字数为 0 的场不计入；错字超字数的场正确字数钳制为 0、正确率 0.0；
        # 均值 (0.0 + 100.0) / 2 = 50.0。
        assert summary["average_accuracy"] == 50.0
        assert summary["total_chars"] == 200
        assert summary["total_correct_chars"] == 100

    def test_average_accuracy_not_derived_from_total_ratio(self) -> None:
        # 平均正确率不由总正确字数 / 总字数反推：两场正确率 100.0 与
        # 50.0，均值 75.0；全库比值 510/1010 × 100 ≈ 50.5，是另一统计量。
        gateway = self._gateway(
            [
                _record(charNum=10, wrongNum=0),
                _record(charNum=1000, wrongNum=500),
            ]
        )
        summary = gateway.get_summary()
        assert summary["average_accuracy"] == 75.0
        assert summary["average_accuracy"] != round(510 / 1010 * 100, 2)

    def test_average_accuracy_is_float(self) -> None:
        summary = self._gateway([_record(charNum=100, wrongNum=10)]).get_summary()
        assert isinstance(summary["average_accuracy"], float)

    def test_empty_library_reports_zero_average_accuracy(self) -> None:
        summary = self._gateway([]).get_summary()
        assert summary["average_accuracy"] == 0.0
        assert summary["average_key_accuracy"] == 0.0


class TestCardsAverageAccuracy:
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

    def test_average_accuracy_card_one_decimal_percent(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("平均正确率"), value: typingHistoryAverageAccuracy.toFixed(1), unit: qsTr("%"), icon: "ic_fluent_checkmark_circle_20_regular" }'
            in code
        )

    def test_bridge_snapshot_page_wiring_unchanged(self) -> None:
        bridge = _read(BRIDGE)
        assert "def typingHistoryAverageAccuracy(self) -> float:" in bridge
        assert '_typing_history_summary().get("average_accuracy")' in bridge
        assert "self._typing_history_gateway.get_summary()" in bridge
        assert "Property(float, notify=typingHistorySummaryChanged)" in bridge
        snapshot = _read(SNAPSHOT)
        assert "property real typingHistoryAverageAccuracy: 0" in snapshot
        assert (
            "typingHistoryAverageAccuracy = appBridge.typingHistoryAverageAccuracy;"
            in snapshot
        )
        page = _read(PAGE)
        assert (
            "typingHistoryAverageAccuracy: profileSnapshot.typingHistoryAverageAccuracy"
            in page
        )
        # 平均正确率卡片不直绑桥接属性，取值仍走页面下发的快照。
        assert "appBridge.typingHistoryAverageAccuracy" not in _read(CARDS)

    def test_average_accuracy_and_key_accuracy_cards_use_distinct_properties(
        self,
    ) -> None:
        # 平均正确率与平均键准两卡同为 1 位小数、“%”单位，但取值属性
        # 不同：漂移时报红的是本轮收口测试，而不是悄悄把平均正确率
        # 画成平均键准。
        code = _read(CARDS)
        assert "typingHistoryAverageKeyAccuracy.toFixed(1)" in code
        assert "typingHistoryAverageAccuracy.toFixed(1)" in code
        assert code.index('qsTr("平均键准")') < code.index('qsTr("平均正确率")')

    def test_existing_ten_cards_order_values_untouched(self) -> None:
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
        # Phase 133 的趋势图四十九指标原样不动：统计卡片只补平均正确率
        # 卡片，不动趋势图（趋势逐周期正确率是周期内汇总比值、摘要平均
        # 正确率是各场正确率取均值，口径见 ADR-257/281）。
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
        assert "property real maxPeakSpeed" in code
        assert "Number(displayData[i].peakSpeed)" in code

    def test_recent_results_ten_columns_unchanged(self) -> None:
        # Phase 65 的最近成绩表十列原样不动：统计卡片只补平均正确率
        # 卡片，不动最近成绩表（最近成绩表单场键准是单场击键准确率、
        # 摘要平均正确率是全库各场正确率均值，口径见 ADR-277/281）。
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
