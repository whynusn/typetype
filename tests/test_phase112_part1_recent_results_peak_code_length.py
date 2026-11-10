"""个人中心最近成绩表单场最短码长列（Phase 112-part1，见 ADR-371）。

缺口：历史记录自带单场最短码长 peakCodeLength（注册表 history_key，
取值 ctx.peaks.code_length；TypingService.get_history_record 以
TypingState 运行时峰值回填，见 typing_events.py PeaksUpdated；网关
_normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0），
趋势图已在 Phase 78 / 79-part1 下发逐周期峰值 / 平均峰值码长
（各场 peakCodeLength 原值的最小值 / 均值，见 ADR-303/305），但最近
成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键）仍无单场最短码长——同速度同键准同字数同耗时同错字同正确字
同峰值速度同正确率同击键总数同回改同退格同打词率同标顶同峰值击键的
两场在最近成绩表上完全同高，单场最短码长仍需逐场心算，与 Phase 51 /
58 / 60 / 65 / 68 / 106 / 107 / 108 / 109 / 110 / 111 补齐该表单场耗时 /
错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 /
标顶 / 峰值击键列的缺口同款，只是位置在最近成绩表的单场行（ADR-363
曾把峰值击键与最短码长列为“派生量”而不予立项，峰值击键已由 ADR-369
订正，最短码长由 ADR-371 订正）。

本轮：记录 peakCodeLength 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“最短码长”列（表头末位、行末单元格），
单场 peakCodeLength 原值 2 位小数、与峰值速度列同款无单位裸数显示，
缺失 / 非法 / 负值 / 0.0 显示侧以 "-" 兜底（0.0 是“峰值未出现”哨兵）；
不是整场平均码长 codeLength（键/字，见 ADR-313），也不是逐周期峰值
码长 peakCodeLength（各场 peakCodeLength 原值的最小值，见 ADR-303）。
既有十六列顺序、取值、行高、斑马纹、键准着色、右键复制、
无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。
不联网、不启动 UI。
"""

from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = (
    REPO_ROOT
    / "docs"
    / "decisions"
    / "371-phase112-part1-recent-results-peak-code-length.md"
)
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
    record = {"date": "2026-11-10 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestGatewayRecordsCarrySessionPeakCodeLength:
    def test_same_sixteen_columns_different_peak_code_lengths_distinguished(
        self,
    ) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=60.0,
                keyAccuracy=90.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=300,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                codeLength=3.0,
                peakCodeLength=1.8,
            )
        )
        gateway.append_record(
            _record(
                speed=60.0,
                keyAccuracy=90.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=300,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                codeLength=3.0,
                peakCodeLength=2.5,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同键准同字数同耗时同错字同峰值速度同击键总数同回改同退格
        # 同打词率同标顶同峰值击键：两场前十六列同高，最短码长列一高一低
        # （1.80 与 2.50 键/字；整场平均码长均为 300/100 = 3.00 键/字，
        # 开局打词一场 running 最小值低于码长平稳一场，与趋势峰值码长
        # 同款字段、不同聚合，见 ADR-303）。
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["keyStrokeCount"] == records[1]["keyStrokeCount"] == 300
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["biaoDingCount"] == records[1]["biaoDingCount"] == 3
        assert records[0]["peakKeyStroke"] == records[1]["peakKeyStroke"] == 6.2
        assert records[0]["codeLength"] == records[1]["codeLength"] == 3.0
        assert records[0]["peakCodeLength"] == 2.5
        assert records[1]["peakCodeLength"] == 1.8

    def test_missing_or_invalid_peak_code_length_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 peakCodeLength 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 原样保留（与峰值速度列同款，
        # 见 ADR-275），只由显示侧兜底，不在此断言。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, peakCodeLength="bad"))
        gateway.append_record(_record(speed=80.0, peakCodeLength=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0。
        assert [r["peakCodeLength"] for r in records] == [0.0, 0.0, 0.0]

    def test_peak_code_length_is_not_code_length_or_peak_speed(self) -> None:
        # 最短码长不是整场平均码长、也不是峰值速度：单场最短码长 1.80
        # 键/字、整场平均码长 3.00 键/字、峰值速度 70.0 字/分
        # （见 ADR-303：最短码长是单场内最短码长；见 ADR-313：
        # 整场平均码长是击键总数 / 字数；见 ADR-275：峰值速度是单场内
        # 峰值速度，三者量纲与口径均不同）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, codeLength=3.0, peakSpeed=70.0, peakCodeLength=1.8)
        )
        records = gateway.get_records(50)
        assert records[0]["peakCodeLength"] == 1.8
        assert records[0]["codeLength"] == 3.0
        assert records[0]["peakSpeed"] == 70.0

    def test_records_order_newest_first_peak_code_lengths_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(peakCodeLength=2.5))
        gateway.append_record(_record(peakCodeLength=1.8))
        gateway.append_record(_record(peakCodeLength=2.0))
        records = gateway.get_records(50)
        assert [r["peakCodeLength"] for r in records] == [2.0, 1.8, 2.5]
        assert round(sum(r["peakCodeLength"] for r in records), 2) == 6.3

    def test_trend_peak_and_avg_peak_code_length_from_session_values(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 peakCodeLength /
        # avgPeakCodeLength 是周期内各场原值的最小值 / 均值（见 ADR-303 /
        # 305），最近成绩表最短码长列是单场原值；单日两场时二者与单场原值
        # 满足峰值 = 单场原值最小值、均值 = 单场原值之和 / 场次。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 10),
        )
        gateway.append_record(_record(date="2026-11-10 10:00:00", peakCodeLength=1.8))
        gateway.append_record(_record(date="2026-11-10 11:00:00", peakCodeLength=2.5))
        trend = gateway.get_trend("day")
        assert trend[-1]["peakCodeLength"] == 1.8
        assert trend[-1]["avgPeakCodeLength"] == 2.15
        records = gateway.get_records(50)
        assert min(r["peakCodeLength"] for r in records) == trend[-1]["peakCodeLength"]


class TestRecentResultsRenderSessionPeakCodeLength:
    def test_seventeen_headers_in_order_with_peak_code_length_last(self) -> None:
        code = _read(RECENT)
        assert "id: hPeakCodeLength" in code
        assert 'text: qsTr("最短码长")' in code
        # 既有十六列顺序不动，最短码长列在峰值击键之后、表头末位。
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
            < code.index("id: hKeyStrokeCount")
            < code.index("id: hCorrectionCount")
            < code.index("id: hBackspaceCount")
            < code.index("id: hWordTypingRate")
            < code.index("id: hBiaoDingCount")
            < code.index("id: hPeakKeyStroke")
            < code.index("id: hPeakCodeLength")
        )

    def test_peak_code_length_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hpk = code[code.index("id: hPeakCodeLength") :]
        assert "Layout.preferredWidth: 70" in hpk[:400]
        assert "horizontalAlignment: Text.AlignRight" in hpk[:400]

    def test_peak_code_length_format_two_decimals_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatPeakCodeLength(value)" in code
        assert (
            'if (value === undefined || value === null || value <= 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(2);" in code

    def test_delegate_cell_reads_row_peak_code_length_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatPeakCodeLength(rowData.peakCodeLength) : "-"'
            in code
        )
        # 行末单元格：峰值击键单元格仍在最短码长单元格之前。
        assert code.index("_formatPeakKeyStroke(rowData.peakKeyStroke)") < code.index(
            "_formatPeakCodeLength(rowData.peakCodeLength)"
        )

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
        assert 'text: qsTr("峰值速度")' in code
        assert 'text: qsTr("正确率")' in code
        assert 'text: qsTr("击键总数")' in code
        assert 'text: qsTr("回改")' in code
        assert 'text: qsTr("退格")' in code
        assert 'text: qsTr("打词率")' in code
        assert 'text: qsTr("标顶")' in code
        assert 'text: qsTr("峰值击键")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 最短码长列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase112:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-371"
        assert "Phase 112-part1" in _read(ADR)
        assert "Phase 112-part1" in _read(ARCH)
        assert "ADR-371" in _read(ARCH)
