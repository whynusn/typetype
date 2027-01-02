"""个人中心最近成绩表单场峰值速度列（Phase 65-part1，见 ADR-277）。

缺口：历史记录自带单场峰值速度 peakSpeed（单场内的峰值速度
ctx.peaks.speed，网关 _normalize_record 以 _safe_float 归一，
缺失 / 非法归一为 0.0），趋势图已在 Phase 64-part1 下发逐周期
peakSpeed（周期内各场 peakSpeed 原值的最大值），但最近成绩表
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字）仍无
单场峰值速度——同速度同字数同耗时同错字数的两场在最近成绩表
上只看得到速度列，单场内瞬时峰值仍需逐场心算，与 Phase 51 /
58 / 60 补齐该表单场耗时 / 错字 / 正确字列的缺口同款，只是位置
在最近成绩表的单场行（ADR-275/276 明确列为后续候选）。

本轮：记录 peakSpeed 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“峰值速度”列（表头末位、行末单元格），
单场峰值速度读逐场 peakSpeed 原值、数值 1 位小数，与速度列同款
无单位裸数显示、柱色主色（速率量纲）；缺失 / 非法 / 负值以 "-"
兜底。既有八列顺序、取值、行高、斑马纹、键准着色、右键复制、
无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。
不联网、不启动 UI。
"""

from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "277-phase65-recent-results-peak-speed.md"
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
    record = {"date": "2026-11-06 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestGatewayRecordsCarrySessionPeakSpeed:
    def test_records_keep_raw_session_peak_speed(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, time=300.0, charNum=100, peakSpeed=120.0)
        )
        gateway.append_record(
            _record(speed=60.0, time=300.0, charNum=100, peakSpeed=150.0)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同字数同耗时：两场前八列同高，峰值速度列一短一长
        # （150.0 与 120.0，直读原值，见 ADR-277）。
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 300.0
        assert records[0]["peakSpeed"] == 150.0
        assert records[1]["peakSpeed"] == 120.0

    def test_missing_or_invalid_peak_speed_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, peakSpeed="bad"))
        gateway.append_record(_record(speed=80.0, peakSpeed=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：首条 _record 默认不含 peakSpeed，
        # 其余两条缺失 / 非法归一为 0.0。
        assert [r["peakSpeed"] for r in records] == [0.0, 0.0, 0.0]

    def test_negative_peak_speed_kept_by_gateway_guarded_by_formatter(self) -> None:
        # 负值不在网关层归零：归一化只接非法/缺失，显示侧
        # _formatPeakSpeed 的 value < 0 分支兜底 "-"（见下，与单场
        # time 同款“负值由显示侧兜底”，见 Phase 51 收口）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0, peakSpeed=-30.0))
        assert gateway.get_records(50)[0]["peakSpeed"] == -30.0
        code = _read(RECENT)
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )

    def test_peak_speed_is_not_max_speed(self) -> None:
        # 峰值速度不是最高速度：两场速度同为 60.0、峰值 100 与 200，
        # 速度列同高、峰值速度列不同高（见 ADR-271/275）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=60.0, peakSpeed=100.0))
        gateway.append_record(_record(speed=60.0, peakSpeed=200.0))
        records = gateway.get_records(50)
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["peakSpeed"] == 200.0
        assert records[1]["peakSpeed"] == 100.0

    def test_records_order_newest_first_peak_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=50.0, peakSpeed=90.0))
        gateway.append_record(_record(speed=60.0, peakSpeed=130.0))
        gateway.append_record(_record(speed=70.0, peakSpeed=110.0))
        records = gateway.get_records(50)
        assert [r["peakSpeed"] for r in records] == [110.0, 130.0, 90.0]

    def test_trend_peak_speed_uses_same_record_field(self) -> None:
        # 同一记录字段、不同聚合粒度：趋势逐周期 peakSpeed 是各场
        # peakSpeed 原值的最大值（见 ADR-275），最近成绩表峰值速度列
        # 是单场原值直读；同日三场 peakSpeed 100/200/150 时趋势当日
        # peakSpeed 为 200.0、maxSpeed 仍由各场 speed 决定。
        from datetime import date

        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 6),
        )
        gateway.append_record(
            _record(date="2026-11-06 10:00:00", speed=60.0, peakSpeed=100.0)
        )
        gateway.append_record(
            _record(date="2026-11-06 11:00:00", speed=90.0, peakSpeed=200.0)
        )
        gateway.append_record(
            _record(date="2026-11-06 12:00:00", speed=120.0, peakSpeed=150.0)
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["peakSpeed"] == 200.0
        assert trend[-1]["maxSpeed"] == 120.0
        records = gateway.get_records(50)
        assert [r["peakSpeed"] for r in records] == [150.0, 200.0, 100.0]


class TestRecentResultsRenderSessionPeakSpeed:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        code = _read(RECENT)
        assert "id: hPeak" in code
        assert 'text: qsTr("峰值速度")' in code
        assert "id: hAccuracy" in code
        assert 'text: qsTr("正确率")' in code
        # 既有九列顺序不动，正确率列在峰值速度之后、表头末位。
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

    def test_peak_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hpeak = code[code.index("id: hPeak") :]
        assert "Layout.preferredWidth: 70" in hpeak[:400]
        assert "horizontalAlignment: Text.AlignRight" in hpeak[:400]

    def test_peak_speed_format_one_decimal_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatPeakSpeed(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(1);" in code

    def test_delegate_cell_reads_row_peak_speed_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatPeakSpeed(rowData.peakSpeed) : "-"' in code
        # 行末单元格：正确字单元格仍在峰值速度单元格之前。
        assert code.index(
            "_formatCorrectChars(rowData.charNum, rowData.wrongNum)"
        ) < code.index("_formatPeakSpeed(rowData.peakSpeed)")

    def test_peak_speed_cell_uses_primary_color(self) -> None:
        # 峰值速度是速率量纲，柱色主色，与速度列同款（见 ADR-275
        # 趋势图峰值速度系列柱色主色）：峰值速度单元格的 color 在
        # 其 text 行之前，取正确字单元格到峰值速度单元格之间的
        # 片段断言。
        code = _read(RECENT)
        correct = code.index("_formatCorrectChars(rowData.charNum, rowData.wrongNum)")
        peak = code.index("_formatPeakSpeed(rowData.peakSpeed)")
        # ADR-809：主色文字迁 textAccentColor（悬停底 primary 4.33:1 不过 AA）
        assert "textAccentColor" in code[correct:peak]

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        assert 'text: qsTr("日期")' in code
        assert 'text: qsTr("段")' in code
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("键准")' in code
        assert 'text: qsTr("字数")' in code
        assert 'text: qsTr("耗时")' in code
        assert 'text: qsTr("错字")' in code
        assert 'text: qsTr("正确字")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        # 峰值速度列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase65:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-277"
        assert "Phase 65-part1" in _read(ADR)
        assert "Phase 65-part1" in _read(ARCH)
        assert "ADR-277" in _read(ARCH)
