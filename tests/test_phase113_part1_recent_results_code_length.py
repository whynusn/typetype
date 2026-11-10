"""个人中心最近成绩表单场平均码长列（Phase 113-part1，见 ADR-373）。

缺口：历史记录自带单场平均码长 codeLength（注册表 history_key，
取值 ctx.stat.codeLength；TypingService.get_history_record 以
SessionStat 终值回填，见 ADR-299；网关 _normalize_record 以
_safe_float 归一，缺失 / 非法归一为 0.0），趋势图已在 Phase 76-part1
下发逐周期平均码长（各场 codeLength 原值的均值，见 ADR-299），但最近
成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长）仍无单场平均码长——同速度同键准同耗时同错字
同正确字同峰值速度同正确率同回改同退格同打词率同标顶同峰值击键
同最短码长的两场，要比较每字击键成本仍需逐行用击键总数除以字数
心算；平均码长与最短码长配对（平均 vs 单场最小，同速度 / 峰值速度
配对），单场内最佳码长与整场平均码长的差距亦无从一眼读出。

本轮：记录 codeLength 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“平均码长”列（表头末位、行末单元格），
单场 codeLength 原值 2 位小数、与峰值速度列同款无单位裸数显示，
缺失 / 非法 / 负值 / 0.0 显示侧以 "-" 兜底（0.0 是“无字场”哨兵）；
不是单场最短码长 peakCodeLength（键/字，见 ADR-371），也不是逐周期
平均码长 avgCodeLength（各场 codeLength 原值的均值，见 ADR-299）。
数值上 codeLength 等于击键总数 / 字数，但列是落库原值直显——与
正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见
ADR-283），不是显示侧反推。既有十七列顺序、取值、行高、斑马纹、
键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动。不联网、不启动 UI。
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
    / "373-phase113-part1-recent-results-code-length.md"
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


class TestGatewayRecordsCarrySessionCodeLength:
    def test_two_sessions_differing_in_code_length_distinguished(self) -> None:
        # 同速度同键准同耗时同错字同峰值速度同正确率同回改同退格同打词率
        # 同标顶同峰值击键同最短码长：两场除字数与击键总数外同高——平均
        # 码长即击键总数 / 字数（3.00 与 2.50 键/字），平均码长列把每字
        # 击键成本直接读出，不必逐行相除（与正确率列同款落库原值直显，
        # 见 ADR-283）。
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
                peakCodeLength=1.8,
                codeLength=3.0,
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
                keyStrokeCount=250,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                peakCodeLength=1.8,
                codeLength=2.5,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["wordTypingRate"] == records[1]["wordTypingRate"] == 40.0
        assert records[0]["biaoDingCount"] == records[1]["biaoDingCount"] == 3
        assert records[0]["peakKeyStroke"] == records[1]["peakKeyStroke"] == 6.2
        assert records[0]["peakCodeLength"] == records[1]["peakCodeLength"] == 1.8
        assert records[0]["codeLength"] == 2.5
        assert records[1]["codeLength"] == 3.0

    def test_missing_or_invalid_code_length_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 codeLength 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 原样保留（与峰值速度列同款，
        # 见 ADR-275），只由显示侧兜底，不在此断言。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, codeLength="bad"))
        gateway.append_record(_record(speed=80.0, codeLength=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0。
        assert [r["codeLength"] for r in records] == [0.0, 0.0, 0.0]

    def test_code_length_is_not_peak_code_length_or_peak_speed(self) -> None:
        # 平均码长不是单场最短码长、也不是峰值速度：单场平均码长 3.00
        # 键/字、单场最短码长 1.80 键/字、峰值速度 70.0 字/分
        # （见 ADR-299：平均码长是整场击键总数 / 字数；见 ADR-371：
        # 最短码长是单场内最短码长；见 ADR-275：峰值速度是单场内
        # 峰值速度，三者量纲与口径均不同）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, codeLength=3.0, peakSpeed=70.0, peakCodeLength=1.8)
        )
        records = gateway.get_records(50)
        assert records[0]["codeLength"] == 3.0
        assert records[0]["peakCodeLength"] == 1.8
        assert records[0]["peakSpeed"] == 70.0

    def test_records_order_newest_first_code_lengths_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(codeLength=2.5))
        gateway.append_record(_record(codeLength=1.8))
        gateway.append_record(_record(codeLength=2.0))
        records = gateway.get_records(50)
        assert [r["codeLength"] for r in records] == [2.0, 1.8, 2.5]
        assert round(sum(r["codeLength"] for r in records), 2) == 6.3

    def test_trend_avg_code_length_from_session_values(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 avgCodeLength 是周期内各场
        # codeLength 原值的均值（见 ADR-299），最近成绩表平均码长列是
        # 单场原值；单日两场时二者与单场原值满足均值 = 单场原值之和 /
        # 场次（无字场不计入，charNum 均为 100，见 ADR-299）。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 10),
        )
        gateway.append_record(_record(date="2026-11-10 10:00:00", codeLength=3.0))
        gateway.append_record(_record(date="2026-11-10 11:00:00", codeLength=2.0))
        trend = gateway.get_trend("day")
        assert trend[-1]["avgCodeLength"] == 2.5
        records = gateway.get_records(50)
        assert sorted(r["codeLength"] for r in records) == [2.0, 3.0]
        assert sum(r["codeLength"] for r in records) / 2 == trend[-1]["avgCodeLength"]


class TestRecentResultsRenderSessionCodeLength:
    def test_eighteen_headers_in_order_with_code_length_last(self) -> None:
        code = _read(RECENT)
        assert "id: hCodeLength" in code
        assert 'text: qsTr("平均码长")' in code
        # 既有十七列顺序不动，平均码长列在最短码长之后、表头末位。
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
            < code.index("id: hCodeLength")
        )

    def test_code_length_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hcl = code[code.index("id: hCodeLength") :]
        assert "Layout.preferredWidth: 70" in hcl[:400]
        assert "horizontalAlignment: Text.AlignRight" in hcl[:400]

    def test_code_length_format_two_decimals_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatCodeLength(value)" in code
        assert (
            'if (value === undefined || value === null || value <= 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(2);" in code

    def test_delegate_cell_reads_row_code_length_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatCodeLength(rowData.codeLength) : "-"' in code
        # 行末单元格：最短码长单元格仍在平均码长单元格之前。
        assert code.index("_formatPeakCodeLength(rowData.peakCodeLength)") < code.index(
            "_formatCodeLength(rowData.codeLength)"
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
        assert 'text: qsTr("最短码长")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 平均码长列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase113:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-373"
        assert "Phase 113-part1" in _read(ADR)
        assert "Phase 113-part1" in _read(ARCH)
        assert "ADR-373" in _read(ARCH)
