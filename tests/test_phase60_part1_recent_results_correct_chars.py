"""个人中心最近成绩表单场正确字数列（Phase 60-part1，见 ADR-267）。

缺口：历史记录自带单场字数 charNum 与单场错误字数 wrongNum
（网关 _normalize_record 以 _safe_int 归一），统计卡片已在
Phase 59-part1 下发总正确字数，趋势图已在 Phase 54-part1 下发
逐周期 correctChars，单字轨迹已在 Phase 35-part1 下发正确字数
折线图，但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 /
错字）仍无单场正确字数——同字数不同错字数的两场在最近成绩表
上只看得到错字列，正确字数仍需逐场心算，与 Phase 58 补齐该表
单场错字列的缺口同款，只是位置在最近成绩表的单场行
（ADR-265/266 明确列为后续候选）。

本轮：记录 charNum / wrongNum 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“正确字”列（表头末位、行末单元格），
单场正确字数由行内 charNum − wrongNum 派生、下限钳制为 0，
整数字数、单位“字”；缺失 / 非法 / 负值以 "-" 兜底。既有七列
顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动。
不联网、不启动 UI。
"""

from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
ADR = REPO_ROOT / "docs" / "decisions" / "267-phase60-recent-results-correct-chars.md"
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


class TestGatewayRecordsCarrySessionCorrectInputs:
    def test_records_keep_raw_session_chars_and_errors(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=100.0, time=300.0, charNum=100, wrongNum=1))
        gateway.append_record(
            _record(speed=100.0, time=300.0, charNum=100, wrongNum=25)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同字数同耗时不同错字数：两场前七列同高，正确字列
        # 一短一长（99 字与 75 字，派生口径见 ADR-267）。
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 300.0
        assert records[0]["wrongNum"] == 25
        assert records[1]["wrongNum"] == 1
        assert records[0]["charNum"] - records[0]["wrongNum"] == 75
        assert records[1]["charNum"] - records[1]["wrongNum"] == 99

    def test_missing_or_invalid_inputs_normalize_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, charNum="bad", wrongNum="bad"))
        gateway.append_record(_record(speed=80.0, charNum=None, wrongNum=None))
        gateway.append_record(_record(speed=80.0, charNum=-5, wrongNum=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回：首条 _record 默认 charNum=100（未传参），
        # 其余三条缺失 / 非法 / 负值归一为 0。
        assert [r["charNum"] for r in records] == [0, 0, 0, 100]
        assert [r["wrongNum"] for r in records] == [0, 0, 0, 0]

    def test_dirty_wrong_num_kept_raw_for_display_side_clamp(self) -> None:
        # 脏数据下错误字数仍为原值：单场 10 字却错 25 字时 wrongNum 为 25，
        # 不由字数减正确字数反推（与摘要 total_error_chars 同款口径，
        # 见 ADR-261）；显示侧 _formatCorrectChars 下限钳制为 0
        # （10 − 25 → 0 字，见下）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(charNum=10, wrongNum=25))
        assert gateway.get_records(50)[0]["wrongNum"] == 25
        code = _read(RECENT)
        assert "Math.max(c - w, 0)" in code


class TestRecentResultsRenderSessionCorrectChars:
    def test_correct_column_after_error_in_header(self) -> None:
        code = _read(RECENT)
        assert "id: hCorrect" in code
        assert 'text: qsTr("正确字")' in code
        # 既有七列顺序不动，正确字列在错字之后、表头末位。
        assert (
            code.index("id: hDate")
            < code.index("id: hSeg")
            < code.index("id: hSpeed")
            < code.index("id: hAcc")
            < code.index("id: hChars")
            < code.index("id: hTime")
            < code.index("id: hErr")
            < code.index("id: hCorrect")
        )
        assert "Layout.preferredWidth: 50" in code

    def test_correct_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hcorrect = code[code.index("id: hCorrect") :]
        assert "Layout.preferredWidth: 50" in hcorrect[:400]
        assert "horizontalAlignment: Text.AlignRight" in hcorrect[:400]

    def test_correct_chars_format_integer_clamp_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatCorrectChars(charNum, wrongNum)" in code
        assert (
            'if (charNum === undefined || charNum === null || charNum < 0) return "-";'
            in code
        )
        assert (
            'if (wrongNum === undefined || wrongNum === null || wrongNum < 0) return "-";'
            in code
        )
        assert "isNaN(c)" in code
        assert "isNaN(w)" in code
        assert "Math.max(c - w, 0)" in code
        assert 'return Math.trunc(Math.max(c - w, 0)) + qsTr("字");' in code

    def test_delegate_cell_reads_row_chars_and_errors_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatCorrectChars(rowData.charNum, rowData.wrongNum) : "-"'
            in code
        )
        # 行末单元格：错字单元格仍在正确字单元格之前。
        assert code.index("_formatErrorChars(rowData.wrongNum)") < code.index(
            "_formatCorrectChars(rowData.charNum, rowData.wrongNum)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 正确字列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase60:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-267"
        assert "Phase 60-part1" in _read(ADR)
        assert "Phase 60-part1" in _read(ARCH)
        assert "ADR-267" in _read(ARCH)
