"""个人中心最近成绩表单场错误字数列（Phase 58-part1，见 ADR-263）。

缺口：历史记录自带单场错误字数 wrongNum（网关 _normalize_record
以 _safe_int 归一），统计卡片已在 Phase 57-part1 下发总错误字数，
趋势图已在 Phase 53-part1 下发逐周期 errorChars，但最近成绩表
（日期 / 段 / 速度 / 键准 / 字数 / 耗时）仍无单场错误字数——同速度
同字数同耗时不同错字数的两场在最近成绩表上看不出差别，与
Phase 51 补齐该表单场耗时的缺口同款，只是位置在最近成绩表的
单场行（ADR-261/262 明确列为后续候选）。

本轮：记录 wrongNum 经网关归一化已在最近 50 条记录里（Bridge /
快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“错字”列（表头末位、行末单元格），
整数字数、单位“字”；缺失 / 非法 / 负值以 "-" 兜底。既有六列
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
ADR = REPO_ROOT / "docs" / "decisions" / "263-phase58-recent-results-error-chars.md"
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
    record = {"date": "2026-11-05 10:00:00", "charNum": 100}
    record.update(fields)
    return record


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class TestGatewayRecordsCarrySessionErrorChars:
    def test_records_keep_raw_session_wrong_num(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=100.0, time=300.0, charNum=500, wrongNum=10)
        )
        gateway.append_record(
            _record(speed=100.0, time=300.0, charNum=500, wrongNum=50)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同字数同耗时不同错字数：两场前五列同高，错字列一短一长。
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["charNum"] == records[1]["charNum"] == 500
        assert records[0]["time"] == records[1]["time"] == 300.0
        assert records[0]["wrongNum"] == 50
        assert records[1]["wrongNum"] == 10

    def test_missing_or_invalid_wrong_num_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, wrongNum="bad"))
        gateway.append_record(_record(speed=80.0, wrongNum=None))
        gateway.append_record(_record(speed=80.0, wrongNum=-5))
        records = gateway.get_records(50)
        assert [r["wrongNum"] for r in records] == [0, 0, 0, 0]

    def test_wrong_num_is_raw_value_not_derived_from_chars(self) -> None:
        # 脏数据下错误字数仍为原值：单场 10 字却错 25 字时 wrongNum 为 25，
        # 不由字数减正确字数反推（与摘要 total_error_chars 同款口径，见 ADR-261）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(charNum=10, wrongNum=25))
        assert gateway.get_records(50)[0]["wrongNum"] == 25


class TestRecentResultsRenderSessionErrorChars:
    def test_error_column_after_time_in_header(self) -> None:
        code = _read(RECENT)
        assert "id: hErr" in code
        assert 'text: qsTr("错字")' in code
        # 既有六列顺序不动，错字列在耗时之后、表头末位。
        assert (
            code.index("id: hDate")
            < code.index("id: hSeg")
            < code.index("id: hSpeed")
            < code.index("id: hAcc")
            < code.index("id: hChars")
            < code.index("id: hTime")
            < code.index("id: hErr")
        )
        assert "Layout.preferredWidth: 50" in code

    def test_error_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        herr = code[code.index("id: hErr") :]
        assert "Layout.preferredWidth: 50" in herr[:400]
        assert "horizontalAlignment: Text.AlignRight" in herr[:400]

    def test_error_chars_format_integer_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatErrorChars(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("字");' in code

    def test_delegate_cell_reads_row_wrong_num_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatErrorChars(rowData.wrongNum) : "-"' in code
        # 行末单元格：耗时单元格仍在错字单元格之前。
        assert code.index("_formatSessionTime(rowData.time)") < code.index(
            "_formatErrorChars(rowData.wrongNum)"
        )

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        assert 'text: qsTr("日期")' in code
        assert 'text: qsTr("段")' in code
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("键准")' in code
        assert 'text: qsTr("字数")' in code
        assert 'text: qsTr("耗时")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 错字列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase58:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-263"
        assert "Phase 58-part1" in _read(ADR)
        assert "Phase 58-part1" in _read(ARCH)
        assert "ADR-263" in _read(ARCH)
