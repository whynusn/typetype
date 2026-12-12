"""个人中心统计卡片总耗时（Phase 50-part1，见 ADR-247）。

缺口：历史记录自带单场耗时 time（秒，SessionStat.time 经单调时钟
累计），但 TypingHistoryGateway.get_summary() 只聚合速度 / 键准 /
字数，从未加总耗时；个人中心六张卡片（今日字数 / 总字数 /
平均速度 / 最高速度 / 平均键准 / 总场次）只看得到平均速度，
同均速不同总投入的两库在个人中心看不出差别——与 Phase 36–49
补齐各展示面总耗时的缺口同款，只是位置在个人中心统计卡片。

本轮：get_summary() 新增 total_time_seconds（各记录 time 原值
加总，1 位小数，不由平均速度反推；缺失 / 非法 / 负值不计入，
空库 0.0）→ Bridge 新增 typingHistoryTotalTimeSeconds 属性 →
ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards
新增第七张卡片“总耗时”，分档显示（<60 秒按秒、<3600 秒按分钟、
其余按小时，数值 1 位小数）；既有六卡顺序、取值与列数判定不动；
趋势图、最近成绩、导出、快照与明细载体均不动。不联网、不启动 UI。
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
BRIDGE = REPO_ROOT / "src/backend/presentation/bridge.py"
ADR = REPO_ROOT / "docs" / "decisions" / "247-phase50-profile-total-time.md"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"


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


class TestGatewaySummaryCarriesTotalTime:
    def test_empty_library_reports_zero_total_time(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["total_time_seconds"] == 0.0
        assert summary["total_chars"] == 0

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


class TestBridgeSnapshotPageWiring:
    def test_bridge_exposes_total_time_seconds_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryTotalTimeSeconds(self) -> float:" in code
        assert '_typing_history_summary().get("total_time_seconds")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(float, notify=typingHistorySummaryChanged)" in code

    def test_snapshot_holds_and_refreshes_total_time(self) -> None:
        code = _read(SNAPSHOT)
        assert "property real typingHistoryTotalTimeSeconds: 0" in code
        assert (
            "typingHistoryTotalTimeSeconds = appBridge.typingHistoryTotalTimeSeconds;"
            in code
        )

    def test_page_passes_total_time_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryTotalTimeSeconds: profileSnapshot.typingHistoryTotalTimeSeconds"
            in code
        )


class TestCardsRenderTotalTime:
    def test_seventh_card_after_total_sessions_with_fallback(self) -> None:
        code = _read(CARDS)
        assert "property real typingHistoryTotalTimeSeconds: 0" in code
        assert 'qsTr("总耗时")' in code
        assert "_totalTimeValue(typingHistoryTotalTimeSeconds)" in code
        assert "_totalTimeUnit(typingHistoryTotalTimeSeconds)" in code
        assert "ic_fluent_history_20_regular" in code
        # 既有六卡顺序不动，总耗时在总场次之后、模型末位。
        assert code.index('qsTr("总场次")') < code.index('qsTr("总耗时")')
        assert "appBridge.typingHistoryTotalTimeSeconds" not in code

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


class TestDocsReferencePhase50:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-247"
        assert "Phase 50-part1" in _read(ADR)
        assert "Phase 50-part1" in _read(ARCH)
        assert "ADR-247" in _read(ARCH)
