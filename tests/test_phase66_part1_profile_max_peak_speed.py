"""个人中心统计卡片最高峰值速度（Phase 66-part1，见 ADR-279）。

缺口：历史记录自带单场峰值速度 `peakSpeed`（单场内的峰值速度
`ctx.peaks.speed`，`_normalize_record` 以 `_safe_float` 归一），趋势图已在
Phase 64-part1 下发逐周期 `peakSpeed`（周期内各场峰值速度原值的最大值），
最近成绩表已在 Phase 65-part1 下发单场峰值速度列，但 `get_summary()`
只聚合速度 / 键准 / 字数 / 总耗时 / 总错误字数 / 总正确字数，从未聚合
全库最高峰值速度；个人中心九张卡片（今日字数 / 总字数 / 平均速度 /
最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数）只看
得到最高速度（各场 `speed` 原值的最大值），同最高速度不同峰值爆发的
两库在个人中心看不出差别——与 Phase 57 补齐统计卡片总错误字数的缺口
同款，只是位置在最高峰值速度（不是最高速度）。

本轮：`get_summary()` 新增 `max_peak_speed`（各场 `peakSpeed` 原值的
最大值，取整 1 位小数；缺失 / 非法 / 负值不计入，空库或无有效峰值
0.0，不由字数或总耗时反推，不是最高速度 `max_speed`）→ Bridge 新增
`typingHistoryMaxPeakSpeed` 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第十张卡片“最高峰值速度”，
在总正确字数之后、模型末位，数值 1 位小数、单位“字/分”，图标用字体
索引已有的 `ic_fluent_arrow_trending_20_regular`；既有九卡顺序、取值
与列数判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。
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
ADR = REPO_ROOT / "docs" / "decisions" / "279-phase66-profile-max-peak-speed.md"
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


class TestGatewaySummaryCarriesMaxPeakSpeed:
    def test_empty_library_reports_zero_max_peak_speed(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["max_peak_speed"] == 0.0
        assert summary["max_speed"] == 0.0

    def test_records_without_peak_speed_report_zero(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=80.0, charNum=100),
                    _record(speed=90.0, charNum=100),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["max_peak_speed"] == 0.0
        assert summary["max_speed"] == 90.0

    def test_max_peak_speed_is_max_of_session_peak_speeds(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed=100.0),
                    _record(speed=80.0, peakSpeed=200.5),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["max_peak_speed"] == 200.5
        assert isinstance(summary["max_peak_speed"], float)
        # 最高速度仍是各场 speed 原值的最大值，不是峰值速度。
        assert summary["max_speed"] == 80.0

    def test_max_peak_speed_rounded_to_one_decimal(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed=123.46),
                    _record(speed=60.0, peakSpeed=123.44),
                ]
            )
        )
        assert gateway.get_summary()["max_peak_speed"] == 123.5

    def test_missing_invalid_negative_fields_contribute_nothing(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed=150.0),
                    _record(speed=60.0),
                    _record(speed=60.0, peakSpeed="bad"),
                    _record(speed=60.0, peakSpeed=-5),
                    _record(speed=60.0, peakSpeed=None),
                ]
            )
        )
        assert gateway.get_summary()["max_peak_speed"] == 150.0

    def test_same_max_speed_different_max_peak_speed(self) -> None:
        # 鉴别例：两库各场 speed 同为 60.0，最高速度同为 60.0，
        # 但单场峰值速度 100 与 200 不同——卡片不再同高。
        low_peak = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(speed=60.0, peakSpeed=100.0)])
        ).get_summary()
        high_peak = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(speed=60.0, peakSpeed=200.0)])
        ).get_summary()
        assert low_peak["max_speed"] == high_peak["max_speed"] == 60.0
        assert low_peak["max_peak_speed"] == 100.0
        assert high_peak["max_peak_speed"] == 200.0

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(speed=60.0, peakSpeed=100.0)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS


class TestBridgeSnapshotPageWiring:
    def test_bridge_exposes_max_peak_speed_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryMaxPeakSpeed(self) -> float:" in code
        assert '_typing_history_summary().get("max_peak_speed")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(float, notify=typingHistorySummaryChanged)" in code

    def test_snapshot_holds_and_refreshes_max_peak_speed(self) -> None:
        code = _read(SNAPSHOT)
        assert "property real typingHistoryMaxPeakSpeed: 0" in code
        assert (
            "typingHistoryMaxPeakSpeed = appBridge.typingHistoryMaxPeakSpeed;" in code
        )

    def test_page_passes_max_peak_speed_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryMaxPeakSpeed: profileSnapshot.typingHistoryMaxPeakSpeed"
            in code
        )


class TestCardsRenderMaxPeakSpeed:
    def test_twelfth_card_after_average_accuracy_with_fallback(self) -> None:
        code = _read(CARDS)
        assert "property real typingHistoryMaxPeakSpeed: 0" in code
        assert 'qsTr("最高峰值速度")' in code
        assert "ic_fluent_arrow_trending_20_regular" in code
        # 既有九卡顺序不动，最高峰值速度在总正确字数之后、模型末位。
        assert code.index('qsTr("总正确字数")') < code.index('qsTr("最高峰值速度")')
        # Phase 67-part1 演进：平均正确率在最高峰值速度之后、模型末位。
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        # Phase 70-part1 演进：平均峰值速度在平均正确率之后、模型末位。
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert "appBridge.typingHistoryMaxPeakSpeed" not in code

    def test_max_peak_speed_renders_as_one_decimal_chars_per_minute(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("最高峰值速度"), value: typingHistoryMaxPeakSpeed.toFixed(1), unit: qsTr("字/分"), icon: "ic_fluent_arrow_trending_20_regular" }'
            in code
        )


class TestDocsReferencePhase66:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-279"
        assert "Phase 66-part1" in _read(ADR)
        assert "Phase 66-part1" in _read(ARCH)
        assert "ADR-279" in _read(ARCH)
