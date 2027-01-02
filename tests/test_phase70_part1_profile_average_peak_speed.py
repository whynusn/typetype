"""个人中心统计卡片平均峰值速度（Phase 70-part1，见 ADR-287）。

缺口：历史记录自带单场峰值速度 `peakSpeed`（单场内的峰值速度
`ctx.peaks.speed`，`_normalize_record` 以 `_safe_float` 归一），
`get_summary()` 已在 Phase 66-part1 下发最高峰值速度
（各场 `peakSpeed` 原值的最大值），趋势图已在 Phase 69-part1 下发
逐周期 `avgPeakSpeed`（周期内各场峰值速度原值的均值），但统计卡片
十一张（今日字数 / 总字数 / 平均速度 / 最高速度 / 平均键准 /
总场次 / 总耗时 / 总错误字数 / 总正确字数 / 最高峰值速度 /
平均正确率）只看得到最高峰值速度（各场 `peakSpeed` 原值的最大值），
同最高峰值速度不同各场峰值典型爆发水平的两库在个人中心看不出差别
（例如两库各场 `speed` 同为 60.0、最高峰值速度同为 200.0，一库两场
峰值 100 与 200、一库一场峰值 200，最高峰值速度卡片同高，典型爆发
150.0 与 200.0 仍需进趋势图或逐场心算）——与 Phase 69 补齐趋势图
平均峰值速度的缺口同款，只是位置在统计卡片（不是趋势图）。

本轮：`get_summary()` 新增 `average_peak_speed`（各场 `peakSpeed`
原值的均值，取整 1 位小数；缺失 / 非法 / 负值不计入，空库或无有效峰值
0.0，不由字数或总耗时反推，不是最高峰值速度 `max_peak_speed`）→
Bridge 新增 `typingHistoryAveragePeakSpeed` 属性 → ProfileSnapshot
同步 → ProfilePage 下发 → ProfileStatsCards 新增第十二张卡片
“平均峰值速度”，在平均正确率之后、模型末位，数值 1 位小数、单位
“字/分”，图标复用字体索引已有的
`ic_fluent_arrow_trending_20_regular`（与最高峰值速度卡片同款，
峰值速度量纲，不另设专标）；既有十一卡顺序、取值与列数判定不动；
趋势图、最近成绩、导出、快照与明细载体均不动。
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
ADR = REPO_ROOT / "docs" / "decisions" / "287-phase70-profile-average-peak-speed.md"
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
    # Phase 70-part1：摘要键集随平均峰值速度下发而扩为十一项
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
    # Phase 70-part1：卡片随平均峰值速度下发而扩为十二张（见 ADR-287），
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
    record = {"date": "2026-11-07 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestGatewaySummaryCarriesAveragePeakSpeed:
    def test_empty_library_reports_zero_average_peak_speed(self) -> None:
        summary = TypingHistoryGateway(InMemoryTypingHistoryStore([])).get_summary()
        assert summary["average_peak_speed"] == 0.0
        assert summary["max_peak_speed"] == 0.0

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
        assert summary["average_peak_speed"] == 0.0
        assert summary["max_peak_speed"] == 0.0
        assert summary["max_speed"] == 90.0

    def test_average_peak_speed_is_mean_of_session_peak_speeds(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed=100.0),
                    _record(speed=80.0, peakSpeed=200.0),
                ]
            )
        )
        summary = gateway.get_summary()
        assert summary["average_peak_speed"] == 150.0
        assert isinstance(summary["average_peak_speed"], float)
        # 最高峰值速度仍是各场 peakSpeed 原值的最大值，不是均值。
        assert summary["max_peak_speed"] == 200.0
        # 最高速度仍是各场 speed 原值的最大值，不是峰值速度。
        assert summary["max_speed"] == 80.0

    def test_average_peak_speed_rounded_to_one_decimal(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed=123.46),
                ]
            )
        )
        assert gateway.get_summary()["average_peak_speed"] == 123.5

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
        assert gateway.get_summary()["average_peak_speed"] == 150.0

    def test_only_invalid_peak_speeds_report_zero(self) -> None:
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed="bad"),
                    _record(speed=60.0, peakSpeed=-5),
                ]
            )
        )
        assert gateway.get_summary()["average_peak_speed"] == 0.0

    def test_same_max_peak_speed_different_average_peak_speed(self) -> None:
        # 鉴别例：两库最高峰值速度同为 200.0，但各场峰值分布不同——
        # 一库两场峰值 100 与 200、一库一场峰值 200，卡片不再同高。
        low_avg = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    _record(speed=60.0, peakSpeed=100.0),
                    _record(speed=60.0, peakSpeed=200.0),
                ]
            )
        ).get_summary()
        high_avg = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(speed=60.0, peakSpeed=200.0)])
        ).get_summary()
        assert low_avg["max_peak_speed"] == high_avg["max_peak_speed"] == 200.0
        assert low_avg["average_peak_speed"] == 150.0
        assert high_avg["average_peak_speed"] == 200.0

    def test_average_peak_speed_not_derived_from_speed(self) -> None:
        # 平均峰值速度不由平均速度反推：单场 speed 200.0、peakSpeed
        # 100.0——摘要 average_speed 200.0，average_peak_speed 仍为 100.0。
        gateway = self._gateway([_record(speed=200.0, peakSpeed=100.0)])
        summary = gateway.get_summary()
        assert summary["average_speed"] == 200.0
        assert summary["average_peak_speed"] == 100.0

    def test_summary_keys_exactly_eleven_with_average_peak_speed_last(self) -> None:
        summary = TypingHistoryGateway(
            InMemoryTypingHistoryStore([_record(speed=60.0, peakSpeed=100.0)])
        ).get_summary()
        assert list(summary.keys()) == SUMMARY_KEYS

    @staticmethod
    def _gateway(records):
        return TypingHistoryGateway(InMemoryTypingHistoryStore(records))


class TestBridgeSnapshotPageWiring:
    def test_bridge_exposes_average_peak_speed_property(self) -> None:
        code = _read(BRIDGE)
        assert "def typingHistoryAveragePeakSpeed(self) -> float:" in code
        assert '_typing_history_summary().get("average_peak_speed")' in code
        assert "self._typing_history_gateway.get_summary()" in code
        assert "Property(float, notify=typingHistorySummaryChanged)" in code

    def test_snapshot_holds_and_refreshes_average_peak_speed(self) -> None:
        code = _read(SNAPSHOT)
        assert "property real typingHistoryAveragePeakSpeed: 0" in code
        assert (
            "typingHistoryAveragePeakSpeed = appBridge.typingHistoryAveragePeakSpeed;"
            in code
        )

    def test_page_passes_average_peak_speed_to_cards(self) -> None:
        code = _read(PAGE)
        assert (
            "typingHistoryAveragePeakSpeed: profileSnapshot.typingHistoryAveragePeakSpeed"
            in code
        )


class TestCardsRenderAveragePeakSpeed:
    def test_twelfth_card_after_average_accuracy_with_fallback(self) -> None:
        code = _read(CARDS)
        assert "property real typingHistoryAveragePeakSpeed: 0" in code
        assert 'qsTr("平均峰值速度")' in code
        assert "ic_fluent_arrow_trending_20_regular" in code
        # 既有十一卡顺序不动，平均峰值速度在平均正确率之后、模型末位。
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为既有十一卡 + 平均峰值速度末位"
        )
        assert "appBridge.typingHistoryAveragePeakSpeed" not in code

    def test_average_peak_speed_renders_as_one_decimal_chars_per_minute(self) -> None:
        code = _read(CARDS)
        assert (
            '{ label: qsTr("平均峰值速度"), value: typingHistoryAveragePeakSpeed.toFixed(1), unit: qsTr("字/分"), icon: "ic_fluent_arrow_trending_20_regular" }'
            in code
        )


class TestDocsReferencePhase70:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-287"
        assert "Phase 70-part1" in _read(ADR)
        assert "Phase 70-part1" in _read(ARCH)
        assert "ADR-287" in _read(ARCH)
