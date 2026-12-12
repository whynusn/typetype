"""个人中心统计卡片总错误字数（Phase 57-part1，见 ADR-261）。

缺口：历史记录自带单场错误字数 wrongNum（_normalize_record 以
_safe_int 归一），趋势图已在 Phase 53-part1 下发逐周期 errorChars，
但 get_summary() 只聚合速度 / 键准 / 字数 / 总耗时，从未加总错误
字数；个人中心七张卡片（今日字数 / 总字数 / 平均速度 / 最高速度 /
平均键准 / 总场次 / 总耗时）只看得到平均键准，同键准不同错误总量
的两库在个人中心看不出差别——与 Phase 50 补齐统计卡片总耗时的
缺口同款，只是位置在总错误字数。

本轮：get_summary() 新增 total_error_chars（各记录 wrongNum 原值
相加，int，不由字数或平均速度反推；缺失 / 非法 / 负值由 _safe_int
钳制为 0，空库 0）→ Bridge 新增 typingHistoryTotalErrorChars
属性 → ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards
新增第八张卡片“总错误字数”，在总耗时之后、模型末位，整数字数、
单位“字”，图标用已在用的 ic_fluent_dismiss_20_regular；既有七卡
顺序、取值与列数判定不动；趋势图、最近成绩、导出、快照与明细载体
均不动。不联网、不启动 UI。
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
ADR = REPO_ROOT / "docs" / "decisions" / "261-phase57-profile-total-error-chars.md"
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


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestGatewaySummaryCarriesTotalErrorChars:
    def test_empty_library_reports_zero_total_error_chars(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["total_error_chars"] == 0
        assert summary["total_chars"] == 0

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

    def test_same_total_chars_different_total_error_chars(self) -> None:
        # 鉴别例：两库总字数同为 100 字，错误总量 1 字与 25 字不同。
        few_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=1)])
        ).get_summary()
        many_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=25)])
        ).get_summary()
        assert few_errors["total_chars"] == many_errors["total_chars"] == 100
        assert few_errors["total_error_chars"] == 1
        assert many_errors["total_error_chars"] == 25

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(wrongNum=2)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS


class TestBridgeSnapshotPageWiring:
    def test_bridge_exposes_total_error_chars_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryTotalErrorChars(self) -> int:" in code
        assert '_typing_history_summary().get("total_error_chars")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(int, notify=typingHistorySummaryChanged)" in code

    def test_snapshot_holds_and_refreshes_total_error_chars(self) -> None:
        code = _read(SNAPSHOT)
        assert "property int typingHistoryTotalErrorChars: 0" in code
        assert (
            "typingHistoryTotalErrorChars = appBridge.typingHistoryTotalErrorChars;"
            in code
        )

    def test_page_passes_total_error_chars_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryTotalErrorChars: profileSnapshot.typingHistoryTotalErrorChars"
            in code
        )


class TestCardsRenderTotalErrorChars:
    def test_twelfth_card_after_average_accuracy_with_fallback(self) -> None:
        code = _read(CARDS)
        assert "property int typingHistoryTotalErrorChars: 0" in code
        assert 'qsTr("总错误字数")' in code
        assert "ic_fluent_dismiss_20_regular" in code
        # 既有七卡顺序不动，总错误字数在总耗时之后；Phase 59-part1
        # 演进：总正确字数在总错误字数之后、模型末位。
        assert code.index('qsTr("总耗时")') < code.index('qsTr("总错误字数")')
        assert code.index('qsTr("总错误字数")') < code.index('qsTr("总正确字数")')
        # Phase 66-part1 演进：最高峰值速度在总正确字数之后、模型末位。
        assert code.index('qsTr("总正确字数")') < code.index('qsTr("最高峰值速度")')
        # Phase 67-part1 演进：平均正确率在最高峰值速度之后、模型末位。
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        # Phase 70-part1 演进：平均峰值速度在平均正确率之后、模型末位。
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert "appBridge.typingHistoryTotalErrorChars" not in code

    def test_total_error_chars_renders_as_plain_int_chars(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("总错误字数"), value: typingHistoryTotalErrorChars, unit: qsTr("字")'
            in code
        )


class TestDocsReferencePhase57:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-261"
        assert "Phase 57-part1" in _read(ADR)
        assert "Phase 57-part1" in _read(ARCH)
        assert "ADR-261" in _read(ARCH)
