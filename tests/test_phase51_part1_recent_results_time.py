"""个人中心最近成绩表单场耗时列（Phase 51-part1，见 ADR-249）。

缺口：历史记录自带单场耗时 time（秒，SessionStat.time 经单调时钟
累计），统计卡片已在 Phase 50-part1 下发总耗时，但最近成绩表
（日期 / 段 / 速度 / 键准 / 字数）仍无单场耗时——同速度不同耗时
的两场在最近成绩表上看不出差别，与 Phase 36–50 补齐各展示面
总耗时的缺口同款，只是位置在最近成绩表的单场行。

本轮：记录 time 经网关归一化已在最近 50 条记录里（Bridge /
快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“耗时”列（表头末位、行末单元格），
分档显示（<60 秒按秒、<3600 秒按分钟、其余按小时，数值 1 位小数，
与统计卡片总耗时同款阈值与单位）；缺失 / 非法 / 负值以 "-"
兜底。既有五列顺序、取值、行高、斑马纹、键准着色、右键复制、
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
ADR = REPO_ROOT / "docs" / "decisions" / "249-phase51-recent-results-time.md"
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


class TestGatewayRecordsCarrySessionTime:
    def test_records_keep_raw_session_time(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=100.0, time=300.0, charNum=500))
        gateway.append_record(_record(speed=100.0, time=1800.0, charNum=3000))
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度不同耗时：两场速度同为 100 字/分，耗时一短一长。
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["time"] == 1800.0
        assert records[1]["time"] == 300.0

    def test_missing_or_invalid_time_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, time="bad"))
        gateway.append_record(_record(speed=80.0, time=None))
        records = gateway.get_records(50)
        assert [r["time"] for r in records] == [0.0, 0.0, 0.0]


class TestRecentResultsRenderSessionTime:
    def test_time_column_after_chars_in_header(self) -> None:
        code = _read(RECENT)
        assert "id: hTime" in code
        assert 'text: qsTr("耗时")' in code
        # 既有五列顺序不动，耗时列在字数之后、表头末位。
        assert (
            code.index("id: hDate")
            < code.index("id: hSeg")
            < code.index("id: hSpeed")
            < code.index("id: hAcc")
            < code.index("id: hChars")
            < code.index("id: hTime")
        )
        assert "Layout.preferredWidth: 70" in code

    def test_session_time_format_branches_seconds_minutes_hours(self) -> None:
        code = _read(RECENT)
        assert "function _formatSessionTime(seconds)" in code
        assert (
            'if (seconds === undefined || seconds === null || seconds < 0) return "-";'
            in code
        )
        assert 'if (s < 60) return s.toFixed(1) + qsTr("秒");' in code
        assert 'if (s < 3600) return (s / 60).toFixed(1) + qsTr("分钟");' in code
        assert 'return (s / 3600).toFixed(1) + qsTr("小时");' in code

    def test_delegate_cell_reads_row_time_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatSessionTime(rowData.time) : "-"' in code
        # 行末单元格：字数单元格仍在耗时单元格之前。
        assert code.index('qsTr("字")') < code.index("_formatSessionTime(rowData.time)")

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        assert 'text: qsTr("日期")' in code
        assert 'text: qsTr("段")' in code
        assert 'text: qsTr("速度")' in code
        assert 'text: qsTr("键准")' in code
        assert 'text: qsTr("字数")' in code
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 耗时列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase51:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-249"
        assert "Phase 51-part1" in _read(ADR)
        assert "Phase 51-part1" in _read(ARCH)
        assert "ADR-249" in _read(ARCH)
