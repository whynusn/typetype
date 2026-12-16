"""Phase 59 完成宣告收口门禁（见 ADR-266）。

审计 Phase 59 的既定范围是否全部落地：part1（ADR-265：个人中心
统计卡片总正确字数展示——历史记录自带单场字数 charNum 与单场
错误字数 wrongNum（经 _normalize_record 以 _safe_int 归一），
趋势图已在 Phase 54-part1 下发逐周期 correctChars，单字轨迹已在
Phase 35-part1 下发正确字数折线图，统计卡片已在 Phase 57-part1
下发总错误字数，但 get_summary() 只聚合速度 / 键准 / 字数 /
总耗时 / 总错误字数，从未加总正确字数：八张卡片（今日字数 /
总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 /
总错误字数）只看得到总字数与总错误字数，同总字数同错误总量不同
正确总量的两库在个人中心看不出差别。本轮：get_summary() 新增
total_correct_chars（各记录已归一的单场字数减错误字数，下限钳制
为 0 后相加，int，不由字数或平均速度反推，与逐周期 correctChars
同款派生口径，见 ADR-255）→ Bridge 新增
typingHistoryTotalCorrectChars 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第九张卡片“总正确字数”
（总错误字数之后、模型末位，整数字数、单位“字”，图标用字体索引
已有的 ic_fluent_checkmark_20_regular）；既有八卡顺序、取值与列数
判定不动；趋势图、最近成绩、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 59 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 59 的 ADR 是连续的——265（part1），本收口为 266。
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
PART1_TEST = REPO_ROOT / "tests/test_phase59_part1_profile_total_correct_chars.py"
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
    # Phase 66-part1 演进：摘要键集随最高峰值速度下发而扩为九项
    # （见 ADR-279），max_peak_speed 末位。
    "max_peak_speed",
    # Phase 67-part1 演进：摘要键集随平均正确率下发而扩为十项
    # （见 ADR-281），average_accuracy 末位。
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
    # Phase 66-part1 演进：卡片随最高峰值速度下发而扩为十张（见 ADR-279），
    # 最高峰值速度末位。
    "最高峰值速度",
    # Phase 67-part1 演进：卡片随平均正确率下发而扩为十一张（见 ADR-281），
    # 平均正确率末位。
    "平均正确率",
    # Phase 70-part1 演进：卡片随平均峰值速度下发而扩为十二张（见 ADR-287），
    # 平均峰值速度末位。
    "平均峰值速度",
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


class TestPhase59Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(265)
        assert "总正确字数" in part1
        assert "total_correct_chars" in part1
        assert "Phase 59-part1" in part1
        closure = _read_adr(266)
        assert "完成" in closure
        assert "总正确字数" in closure
        assert "total_correct_chars" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 59-part1 测试文件必须仍在"

    def test_architecture_declares_phase59_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 59 已收口完成" in arch
        assert "ADR-266" in arch


class TestGatewaySummaryCarriesTotalCorrectChars:
    def test_same_total_chars_same_errors_different_total_correct_distinguished(
        self,
    ) -> None:
        # 鉴别例：两库总字数同为 100 字、错误总量同为 1 字与 25 字不同，
        # 正确总量 99 字与 75 字不同——总字数与总错误字数同高时
        # 总正确字数卡片不再同高。
        few_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=1)])
        ).get_summary()
        many_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=25)])
        ).get_summary()
        assert few_errors["total_chars"] == many_errors["total_chars"] == 100
        assert few_errors["total_correct_chars"] == 99
        assert many_errors["total_correct_chars"] == 75

    def test_total_correct_chars_is_per_record_clamped_sum_not_derived(self) -> None:
        # 脏数据：单场 10 字却错 25 字——该场正确字数钳制为 0，
        # 不由总字数减总错误字数反推（110 − 30 = 80 ≠ 95）。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(charNum=10, wrongNum=25),
                    _record(charNum=100, wrongNum=5),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["total_correct_chars"] == 95
        assert summary["total_chars"] == 110
        assert summary["total_error_chars"] == 30
        assert isinstance(summary["total_correct_chars"], int)

    def test_missing_invalid_negative_fields_contribute_zero(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=80.0, charNum=100, wrongNum=5),
                    _record(speed=80.0, charNum=100),
                    _record(speed=80.0, charNum=100, wrongNum="bad"),
                    _record(speed=80.0, charNum=100, wrongNum=None),
                    _record(speed=80.0, charNum=100, wrongNum=-3),
                ]
            )
        )
        # 五场各正确 95 / 100 / 100 / 100 / 100。
        assert gateway.get_summary()["total_correct_chars"] == 495

    def test_empty_library_reports_zero_total_correct_chars(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["total_correct_chars"] == 0
        assert summary["total_chars"] == 0
        assert summary["total_error_chars"] == 0

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=2)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS

    def test_total_correct_chars_shares_safe_int_guard_with_trend(self) -> None:
        code = _read(GATEWAY)
        # 摘要 total_correct_chars 与四粒度趋势 correctChars 共用同一
        # _safe_int 守卫：摘要一处 + 小时 / 天 / 周 / 月各一处；
        # Phase 71-part1 演进：四粒度逐周期平均正确率收集亦用同一守卫
        # （见 ADR-289），故共九处；循环内复用同一调用求字数与错误字数，
        # 不新增守卫调用点。Phase 89-part1 演进：四粒度逐周期平均错误字数
        # 收集新增四处同一守卫调用（见 ADR-325），故 wrongNum 共十三处，
        # charNum 仍为九处。Phase 99-part1 演进：四粒度逐周期平均字数
        # 收集新增四处同一守卫调用（见 ADR-345），故 charNum 共十三处。
        assert code.count('self._safe_int(r.get("charNum"))') == 17
        assert code.count('self._safe_int(r.get("wrongNum"))') == 17
        # _normalize_record 归一 charNum / wrongNum 时各另有一处同一守卫。
        assert code.count('self._safe_int(record.get("charNum"))') == 1
        assert code.count('self._safe_int(record.get("wrongNum"))') == 1

    def test_total_correct_chars_matches_trend_correct_chars_caliber(self) -> None:
        # 摘要 total_correct_chars 与逐周期 correctChars 同口径、仅聚合
        # 粒度不同：两日正确 97 + 93，摘要 190，趋势逐日 correctChars
        # 之和亦为 190（干净数据下逐场钳制与逐周期钳制等价）。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    {
                        "date": "2026-11-05 10:00:00",
                        "charNum": 100,
                        "wrongNum": 3,
                    },
                    {
                        "date": "2026-11-06 10:00:00",
                        "charNum": 100,
                        "wrongNum": 7,
                    },
                ]
            ),
            today_provider=lambda: date(2026, 11, 6),
        )
        summary = gateway.get_summary()
        trend = gateway.get_trend("day")
        assert summary["total_correct_chars"] == 190
        assert sum(item["correctChars"] for item in trend) == 190
        assert trend[-2]["correctChars"] == 97
        assert trend[-1]["correctChars"] == 93


class TestBridgeSnapshotPageCardsWiring:
    def test_bridge_exposes_total_correct_chars_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryTotalCorrectChars(self) -> int:" in code
        assert '_typing_history_summary().get("total_correct_chars")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "@Property(int, notify=typingHistorySummaryChanged)" in code
        # 无 gateway 时为 0（Property 体内 return 0 分支）。
        assert "return 0" in code

    def test_bridge_emits_summary_changed_signal(self) -> None:
        # 跟打结束即发 typingHistorySummaryChanged，卡片随之刷新。
        code = _read(BRIDGE)
        assert code.count("self.typingHistorySummaryChanged.emit()") >= 1

    def test_snapshot_holds_and_refreshes_total_correct_chars(self) -> None:
        code = _read(SNAPSHOT)
        assert "property int typingHistoryTotalCorrectChars: 0" in code
        assert (
            "typingHistoryTotalCorrectChars = appBridge.typingHistoryTotalCorrectChars;"
            in code
        )
        # 快照活动期同步：onTypingHistorySummaryChanged 时刷新摘要。
        assert "function onTypingHistorySummaryChanged()" in code
        assert "root.refreshHistorySummary();" in code

    def test_page_passes_total_correct_chars_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryTotalCorrectChars: profileSnapshot.typingHistoryTotalCorrectChars"
            in code
        )

    def test_cards_do_not_bind_bridge_directly(self) -> None:
        code = _read(CARDS)
        assert "appBridge.typingHistoryTotalCorrectChars" not in code


class TestCardsRenderTotalCorrectChars:
    def test_twelfth_card_after_average_accuracy_in_order(self) -> None:
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert code.index('qsTr("总耗时")') < code.index('qsTr("总错误字数")')
        assert code.index('qsTr("总错误字数")') < code.index('qsTr("总正确字数")')
        # Phase 66-part1 演进：最高峰值速度在总正确字数之后、模型末位。
        assert code.index('qsTr("总正确字数")') < code.index('qsTr("最高峰值速度")')
        # Phase 67-part1 演进：平均正确率在最高峰值速度之后、模型末位。
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        # Phase 70-part1 演进：平均峰值速度在平均正确率之后、模型末位。
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')

    def test_total_correct_chars_renders_as_plain_int_chars(self) -> None:
        code = _code(_read(CARDS))
        assert "property int typingHistoryTotalCorrectChars: 0" in code
        assert (
            '{ label: qsTr("总正确字数"), value: typingHistoryTotalCorrectChars, unit: qsTr("字"), icon: "ic_fluent_checkmark_20_regular" }'
            in code
        )

    def test_total_time_card_still_uses_graded_seconds(self) -> None:
        # Phase 50 的总耗时卡片原样不动：分档秒 / 分钟 / 小时、数值 1 位小数。
        code = _code(_read(CARDS))
        assert "function _totalTimeValue(seconds)" in code
        assert "function _totalTimeUnit(seconds)" in code
        assert 'qsTr("秒")' in code
        assert 'qsTr("分钟")' in code
        assert 'qsTr("小时")' in code

    def test_columns_breakpoint_unchanged(self) -> None:
        code = _code(_read(CARDS))
        assert "columns: width >= 760 ? 3 : 2" in code


class TestNeighbouringSurfacesUntouched:
    def test_trend_chart_correct_metric_still_present(self) -> None:
        # Phase 54 的趋势图正确字指标原样不动：卡片只补摘要总量，
        # 不动逐周期 correctChars 指标。
        code = _code(_read(TREND))
        assert 'SegmentedItem { text: qsTr("正确字") }' in code
        assert "Number(displayData[i].correctChars)" in code
        assert "systemSuccessColor" in code

    def test_recent_results_error_column_added_by_phase58(self) -> None:
        # Phase 58-part1 演进：最近成绩表单场错字列已落地（见 ADR-263），
        # 其余六列（日期 / 段 / 速度 / 键准 / 字数 / 耗时）原样不动。
        code = _code(_read(RECENT))
        assert 'text: qsTr("日期")' in code
        assert 'text: qsTr("段")' in code
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("键准")' in code
        assert 'text: qsTr("字数")' in code
        assert 'text: qsTr("耗时")' in code
        assert 'text: qsTr("错字")' in code
        assert "id: hErr" in code
        assert "wrongNum" in code
        assert code.index("id: hTime") < code.index("id: hErr")

    def test_settings_daily_trend_total_ms_still_present(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图原样不动。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code

    def test_single_char_correct_count_chart_untouched(self) -> None:
        # Phase 35 的单字轨迹正确字数折线图原样不动。
        assert CORRECT_COUNT_CHART.exists()
        code = _read(CORRECT_COUNT_CHART)
        assert "systemSuccessColor" in code

    def test_single_char_error_count_chart_untouched(self) -> None:
        # Phase 34 的单字轨迹错误字数折线图原样不动。
        assert ERROR_COUNT_CHART.exists()
        code = _read(ERROR_COUNT_CHART)
        assert "systemCriticalColor" in code

    def test_cards_do_not_touch_other_components_or_export(self) -> None:
        code = _code(_read(CARDS))
        assert "ProfileRecentResults {" not in code
        assert "ProfileTrendChart {" not in code
        assert "export" not in code.lower()
