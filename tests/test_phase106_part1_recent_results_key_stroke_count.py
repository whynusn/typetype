"""个人中心最近成绩表单场击键总数列（Phase 106-part1，见 ADR-359）。

缺口：历史记录自带单场击键总数 keyStrokeCount（网关
_normalize_record 以 _safe_int 归一，缺失 / 非法归一为 0，负值钳制
为 0），趋势图已在 Phase 103/104/105-part1 下发逐周期平均 / 峰值 /
总击键总数（各场 keyStrokeCount 原值的均值 / 最大值 / 求和），但最近
成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率）仍无单场击键总数——同速度同键准同字数同耗时同
错字同正确字同峰值速度同正确率的两场在最近成绩表上完全同高，单场
敲了多少键仍需逐场心算，与 Phase 51 / 58 / 60 / 65 / 68 补齐该表
单场耗时 / 错字 / 正确字 / 峰值速度 / 正确率列的缺口同款，只是位置
在最近成绩表的单场行（ADR-357 明确列为后续候选）。

本轮：记录 keyStrokeCount 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“击键总数”列（表头末位、行末单元格），
单场 keyStrokeCount 原值整显、单位“次”，缺失 / 非法 / 负值显示侧
以 "-" 兜底；不是单场击键速率 keyStroke（键/秒，见 ADR-336），
也不是逐周期总击键数 keyStrokes（各场击键速率原值的和，见 ADR-325）。
既有十列顺序、取值、行高、斑马纹、键准着色、右键复制、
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
    / "359-phase106-part1-recent-results-key-stroke-count.md"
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


class TestGatewayRecordsCarrySessionKeyStrokeCount:
    def test_same_speed_accuracy_chars_different_key_counts_distinguished(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, keyAccuracy=90.0, charNum=100, keyStrokeCount=300)
        )
        gateway.append_record(
            _record(speed=60.0, keyAccuracy=90.0, charNum=100, keyStrokeCount=100)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同键准同字数：两场前十列同高，击键总数列一高一低
        # （300 次与 100 次，与趋势总击键总数同款字段、不同聚合，
        # 见 ADR-357）。
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["keyStrokeCount"] == 100
        assert records[1]["keyStrokeCount"] == 300

    def test_missing_or_invalid_key_stroke_count_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 keyStrokeCount 键（_record 默认不带此键）；其余三条为
        # 非法 / None / 负值。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, keyStrokeCount="bad"))
        gateway.append_record(_record(speed=80.0, keyStrokeCount=None))
        gateway.append_record(_record(speed=80.0, keyStrokeCount=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_int 把缺失 / 非法 / 负值钳制为 0。
        assert [r["keyStrokeCount"] for r in records] == [0, 0, 0, 0]

    def test_key_stroke_count_is_not_key_stroke_rate(self) -> None:
        # 击键总数不是击键速率：单场击键速率 10.0 键/秒、击键总数 300 次
        # （见 ADR-336：keyStroke 是速率，keyStrokeCount 是总次数）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=60.0, keyStroke=10.0, keyStrokeCount=300))
        records = gateway.get_records(50)
        assert records[0]["keyStroke"] == 10.0
        assert records[0]["keyStrokeCount"] == 300

    def test_records_order_newest_first_key_counts_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(keyStrokeCount=50))
        gateway.append_record(_record(keyStrokeCount=100))
        gateway.append_record(_record(keyStrokeCount=200))
        records = gateway.get_records(50)
        assert [r["keyStrokeCount"] for r in records] == [200, 100, 50]
        assert sum(r["keyStrokeCount"] for r in records) == 350

    def test_trend_total_key_stroke_count_sums_session_counts(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 totalKeyStrokeCount 是周期内
        # 各场原值之和（见 ADR-357），最近成绩表击键总数列是单场原值；
        # 单日两场时两者满足总量 = 单场原值之和。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 10),
        )
        gateway.append_record(_record(date="2026-11-10 10:00:00", keyStrokeCount=300))
        gateway.append_record(_record(date="2026-11-10 11:00:00", keyStrokeCount=100))
        trend = gateway.get_trend("day")
        assert trend[-1]["totalKeyStrokeCount"] == 400.0
        assert trend[-1]["avgKeyStrokeCount"] == 200.0
        assert trend[-1]["peakKeyStrokeCount"] == 300.0
        records = gateway.get_records(50)
        assert (
            sum(r["keyStrokeCount"] for r in records)
            == trend[-1]["totalKeyStrokeCount"]
        )


class TestRecentResultsRenderSessionKeyStrokeCount:
    def test_eleven_headers_in_order_with_key_stroke_count_last(self) -> None:
        code = _read(RECENT)
        assert "id: hKeyStrokeCount" in code
        assert 'text: qsTr("击键总数")' in code
        # 既有十列顺序不动，击键总数列在正确率之后、表头末位。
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
        )

    def test_key_stroke_count_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hksc = code[code.index("id: hKeyStrokeCount") :]
        assert "Layout.preferredWidth: 70" in hksc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hksc[:400]

    def test_key_stroke_count_format_integer_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatKeyStrokeCount(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("次");' in code

    def test_delegate_cell_reads_row_key_stroke_count_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatKeyStrokeCount(rowData.keyStrokeCount) : "-"'
            in code
        )
        # 行末单元格：正确率单元格仍在击键总数单元格之前。
        assert code.index(
            "_formatAccuracy(rowData.charNum, rowData.wrongNum)"
        ) < code.index("_formatKeyStrokeCount(rowData.keyStrokeCount)")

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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 击键总数列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase106:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-359"
        assert "Phase 106-part1" in _read(ADR)
        assert "Phase 106-part1" in _read(ARCH)
        assert "ADR-359" in _read(ARCH)
