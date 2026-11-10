"""个人中心最近成绩表单场标顶次数列（Phase 110-part1，见 ADR-367）。

缺口：历史记录自带单场标顶次数 biaoDingCount（网关
_normalize_record 以 _safe_int 归一，缺失 / 非法 / 负值钳制为 0），
趋势图已在 Phase 75 / 95 / 96-part1 下发逐周期总 / 平均 / 峰值
标顶次数（各场 biaoDingCount 原值的和 / 均值 / 最大值），但最近
成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率）仍无单场标顶
次数——同速度同键准同字数同耗时同错字同正确字同峰值速度同正确率
同击键总数同回改同退格同打词率的两场在最近成绩表上完全同高，单场
标了几次顶仍需逐场心算，与 Phase 51 / 58 / 60 / 65 / 68 / 106 /
107 / 108 / 109 补齐该表单场耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率列的缺口同款，只是位置在
最近成绩表的单场行（ADR-365 明确列为后续候选）。

本轮：记录 biaoDingCount 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“标顶”列（表头末位、行末单元格），
单场 biaoDingCount 原值整显、单位“次”，缺失 / 非法 / 负值显示侧
以 "-" 兜底；不是回改次数 correctionCount（次，见 ADR-361），
也不是逐周期总标顶次数 biaoDings（各场 biaoDingCount 原值的和，
见 ADR-297）。
既有十四列顺序、取值、行高、斑马纹、键准着色、右键复制、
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
    / "367-phase110-part1-recent-results-biao-ding-count.md"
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


class TestGatewayRecordsCarrySessionBiaoDingCount:
    def test_same_fourteen_columns_different_biao_dings_distinguished(self) -> None:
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
                biaoDingCount=0,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同键准同字数同耗时同错字同峰值速度同击键总数同回改同退格
        # 同打词率：两场前十四列同高，标顶列一高一低（3 次与 0 次，与趋势
        # 总标顶次数同款字段、不同聚合，见 ADR-297）。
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
        assert records[0]["biaoDingCount"] == 0
        assert records[1]["biaoDingCount"] == 3

    def test_missing_or_invalid_biao_ding_count_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 biaoDingCount 键（_record 默认不带此键）；其余三条为
        # 非法 / None / 负值。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, biaoDingCount="bad"))
        gateway.append_record(_record(speed=80.0, biaoDingCount=None))
        gateway.append_record(_record(speed=80.0, biaoDingCount=-3))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_int 把缺失 / 非法 / 负值钳制为 0。
        assert [r["biaoDingCount"] for r in records] == [0, 0, 0, 0]

    def test_biao_ding_count_is_not_correction_or_backspace_count(self) -> None:
        # 标顶次数不是回改次数、也不是退格次数：单场标顶 3 次、回改 5 次、
        # 退格 10 键（见 ADR-297：标顶次数只计标点键 20ms 内随上屏文本
        # 末字标点，修正次数只计回改动作，退格次数只计退格键）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, biaoDingCount=3, correctionCount=5, backspaceCount=10)
        )
        records = gateway.get_records(50)
        assert records[0]["biaoDingCount"] == 3
        assert records[0]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == 10

    def test_records_order_newest_first_biao_ding_counts_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(biaoDingCount=1))
        gateway.append_record(_record(biaoDingCount=4))
        gateway.append_record(_record(biaoDingCount=2))
        records = gateway.get_records(50)
        assert [r["biaoDingCount"] for r in records] == [2, 4, 1]
        assert sum(r["biaoDingCount"] for r in records) == 7

    def test_trend_biao_dings_sum_avg_peak_from_session_counts(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 biaoDings / avgBiaoDings /
        # peakBiaoDings 是周期内各场原值的和 / 均值 / 最大值（见 ADR-297 /
        # 337 / 339），最近成绩表标顶列是单场原值；单日两场时三者与单场原值
        # 满足总量 = 单场原值之和、均值 = 总量 / 场次、峰值 = 单场原值最大值。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 10),
        )
        gateway.append_record(_record(date="2026-11-10 10:00:00", biaoDingCount=3))
        gateway.append_record(_record(date="2026-11-10 11:00:00", biaoDingCount=1))
        trend = gateway.get_trend("day")
        assert trend[-1]["biaoDings"] == 4
        assert trend[-1]["avgBiaoDings"] == 2.0
        assert trend[-1]["peakBiaoDings"] == 3.0
        records = gateway.get_records(50)
        assert sum(r["biaoDingCount"] for r in records) == trend[-1]["biaoDings"]


class TestRecentResultsRenderSessionBiaoDingCount:
    def test_fifteen_headers_in_order_with_biao_ding_count_last(self) -> None:
        code = _read(RECENT)
        assert "id: hBiaoDingCount" in code
        assert 'text: qsTr("标顶")' in code
        # 既有十四列顺序不动，标顶列在打词率之后、表头末位。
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
        )

    def test_biao_ding_count_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbd = code[code.index("id: hBiaoDingCount") :]
        assert "Layout.preferredWidth: 70" in hbd[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbd[:400]

    def test_biao_ding_count_format_integer_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatBiaoDingCount(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("次");' in code

    def test_delegate_cell_reads_row_biao_ding_count_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatBiaoDingCount(rowData.biaoDingCount) : "-"' in code
        )
        # 行末单元格：打词率单元格仍在标顶单元格之前。
        assert code.index("_formatWordTypingRate(rowData.wordTypingRate)") < code.index(
            "_formatBiaoDingCount(rowData.biaoDingCount)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 标顶列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase110:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-367"
        assert "Phase 110-part1" in _read(ADR)
        assert "Phase 110-part1" in _read(ARCH)
        assert "ADR-367" in _read(ARCH)
