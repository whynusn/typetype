"""个人中心最近成绩表单场正确率列（Phase 68-part1，见 ADR-283）。

缺口：历史记录自带单场字数 charNum 与单场错误字数 wrongNum（网关
_normalize_record 以 _safe_int 归一，缺失 / 非法归一为 0，负值钳制
为 0），趋势图已在 Phase 55-part1 下发逐周期 accuracy（周期内正确
字数 / 字数 × 100，取整 1 位小数），统计卡片已在 Phase 67-part1 下发
全库平均正确率（各场正确率原值的均值），但最近成绩表（日期 / 段 /
速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度）仍无单场正确率
——同速度同键准同字数的两场在最近成绩表上只看得到键准列，字符正确率
仍需逐场心算，与 Phase 51 / 58 / 60 / 65 补齐该表单场耗时 / 错字 /
正确字 / 峰值速度列的缺口同款，只是位置在最近成绩表的单场行
（ADR-257/281 明确列为后续候选）。

本轮：记录 charNum / wrongNum 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“正确率”列（表头末位、行末单元格），
单场正确率由行内 charNum − wrongNum 派生（下限钳制为 0，与摘要
average_accuracy 的单场原值、趋势 accuracy 同款派生口径），数值
1 位小数、单位“%”，与键准列同款百分数量纲、阈值着色（≥98 成功色、
≥95 提示色）；字数为 0 的场无正确率可言、缺失 / 非法 / 负值以 "-"
兜底。既有九列顺序、取值、行高、斑马纹、键准着色、右键复制、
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
ADR = REPO_ROOT / "docs" / "decisions" / "283-phase68-recent-results-accuracy.md"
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


class TestGatewayRecordsCarrySessionAccuracyInputs:
    def test_records_keep_raw_chars_and_errors(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, keyAccuracy=90.0, charNum=100, wrongNum=5)
        )
        gateway.append_record(
            _record(speed=60.0, keyAccuracy=90.0, charNum=100, wrongNum=15)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同键准同字数：两场前九列同高，正确率列一高一低
        # （95.0% 与 85.0%，与摘要单场原值、趋势 accuracy 同款派生口径，
        # 见 ADR-257/281）。
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["wrongNum"] == 15
        assert records[1]["wrongNum"] == 5
        assert TypingHistoryGateway._accuracy(100, 15) == 85.0
        assert TypingHistoryGateway._accuracy(100, 5) == 95.0

    def test_missing_or_invalid_chars_and_errors_normalize_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 charNum / wrongNum 两键（_record 默认带 charNum=100，
        # 此处不用它）；其余三条为非法 / None / 负值。
        gateway.append_record({"date": "2026-11-06 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, charNum="bad", wrongNum="bad"))
        gateway.append_record(_record(speed=80.0, charNum=None, wrongNum=None))
        gateway.append_record(_record(speed=80.0, charNum=-10, wrongNum=-5))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_int 把缺失 / 非法 / 负值钳制为 0。
        assert [r["charNum"] for r in records] == [0, 0, 0, 0]
        assert [r["wrongNum"] for r in records] == [0, 0, 0, 0]

    def test_accuracy_is_not_key_accuracy(self) -> None:
        # 正确率不是键准：单场键准 80.0、错字 0，正确率 100.0
        # （见 ADR-273：键准是击键准确率，正确率是字符正确字数占比）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, keyAccuracy=80.0, charNum=100, wrongNum=0)
        )
        records = gateway.get_records(50)
        assert records[0]["keyAccuracy"] == 80.0
        assert (
            TypingHistoryGateway._accuracy(
                records[0]["charNum"], records[0]["wrongNum"]
            )
            == 100.0
        )

    def test_wrong_over_chars_clamps_accuracy_to_zero(self) -> None:
        # 脏数据 wrongNum 大于 charNum：正确字数钳制为 0，正确率为 0.0，
        # 不出负数（与 correctChars 同款派生口径，见 ADR-255）。
        assert TypingHistoryGateway._accuracy(100, 150) == 0.0
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(charNum=100, wrongNum=150))
        assert gateway.get_records(50)[0]["wrongNum"] == 150

    def test_zero_chars_has_no_accuracy(self) -> None:
        # 字数为 0 的场无正确率可言：网关逐周期口径为 0.0，行内显示侧
        # 以 "-" 兜底（见下 _accuracyValue 的 null 分支）。
        assert TypingHistoryGateway._accuracy(0, 0) == 0.0

    def test_records_order_newest_first_accuracy_inputs_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(charNum=50, wrongNum=5))
        gateway.append_record(_record(charNum=100, wrongNum=10))
        gateway.append_record(_record(charNum=200, wrongNum=0))
        records = gateway.get_records(50)
        assert [(r["charNum"], r["wrongNum"]) for r in records] == [
            (200, 0),
            (100, 10),
            (50, 5),
        ]
        assert [
            TypingHistoryGateway._accuracy(r["charNum"], r["wrongNum"]) for r in records
        ] == [100.0, 90.0, 90.0]

    def test_trend_accuracy_uses_same_derivation(self) -> None:
        # 同一派生口径、不同聚合粒度：趋势逐周期 accuracy 是周期内汇总
        # 比值（见 ADR-257），最近成绩表正确率列是单场原值；单日单场时
        # 两者相等。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 6),
        )
        gateway.append_record(
            _record(date="2026-11-06 10:00:00", charNum=100, wrongNum=5)
        )
        trend = gateway.get_trend("day")
        assert trend[-1]["accuracy"] == 95.0
        records = gateway.get_records(50)
        assert (
            TypingHistoryGateway._accuracy(
                records[0]["charNum"], records[0]["wrongNum"]
            )
            == trend[-1]["accuracy"]
        )


class TestRecentResultsRenderSessionAccuracy:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        code = _read(RECENT)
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

    def test_accuracy_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hacc = code[code.index("id: hAccuracy") :]
        assert "Layout.preferredWidth: 70" in hacc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hacc[:400]

    def test_accuracy_format_one_decimal_percent_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatAccuracy(charNum, wrongNum)" in code
        assert "function _accuracyValue(charNum, wrongNum)" in code
        assert 'if (acc === null) return "-";' in code
        assert 'return acc.toFixed(1) + "%";' in code
        # 派生口径：正确字数下限钳制为 0（防脏数据 wrongNum 大于 charNum）。
        assert "Math.max(c - w, 0)" in code

    def test_accuracy_value_null_for_zero_chars(self) -> None:
        code = _read(RECENT)
        value = code[code.index("function _accuracyValue") :]
        assert "c <= 0) return null" in value[:800]
        assert "100.0 * Math.max(c - w, 0) / c" in value[:800]

    def test_delegate_cell_reads_row_accuracy_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatAccuracy(rowData.charNum, rowData.wrongNum) : "-"'
            in code
        )
        # 行末单元格：峰值速度单元格仍在正确率单元格之前。
        assert code.index("_formatPeakSpeed(rowData.peakSpeed)") < code.index(
            "_formatAccuracy(rowData.charNum, rowData.wrongNum)"
        )

    def test_accuracy_cell_uses_key_accuracy_style_thresholds(self) -> None:
        # 正确率是百分数量纲，阈值着色与键准列同款（≥98 成功色、≥95 提示色）：
        # 正确率单元格的 color 在其 text 行之前，取峰值速度单元格到正确率
        # 单元格之间的片段断言。
        code = _read(RECENT)
        peak = code.index("_formatPeakSpeed(rowData.peakSpeed)")
        acc = code.index("_formatAccuracy(rowData.charNum, rowData.wrongNum)")
        segment = code[peak:acc]
        assert "acc >= 98" in segment
        assert "acc >= 95" in segment
        assert "systemSuccessColor" in segment
        assert "systemAttentionColor" in segment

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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 正确率列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase68:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-283"
        assert "Phase 68-part1" in _read(ADR)
        assert "Phase 68-part1" in _read(ARCH)
        assert "ADR-283" in _read(ARCH)
