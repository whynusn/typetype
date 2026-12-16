"""Phase 50 完成宣告收口门禁（见 ADR-248）。

审计 Phase 50 的既定范围是否全部落地：part1（ADR-247：个人中心
统计卡片总耗时展示——历史记录自带单场耗时 time（秒，
SessionStat.time 经单调时钟累计），但 get_summary() 只聚合速度 /
键准 / 字数，从未加总耗时；个人中心六张卡片只看得到平均速度，
同均速不同总投入的两库在个人中心看不出差别。本轮：get_summary()
新增 total_time_seconds（各记录 time 原值加总，1 位小数，不由
平均速度反推；缺失 / 非法 / 负值不计入，空库 0.0）→ Bridge 新增
typingHistoryTotalTimeSeconds 属性（typingHistorySummaryChanged
通知，无 gateway 时 0.0，跟打结束即发该信号，卡片随之刷新）→
ProfileSnapshot 新增同名 real 属性并在 refreshHistorySummary()
同步 → ProfilePage 下发 → ProfileStatsCards 新增第七张卡片
“总耗时”，在总场次之后、模型末位，分档显示（<60 秒按秒、<3600
秒按分钟、其余按小时，数值 1 位小数），数值与单位分离、沿用
既有 {value, unit} 模型，缺失以 0 兜底；图标用已在用的
ic_fluent_history_20_regular；既有六卡顺序、取值与列数判定
（宽 >= 760 时 3 列否则 2 列）不动；趋势图与最近成绩、导出与
快照均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 50 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 50 的 ADR 是连续的——247（part1），本收口为 248。
"""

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
GATEWAY = REPO_ROOT / "src/backend/application/gateways/typing_history_gateway.py"
PART1_TEST = REPO_ROOT / "tests/test_phase50_part1_profile_total_time.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

SUMMARY_KEYS = [
    "total_sessions",
    "average_speed",
    "max_speed",
    "average_key_accuracy",
    "total_chars",
    "total_time_seconds",
    # Phase 57-part1 演进：摘要键集随总错误字数下发而扩为七项
    # （见 ADR-261），total_error_chars 末位。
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
    # Phase 57-part1 演进：卡片随总错误字数下发而扩为八张（见 ADR-261），
    # 总错误字数末位。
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
    record = {"date": "2026-11-05 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


def _history_record_body(code: str) -> str:
    start = code.index("def _on_history_record(self, record: dict)")
    end = code.index("def _on_typing_ended", start)
    return code[start:end]


class TestPhase50Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(247)
        assert "个人中心" in part1
        assert "total_time_seconds" in part1
        assert "typingHistoryTotalTimeSeconds" in part1
        closure = _read_adr(248)
        assert "完成" in closure
        assert "个人中心" in closure
        assert "总耗时" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 50-part1 测试文件必须仍在"

    def test_architecture_declares_phase50_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 50 已收口完成" in arch
        assert "ADR-248" in arch


class TestSummaryCarrierInvariants:
    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS

    def test_total_time_is_raw_sum_rounded_to_one_decimal(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=100.0, time=120.54),
                    _record(speed=100.0, time=59.46),
                ]
            )
        )
        summary = gateway.get_summary()
        # 原值加总 180.0；若由平均速度反推会丢掉小数尾巴。
        assert summary["total_time_seconds"] == 180.0
        assert summary["average_speed"] == 100.0

    def test_same_average_speed_different_total_time(self) -> None:
        # 鉴别例：两库平均速度同为 100 字/分，总投入 1800 秒与 300 秒不同。
        fast_short = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(speed=100.0, time=300.0, charNum=500)])
        ).get_summary()
        slow_long = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [_record(speed=100.0, time=1800.0, charNum=3000)]
            )
        ).get_summary()
        assert fast_short["average_speed"] == slow_long["average_speed"] == 100.0
        assert fast_short["total_time_seconds"] == 300.0
        assert slow_long["total_time_seconds"] == 1800.0

    def test_empty_library_reports_zero_total_time(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["total_time_seconds"] == 0.0
        assert summary["total_chars"] == 0

    def test_missing_invalid_negative_time_contributes_zero(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=80.0, time=60.0),
                    _record(speed=80.0),
                    _record(speed=80.0, time="bad"),
                    _record(speed=80.0, time=-30.0),
                    _record(speed=80.0, time=None),
                ]
            )
        )
        assert gateway.get_summary()["total_time_seconds"] == 60.0


class TestBridgeSnapshotPageWiring:
    def test_bridge_property_notifies_on_summary_signal(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryTotalTimeSeconds(self) -> float:" in code
        assert '_typing_history_summary().get("total_time_seconds")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(float, notify=typingHistorySummaryChanged)" in code
        # 无 gateway 时 0.0，不抛错（ADR-722：helper 回 {}、
        # _clean_float(None) 回 0.0，兜底不再写在 property 内）。
        assert "return summary if isinstance(summary, dict) else {}" in code
        assert (
            '_clean_float(self._typing_history_summary().get("total_time_seconds"))'
            in code
        )

    def test_history_record_emits_summary_signal_on_session_end(self) -> None:
        body = _history_record_body(_read(BRIDGE))
        # 跟打结束写记录后即发摘要信号，卡片随之刷新。
        assert "append_record(record)" in body
        assert "typingHistorySummaryChanged.emit()" in body
        assert body.index("append_record(record)") < body.index(
            "typingHistorySummaryChanged.emit()"
        )

    def test_snapshot_holds_and_refreshes_total_time(self) -> None:
        code = _read(SNAPSHOT)
        assert "property real typingHistoryTotalTimeSeconds: 0" in code
        assert (
            "typingHistoryTotalTimeSeconds = appBridge.typingHistoryTotalTimeSeconds;"
            in code
        )
        # 快照只在活动期同步，离开后不响应。
        assert "if (!active || !appBridge) return;" in code

    def test_snapshot_refreshes_summary_on_totals_signal(self) -> None:
        code = _read(SNAPSHOT)
        start = code.index("function onTypingTotalsChanged()")
        end = code.index("function onTypingHistoryChanged()", start)
        assert "root.refreshHistorySummary();" in code[start:end]

    def test_page_passes_snapshot_total_time_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryTotalTimeSeconds: profileSnapshot.typingHistoryTotalTimeSeconds"
            in code
        )


class TestCardsRenderInvariants:
    def test_twelve_cards_in_order_average_peak_speed_last(self) -> None:
        code = _read(CARDS)
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert code.count('qsTr("总耗时")') == 1
        assert "ic_fluent_history_20_regular" in code

    def test_total_time_format_branches_seconds_minutes_hours(self) -> None:
        code = _read(CARDS)
        assert "function _totalTimeValue(seconds)" in code
        assert "function _totalTimeUnit(seconds)" in code
        assert "var s = seconds || 0;" in code
        assert "if (s < 60) return s.toFixed(1);" in code
        assert "if (s < 3600) return (s / 60).toFixed(1);" in code
        assert "return (s / 3600).toFixed(1);" in code
        assert 'if (s < 60) return qsTr("秒");' in code
        assert 'if (s < 3600) return qsTr("分钟");' in code
        assert 'return qsTr("小时");' in code

    def test_cards_do_not_bind_bridge_directly(self) -> None:
        code = _read(CARDS)
        assert "appBridge.typingHistoryTotalTimeSeconds" not in code
        assert "property real typingHistoryTotalTimeSeconds: 0" in code

    def test_columns_rule_unchanged(self) -> None:
        code = _read(CARDS)
        assert "columns: width >= 760 ? 3 : 2" in code


class TestUntouchedSurfaces:
    def test_trend_and_recent_still_fed_from_snapshot(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend" in code
        )
        assert "typingHistoryRecords: profileSnapshot.typingHistoryRecords" in code

    def test_total_time_not_leaked_into_trend_or_recent(self) -> None:
        # Phase 52 演进：趋势图自 ADR-251 起以逐周期 timeSeconds
        # （小写、无 Total 前缀）承载总耗时，不再是“趋势图无耗时”；
        # 但摘要级 TotalTimeSeconds 属性仍不进趋势图与最近成绩表。
        assert "TotalTimeSeconds" not in _read(TREND)
        assert "TotalTimeSeconds" not in _read(RECENT)
        assert "timeSeconds" in _read(TREND)

    def test_gateway_total_time_only_in_summary(self) -> None:
        code = _read(GATEWAY)
        # 五处皆在 get_summary() 内：空库键、累加初值、累加、返回键与返回值。
        assert code.count("total_time_seconds") == 5
        # Phase 52 演进：趋势四粒度自 ADR-251 起另以逐周期
        # timeSeconds 承载总耗时，走共用守卫 _safe_time_seconds。
        assert code.count("_safe_time_seconds") >= 5
        assert '"timeSeconds"' in code
