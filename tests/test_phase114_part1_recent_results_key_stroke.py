"""个人中心最近成绩表单场击键列（Phase 114-part1，见 ADR-375）。

缺口：历史记录自带单场击键速率 keyStroke（注册表 history_key，
取值 ctx.stat.keyStroke；TypingService.get_history_record 以
SessionStat 终值回填，见 ADR-311；网关 _normalize_record 以
_safe_float 归一，缺失 / 非法归一为 0.0），趋势图已在 Phase 82-part1
下发逐周期平均击键（各场 keyStroke 原值的均值，见 ADR-311），但最近
成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长）仍无单场击键速率——同速度同键准
同耗时同错字同正确字同峰值速度同正确率同回改同退格同打词率同标顶
同峰值击键同最短码长同平均码长的两场，要比较整场敲键节奏仍需逐行
用击键总数除以耗时心算；击键与峰值击键配对（平均 vs 单场峰值，
同速度 / 峰值速度配对），整场平均敲键速率与单场内最佳时刻的差距
亦无从一眼读出。

本轮：记录 keyStroke 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“击键”列（表头末位、行末单元格），
单场 keyStroke 原值 1 位小数、与峰值速度列同款无单位裸数显示，
缺失 / 非法 / 负值显示侧以 "-" 兜底（0.0 可直显：time 为 0 的场
记 0.0 是落库值本身，与速度同款，见 ADR-259）；
不是单场击键总数 keyStrokeCount（次，见 ADR-359），也不是单场
峰值击键 peakKeyStroke（键/秒，见 ADR-369）或逐周期平均击键
avgKeyStroke（各场 keyStroke 原值的均值，见 ADR-311）。
数值上 keyStroke 等于击键总数 / 耗时、亦等于平均码长 × 速度 / 60，
但列是落库原值直显——与正确率列同款（正确率亦由 charNum / wrongNum
派生仍独立成列，见 ADR-283），不是显示侧反推。既有十八列顺序、取值、
行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、
导出、快照与明细载体均不动。不联网、不启动 UI。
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
    REPO_ROOT / "docs" / "decisions" / "375-phase114-part1-recent-results-key-stroke.md"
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


class TestGatewayRecordsCarrySessionKeyStroke:
    def test_two_sessions_differing_in_key_stroke_distinguished(self) -> None:
        # 同速度同键准同耗时同错字同峰值速度同正确率同回改同退格同打词率
        # 同标顶同峰值击键同最短码长：两场除击键总数与平均码长外同高——
        # 击键即击键总数 / 耗时（5.0 与 4.0 键/秒），击键列把整场敲键
        # 节奏直接读出，不必逐行相除（与正确率列同款落库原值直显，
        # 见 ADR-283）。数值耦合不回避：两场平均码长亦不同（3.00 与
        # 2.40 键/字），因 keyStroke = 平均码长 × 速度 / 60，见 ADR-375。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(
                speed=100.0,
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
                keyStroke=5.0,
            )
        )
        gateway.append_record(
            _record(
                speed=100.0,
                keyAccuracy=90.0,
                charNum=100,
                time=60.0,
                wrongNum=5,
                peakSpeed=70.0,
                keyStrokeCount=240,
                correctionCount=5,
                backspaceCount=10,
                wordTypingRate=40.0,
                biaoDingCount=3,
                peakKeyStroke=6.2,
                peakCodeLength=1.8,
                codeLength=2.4,
                keyStroke=4.0,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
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
        assert records[0]["codeLength"] == 2.4
        assert records[1]["codeLength"] == 3.0
        assert records[0]["keyStrokeCount"] == 240
        assert records[1]["keyStrokeCount"] == 300
        assert records[0]["keyStroke"] == 4.0
        assert records[1]["keyStroke"] == 5.0

    def test_missing_or_invalid_key_stroke_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 keyStroke 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 原样保留（与峰值速度列同款，
        # 见 ADR-275），只由显示侧兜底，不在此断言。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, keyStroke="bad"))
        gateway.append_record(_record(speed=80.0, keyStroke=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0。
        assert [r["keyStroke"] for r in records] == [0.0, 0.0, 0.0]

    def test_key_stroke_is_not_peak_key_stroke_or_key_stroke_count(self) -> None:
        # 击键不是单场峰值击键、也不是击键总数：单场击键 5.0 键/秒、
        # 单场峰值击键 6.2 键/秒、击键总数 300 次
        # （见 ADR-311：击键是整场击键速率 key_stroke_count / time；
        # 见 ADR-369：峰值击键是单场内峰值击键速率；见 ADR-359：
        # 击键总数是单场敲键总次数，三者量纲与口径均不同）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=100.0, keyStroke=5.0, peakKeyStroke=6.2, keyStrokeCount=300)
        )
        records = gateway.get_records(50)
        assert records[0]["keyStroke"] == 5.0
        assert records[0]["peakKeyStroke"] == 6.2
        assert records[0]["keyStrokeCount"] == 300

    def test_records_order_newest_first_key_strokes_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(keyStroke=4.0))
        gateway.append_record(_record(keyStroke=5.0))
        gateway.append_record(_record(keyStroke=4.5))
        records = gateway.get_records(50)
        assert [r["keyStroke"] for r in records] == [4.5, 5.0, 4.0]
        assert round(sum(r["keyStroke"] for r in records), 2) == 13.5

    def test_trend_avg_key_stroke_from_session_values(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 avgKeyStroke 是周期内各场
        # keyStroke 原值的均值（见 ADR-311），最近成绩表击键列是
        # 单场原值；单日两场时二者与单场原值满足均值 = 单场原值之和 /
        # 场次（0.0 计入均值——time 为 0 的场 keyStroke 记 0.0 是落库值
        # 本身，见 ADR-259；本例两场均为非零场）。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 10),
        )
        gateway.append_record(_record(date="2026-11-10 10:00:00", keyStroke=5.0))
        gateway.append_record(_record(date="2026-11-10 11:00:00", keyStroke=4.0))
        trend = gateway.get_trend("day")
        assert trend[-1]["avgKeyStroke"] == 4.5
        records = gateway.get_records(50)
        assert sorted(r["keyStroke"] for r in records) == [4.0, 5.0]
        assert sum(r["keyStroke"] for r in records) / 2 == trend[-1]["avgKeyStroke"]


class TestRecentResultsRenderSessionKeyStroke:
    def test_nineteen_headers_in_order_with_key_stroke_last(self) -> None:
        code = _read(RECENT)
        assert "id: hKeyStroke" in code
        assert 'text: qsTr("击键")' in code
        # 既有十八列顺序不动，击键列在平均码长之后、表头末位。
        # 注意 "id: hKeyStroke" 是 "id: hKeyStrokeCount" 的前缀，表头 id
        # 须以换行锚定，否则 index 会命中第十一列击键总数。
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
            < code.index("id: hKeyStroke\n")
        )

    def test_key_stroke_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hks = code[code.index("id: hKeyStroke\n") :]
        assert "Layout.preferredWidth: 70" in hks[:400]
        assert "horizontalAlignment: Text.AlignRight" in hks[:400]

    def test_key_stroke_format_one_decimal_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatKeyStroke(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(1);" in code

    def test_delegate_cell_reads_row_key_stroke_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatKeyStroke(rowData.keyStroke) : "-"' in code
        # 行末单元格：平均码长单元格仍在击键单元格之前。
        assert code.index("_formatCodeLength(rowData.codeLength)") < code.index(
            "_formatKeyStroke(rowData.keyStroke)"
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
        assert 'text: qsTr("平均码长")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 击键列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase114:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-375"
        assert "Phase 114-part1" in _read(ADR)
        assert "Phase 114-part1" in _read(ARCH)
        assert "ADR-375" in _read(ARCH)
