"""个人中心统计卡片平均正确率（Phase 67-part1，见 ADR-281）。

缺口：趋势图已在 Phase 55-part1 下发逐周期 `accuracy`（周期内正确字数 /
字数 × 100），最近成绩表有单场键准列，统计卡片有平均键准卡，但
`get_summary()` 从未聚合全库平均正确率；个人中心十张卡片（今日字数 /
总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 /
总正确字数 / 最高峰值速度）只看得到平均键准（击键准确率），看不到字符
正确率——同平均键准、同总字数、同总正确字数的两库（例如一场全对一场
全错 vs 两场各对九成），平均正确率不同却在卡片上同高；全库正确字数 /
总字数的比值虽可由总正确字数 / 总字数两卡心算，但那是全库比值，不是
各场正确率的均值，与 `average_speed` / `average_key_accuracy` 的
“各场原值取均值”口径也不一致——与 Phase 66 补齐统计卡片最高峰值速度
的缺口同款，只是位置在平均正确率（不是平均键准）。

本轮：`get_summary()` 新增 `average_accuracy`（各场正确率原值的均值，
取整 2 位小数；单场正确率 = 单场正确字数 / 单场字数 × 100，正确字数即
已归一的单场字数减错误字数、下限钳制为 0，字数为 0 的场不计入，空库或
无有效场 0.0，不由总正确字数 / 总字数反推，不是平均键准
`average_key_accuracy`）→ Bridge 新增 `typingHistoryAverageAccuracy`
属性 → ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards
新增第十一张卡片“平均正确率”，在最高峰值速度之后、模型末位，数值
1 位小数、单位“%”，图标用字体索引已有的
`ic_fluent_checkmark_circle_20_regular`；既有十卡顺序、取值与列数判定
不动；趋势图、最近成绩、导出、快照与明细载体均不动。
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
ADR = REPO_ROOT / "docs" / "decisions" / "281-phase67-profile-average-accuracy.md"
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


class TestGatewaySummaryCarriesAverageAccuracy:
    def test_empty_library_reports_zero_average_accuracy(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["average_accuracy"] == 0.0
        assert summary["average_key_accuracy"] == 0.0

    def test_zero_char_sessions_contribute_nothing(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(charNum=0, wrongNum=0),
                    _record(charNum=100, wrongNum=0),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["average_accuracy"] == 100.0
        assert summary["total_chars"] == 100

    def test_average_accuracy_is_mean_of_session_accuracies(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(charNum=100, wrongNum=10),
                    _record(charNum=100, wrongNum=0),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["average_accuracy"] == 95.0
        assert isinstance(summary["average_accuracy"], float)

    def test_average_accuracy_rounded_to_two_decimals(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=3, wrongNum=1)])
        )
        # 单场正确率 200/3 = 66.666…，取整 2 位小数。
        assert gateway.get_summary()["average_accuracy"] == 66.67

    def test_errors_beyond_chars_clamp_session_accuracy_to_zero(self) -> None:
        # 脏数据：错字数大于字数，单场正确字数钳制为 0，该场正确率为 0.0。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(charNum=100, wrongNum=150),
                    _record(charNum=100, wrongNum=0),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["average_accuracy"] == 50.0
        assert summary["total_correct_chars"] == 100

    def test_same_totals_different_average_accuracy(self) -> None:
        # 鉴别例：两库总字数 / 总正确字数完全相同（110 字 / 100 正确字，
        # 全库比值同为 90.91），但各场正确率的均值不同——卡片不再同高，
        # 平均正确率不是总正确字数 / 总字数反推。
        uneven = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(charNum=100, wrongNum=0),
                    _record(charNum=10, wrongNum=10),
                ]
            )
        ).get_summary()
        even = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(charNum=55, wrongNum=5),
                    _record(charNum=55, wrongNum=5),
                ]
            )
        ).get_summary()
        assert uneven["total_chars"] == even["total_chars"] == 110
        assert uneven["total_correct_chars"] == even["total_correct_chars"] == 100
        assert uneven["average_accuracy"] == 50.0
        assert even["average_accuracy"] == 90.91

    def test_average_accuracy_is_not_average_key_accuracy(self) -> None:
        # 同一场：键准 80.0（击键准确率），正确率 100.0（字符正确字数占比）。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [_record(charNum=100, wrongNum=0, keyAccuracy=80.0)]
            )
        )
        summary = gateway.get_summary()
        assert summary["average_accuracy"] == 100.0
        assert summary["average_key_accuracy"] == 80.0

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(charNum=100, wrongNum=10)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS


class TestBridgeSnapshotPageWiring:
    def test_bridge_exposes_average_accuracy_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryAverageAccuracy(self) -> float:" in code
        assert '_typing_history_summary().get("average_accuracy")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(float, notify=typingHistorySummaryChanged)" in code

    def test_snapshot_holds_and_refreshes_average_accuracy(self) -> None:
        code = _read(SNAPSHOT)
        assert "property real typingHistoryAverageAccuracy: 0" in code
        assert (
            "typingHistoryAverageAccuracy = appBridge.typingHistoryAverageAccuracy;"
            in code
        )

    def test_page_passes_average_accuracy_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryAverageAccuracy: profileSnapshot.typingHistoryAverageAccuracy"
            in code
        )


class TestCardsRenderAverageAccuracy:
    def test_twelfth_card_after_average_accuracy_with_fallback(self) -> None:
        code = _read(CARDS)
        assert "property real typingHistoryAverageAccuracy: 0" in code
        assert 'qsTr("平均正确率")' in code
        assert "ic_fluent_checkmark_circle_20_regular" in code
        # 既有十卡顺序不动，平均正确率在最高峰值速度之后、模型末位。
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        # Phase 70-part1 演进：平均峰值速度在平均正确率之后、模型末位。
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert "appBridge.typingHistoryAverageAccuracy" not in code

    def test_average_accuracy_renders_as_one_decimal_percent(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("平均正确率"), value: typingHistoryAverageAccuracy.toFixed(1), unit: qsTr("%"), icon: "ic_fluent_checkmark_circle_20_regular" }'
            in code
        )


class TestDocsReferencePhase67:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-281"
        assert "Phase 67-part1" in _read(ADR)
        assert "Phase 67-part1" in _read(ARCH)
        assert "ADR-281" in _read(ARCH)
