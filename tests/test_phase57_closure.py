"""Phase 57 完成宣告收口门禁（见 ADR-262）。

审计 Phase 57 的既定范围是否全部落地：part1（ADR-261：个人中心
统计卡片总错误字数展示——历史记录自带单场错误字数 wrongNum
（经 _normalize_record 以 _safe_int 归一），趋势图已在 Phase 53-part1
下发逐周期 errorChars，单字轨迹已在 Phase 34-part1 下发错误字数折线图，
设置页按日趋势主图已画逐日总错误数，但统计卡片仍没有错误总量：
get_summary() 只聚合速度 / 键准 / 字数 / 总耗时，从未加总错误字数；
个人中心七张卡片（今日字数 / 总字数 / 平均速度 / 最高速度 /
平均键准 / 总场次 / 总耗时）只看得到平均键准，同键准不同错误总量的
两库在个人中心看不出差别（例如两库各打 1000 字、平均键准同为 95%，
一库错 10 字、一库错 50 字，卡片区七张同高，错误总量仍需进趋势图或
逐场心算）。本轮：网关摘要新增 total_error_chars（各记录 wrongNum
原值相加，int，不由字数或平均速度反推；缺失 / 非法 / 负值由 _safe_int
钳制为 0，空库 0；摘要键集恰七项，total_error_chars 末位）→ Bridge
新增 typingHistoryTotalErrorChars 属性（typingHistorySummaryChanged
通知，无 gateway 时 0）→ ProfileSnapshot 同步 → ProfilePage 下发 →
ProfileStatsCards 新增第八张卡片“总错误字数”（总耗时之后、模型末位，
整数字数、单位“字”、图标 ic_fluent_dismiss_20_regular）；既有七卡
顺序、取值与列数判定不动；趋势图、最近成绩、导出与快照均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 57 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 57 的 ADR 是连续的——261（part1），本收口为 262。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
PART1_TEST = REPO_ROOT / "tests/test_phase57_part1_profile_total_error_chars.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

SUMMARY_KEYS = [
    "total_sessions",
    "average_speed",
    "max_speed",
    "average_key_accuracy",
    "total_chars",
    "total_time_seconds",
    "total_error_chars",
    # Phase 59-part1 演进：摘要键集随总正确字数下发而扩为八项
    # （见 ADR-265），total_correct_chars 末位。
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
    # Phase 59-part1 演进：卡片随总正确字数下发而扩为九张（见 ADR-265），
    # 总正确字数末位。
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


class TestPhase57Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(261)
        assert "总错误字数" in part1
        assert "total_error_chars" in part1
        assert "wrongNum" in part1
        closure = _read_adr(262)
        assert "完成" in closure
        assert "总错误字数" in closure
        assert "total_error_chars" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 57-part1 测试文件必须仍在"

    def test_architecture_declares_phase57_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 57 已收口完成" in arch
        assert "ADR-262" in arch


class TestSummaryTotalErrorCharsInvariants:
    def test_same_chars_same_accuracy_different_total_errors_distinguished(
        self,
    ) -> None:
        # 鉴别例：两库总字数同为 1000、平均键准同为 95%，错误总量
        # 10 字与 50 字不同——卡片区七张同高时第八张不再同高。
        few_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [_record(charNum=1000, keyAccuracy=95.0, wrongNum=10)]
            )
        ).get_summary()
        many_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [_record(charNum=1000, keyAccuracy=95.0, wrongNum=50)]
            )
        ).get_summary()
        assert few_errors["total_chars"] == many_errors["total_chars"] == 1000
        assert (
            few_errors["average_key_accuracy"]
            == many_errors["average_key_accuracy"]
            == 95.0
        )
        assert few_errors["total_error_chars"] == 10
        assert many_errors["total_error_chars"] == 50

    def test_total_error_chars_is_raw_sum_as_int(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=100.0, wrongNum=3),
                    _record(speed=100.0, wrongNum=7),
                ]
            )
        )
        summary = gateway.get_summary()
        # 原值相加 10（int）；若由字数或平均速度反推会丢掉单场错误分布。
        assert summary["total_error_chars"] == 10
        assert isinstance(summary["total_error_chars"], int)
        assert summary["total_chars"] == 200

    def test_total_error_chars_not_derived_from_chars_minus_correct(self) -> None:
        # 脏数据：单场 10 字却错 25 字，错误总量仍为原值 25，
        # 不是字数减正确字数反推（10 − 正确字数会失真）。
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=10, wrongNum=25)])
        ).get_summary()
        assert summary["total_chars"] == 10
        assert summary["total_error_chars"] == 25

    def test_missing_invalid_negative_wrong_num_contributes_zero(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=80.0, wrongNum=5),
                    _record(speed=80.0),
                    _record(speed=80.0, wrongNum="bad"),
                    _record(speed=80.0, wrongNum=-3),
                    _record(speed=80.0, wrongNum=None),
                ]
            )
        )
        assert gateway.get_summary()["total_error_chars"] == 5

    def test_empty_library_reports_zero_total_error_chars(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["total_error_chars"] == 0
        assert summary["total_chars"] == 0
        assert isinstance(summary["total_error_chars"], int)

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(wrongNum=2)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS

    def test_total_error_chars_shares_safe_int_guard_with_trend(self) -> None:
        code = _read(GATEWAY)
        # 摘要 total_error_chars 与四粒度趋势 errorChars 共用同一
        # _safe_int 守卫：摘要一处 + 小时 / 天 / 周 / 月各一处；
        # Phase 71-part1 演进：四粒度逐周期平均正确率收集亦用同一守卫
        # （见 ADR-289）；Phase 89-part1 演进：四粒度逐周期平均错误字数
        # 收集亦用同一守卫（见 ADR-325），故共十三处。
        assert code.count('self._safe_int(r.get("wrongNum"))') == 17
        # _normalize_record 归一 wrongNum 时另有一处同一守卫（record.get）。
        assert code.count('self._safe_int(record.get("wrongNum"))') == 1

    def test_total_error_chars_matches_trend_error_chars_caliber(self) -> None:
        # 摘要 total_error_chars 与逐周期 errorChars 同口径、仅聚合
        # 粒度不同：两日错误 3 + 7，摘要 10，趋势逐日 errorChars 之和亦为 10。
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
        assert summary["total_error_chars"] == 10
        assert sum(item["errorChars"] for item in trend) == 10
        assert trend[-2]["errorChars"] == 3
        assert trend[-1]["errorChars"] == 7


class TestBridgeSnapshotPageCardsWiring:
    def test_bridge_exposes_total_error_chars_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryTotalErrorChars(self) -> int:" in code
        assert '_typing_history_summary().get("total_error_chars")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "@Property(int, notify=typingHistorySummaryChanged)" in code
        # 无 gateway 时为 0（Property 体内 return 0 分支）。
        assert "return 0" in code

    def test_bridge_emits_summary_changed_signal(self) -> None:
        # 跟打结束即发 typingHistorySummaryChanged，卡片随之刷新。
        code = _read(BRIDGE)
        assert code.count("self.typingHistorySummaryChanged.emit()") >= 1

    def test_snapshot_holds_and_refreshes_total_error_chars(self) -> None:
        code = _read(SNAPSHOT)
        assert "property int typingHistoryTotalErrorChars: 0" in code
        assert (
            "typingHistoryTotalErrorChars = appBridge.typingHistoryTotalErrorChars;"
            in code
        )
        # 快照活动期同步：onTypingHistorySummaryChanged 时刷新摘要。
        assert "function onTypingHistorySummaryChanged()" in code
        assert "root.refreshHistorySummary();" in code

    def test_page_passes_total_error_chars_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryTotalErrorChars: profileSnapshot.typingHistoryTotalErrorChars"
            in code
        )

    def test_cards_do_not_bind_bridge_directly(self) -> None:
        code = _read(CARDS)
        assert "appBridge.typingHistoryTotalErrorChars" not in code


class TestCardsRenderTotalErrorChars:
    def test_twelfth_card_after_average_accuracy_in_order(self) -> None:
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert code.index('qsTr("总耗时")') < code.index('qsTr("总错误字数")')
        # Phase 59-part1 演进：总正确字数在总错误字数之后、模型末位。
        assert code.index('qsTr("总错误字数")') < code.index('qsTr("总正确字数")')
        # Phase 66-part1 演进：最高峰值速度在总正确字数之后、模型末位。
        assert code.index('qsTr("总正确字数")') < code.index('qsTr("最高峰值速度")')
        # Phase 67-part1 演进：平均正确率在最高峰值速度之后、模型末位。
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        # Phase 70-part1 演进：平均峰值速度在平均正确率之后、模型末位。
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')

    def test_total_error_chars_renders_as_plain_int_chars(self) -> None:
        code = _code(_read(CARDS))
        assert "property int typingHistoryTotalErrorChars: 0" in code
        assert (
            '{ label: qsTr("总错误字数"), value: typingHistoryTotalErrorChars, unit: qsTr("字"), icon: "ic_fluent_dismiss_20_regular" }'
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
    def test_trend_chart_error_metric_still_present(self) -> None:
        # Phase 53 的趋势图错误字指标原样不动：卡片只补摘要总量，
        # 不动逐周期 errorChars 指标。
        code = _code(_read(TREND))
        assert 'SegmentedItem { text: qsTr("错误字") }' in code
        assert "Number(displayData[i].errorChars)" in code
        assert "systemCriticalColor" in code

    def test_recent_results_error_column_added_by_phase58(self) -> None:
        # Phase 58-part1 演进：最近成绩表单场错字列已落地（见 ADR-263），
        # 本断言随之由“无单场错字列”演进为“有单场错字列且在耗时之后”；
        # Phase 60-part1 演进：正确字列已落地（见 ADR-267），错字列
        # 仍在耗时之后、正确字列之前，不再是表头末位；
        # Phase 65-part1 演进：峰值速度列已落地（见 ADR-277），正确字列
        # 仍在错字之后、峰值速度列之前，不再是表头末位；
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
