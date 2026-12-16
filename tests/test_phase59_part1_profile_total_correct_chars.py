"""个人中心统计卡片总正确字数（Phase 59-part1，见 ADR-265）。

缺口：历史记录自带单场字数 charNum 与单场错误字数 wrongNum
（_normalize_record 以 _safe_int 归一），趋势图已在 Phase 54-part1
下发逐周期 correctChars，单字轨迹已在 Phase 35-part1 下发正确字数
折线图，但 get_summary() 只聚合速度 / 键准 / 字数 / 总耗时 /
总错误字数，从未加总正确字数；个人中心八张卡片（今日字数 /
总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 /
总错误字数）只看得到总字数与总错误字数，同总字数同错误总量不同
正确总量的两库在个人中心看不出差别——与 Phase 57 补齐统计卡片
总错误字数的缺口同款，只是位置在总正确字数。

本轮：get_summary() 新增 total_correct_chars（各记录已归一的单场
字数减错误字数，下限钳制为 0 后相加，int，不由字数或平均速度反推；
缺失 / 非法 / 负值由 _safe_int 钳制为 0，空库 0）→ Bridge 新增
typingHistoryTotalCorrectChars 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第九张卡片“总正确字数”，
在总错误字数之后、模型末位，整数字数、单位“字”，图标用字体索引
已有的 ic_fluent_checkmark_20_regular；既有八卡顺序、取值与列数
判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。
不联网、不启动 UI。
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
ADR = REPO_ROOT / "docs" / "decisions" / "265-phase59-profile-total-correct-chars.md"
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


class TestGatewaySummaryCarriesTotalCorrectChars:
    def test_empty_library_reports_zero_total_correct_chars(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["total_correct_chars"] == 0
        assert summary["total_chars"] == 0
        assert summary["total_error_chars"] == 0

    def test_total_correct_chars_is_derived_sum_as_int(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=100.0, charNum=100, wrongNum=3),
                    _record(speed=100.0, charNum=50, wrongNum=7),
                ]
            )
        )
        summary = gateway.get_summary()
        # 单场正确字数 97 + 43 = 140（int）；若由总字数减总错误字数
        # 反推，在脏数据下会失真（见钳制测试）。
        assert summary["total_correct_chars"] == 140
        assert isinstance(summary["total_correct_chars"], int)
        assert summary["total_chars"] == 150
        assert summary["total_error_chars"] == 10

    def test_missing_invalid_negative_fields_contribute_zero(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=80.0, charNum=100, wrongNum=5),
                    _record(speed=80.0, charNum=100),
                    _record(speed=80.0, charNum=100, wrongNum="bad"),
                    _record(speed=80.0, charNum=100, wrongNum=-3),
                    _record(speed=80.0, charNum=100, wrongNum=None),
                    _record(speed=80.0, wrongNum=5),
                    _record(speed=80.0, charNum="bad", wrongNum=5),
                    _record(speed=80.0, charNum=-10, wrongNum=5),
                ]
            )
        )
        # 前五场各正确 95 / 100 / 100 / 100 / 100，第六场 _record
        # 默认 charNum=100、wrongNum=5 → 正确 95，后两场字数归一
        # 为 0、正确字数钳制为 0：95 + 100 × 4 + 95 = 590。
        assert gateway.get_summary()["total_correct_chars"] == 590

    def test_dirty_wrong_num_above_char_num_clamps_to_zero(self) -> None:
        # 脏数据：单场 10 字却错 25 字——正确字数钳制为 0，不是 -15，
        # 也不是由总字数减总错误字数反推出的负值。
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

    def test_same_total_chars_different_total_correct(self) -> None:
        # 鉴别例：两库总字数同为 100 字，错误总量 1 字与 25 字不同，
        # 正确总量 99 字与 75 字不同——卡片不再同高。
        few_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=1)])
        ).get_summary()
        many_errors = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=25)])
        ).get_summary()
        assert few_errors["total_chars"] == many_errors["total_chars"] == 100
        assert few_errors["total_error_chars"] == 1
        assert many_errors["total_error_chars"] == 25
        assert few_errors["total_correct_chars"] == 99
        assert many_errors["total_correct_chars"] == 75

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=2)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS


class TestBridgeSnapshotPageWiring:
    def test_bridge_exposes_total_correct_chars_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryTotalCorrectChars(self) -> int:" in code
        assert '_typing_history_summary().get("total_correct_chars")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(int, notify=typingHistorySummaryChanged)" in code

    def test_snapshot_holds_and_refreshes_total_correct_chars(self) -> None:
        code = _read(SNAPSHOT)
        assert "property int typingHistoryTotalCorrectChars: 0" in code
        assert (
            "typingHistoryTotalCorrectChars = appBridge.typingHistoryTotalCorrectChars;"
            in code
        )

    def test_page_passes_total_correct_chars_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryTotalCorrectChars: profileSnapshot.typingHistoryTotalCorrectChars"
            in code
        )


class TestCardsRenderTotalCorrectChars:
    def test_twelfth_card_after_average_accuracy_with_fallback(self) -> None:
        code = _read(CARDS)
        assert "property int typingHistoryTotalCorrectChars: 0" in code
        assert 'qsTr("总正确字数")' in code
        assert "ic_fluent_checkmark_20_regular" in code
        # 既有八卡顺序不动，总正确字数在总错误字数之后、模型末位。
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
        assert "appBridge.typingHistoryTotalCorrectChars" not in code

    def test_total_correct_chars_renders_as_plain_int_chars(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("总正确字数"), value: typingHistoryTotalCorrectChars, unit: qsTr("字")'
            in code
        )


class TestDocsReferencePhase59:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-265"
        assert "Phase 59-part1" in _read(ADR)
        assert "Phase 59-part1" in _read(ARCH)
        assert "ADR-265" in _read(ARCH)
