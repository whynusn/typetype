"""个人中心最近成绩表单场打词率列（Phase 109-part1，见 ADR-365）。

缺口：历史记录自带单场打词率 wordTypingRate（网关
_normalize_record 以 _safe_float 归一，缺失 / 非法归一为 0.0，
负值不归零、由显示侧兜底，与峰值速度列同款），趋势图已在 Phase 77 /
87-part1 下发逐周期平均 / 峰值打词率（各场 wordTypingRate 原值的
均值 / 最大值），但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 /
耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格）
仍无单场打词率——同速度同键准同字数同耗时同错字同正确字同峰值速度
同正确率同击键总数同回改同退格的两场在最近成绩表上完全同高，单场
词组打了多少仍需逐场心算，与 Phase 51 / 58 / 60 / 65 / 68 / 106 /
107 / 108 补齐该表单场耗时 / 错字 / 正确字 / 峰值速度 / 正确率 /
击键总数 / 回改 / 退格列的缺口同款，只是位置在最近成绩表的单场行
（ADR-363 明确列为后续候选）。

本轮：记录 wordTypingRate 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“打词率”列（表头末位、行末单元格），
单场 wordTypingRate 原值 1 位小数、单位“%”，缺失 / 非法 / 负值
显示侧以 "-" 兜底；不是键准 keyAccuracy（%，见 ADR-273），
也不是逐周期平均打词率 avgWordTypingRate（各场 wordTypingRate
原值的均值，见 ADR-301）或峰值打词率 peakWordTypingRate（各场
原值的最大值，见 ADR-321）。
既有十三列顺序、取值、行高、斑马纹、键准着色、右键复制、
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
    / "365-phase109-part1-recent-results-word-typing-rate.md"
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


class TestGatewayRecordsCarrySessionWordTypingRate:
    def test_same_thirteen_columns_different_rates_distinguished(self) -> None:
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
                wordTypingRate=60.0,
            )
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        # 同速度同键准同字数同耗时同错字同峰值速度同击键总数同回改同退格：
        # 两场前十三列同高，打词率列一高一低（40.0% 与 60.0%，与趋势
        # 平均 / 峰值打词率同款字段、不同聚合，见 ADR-301/321）。
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 60.0
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["peakSpeed"] == records[1]["peakSpeed"] == 70.0
        assert records[0]["keyStrokeCount"] == records[1]["keyStrokeCount"] == 300
        assert records[0]["correctionCount"] == records[1]["correctionCount"] == 5
        assert records[0]["backspaceCount"] == records[1]["backspaceCount"] == 10
        assert records[0]["wordTypingRate"] == 60.0
        assert records[1]["wordTypingRate"] == 40.0

    def test_missing_or_invalid_word_typing_rate_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        # 首条缺 wordTypingRate 键（_record 默认不带此键）；其余两条为
        # 非法 / None；负值由 _safe_float 原样保留（与峰值速度列同款，
        # 见 ADR-275），只由显示侧兜底，不在此断言。
        gateway.append_record({"date": "2026-11-10 10:00:00", "speed": 80.0})
        gateway.append_record(_record(speed=80.0, wordTypingRate="bad"))
        gateway.append_record(_record(speed=80.0, wordTypingRate=None))
        records = gateway.get_records(50)
        # 记录按最新在前返回：_safe_float 把缺失 / 非法归一为 0.0。
        assert [r["wordTypingRate"] for r in records] == [0.0, 0.0, 0.0]

    def test_word_typing_rate_is_not_key_accuracy(self) -> None:
        # 打词率不是键准：单场打词率 40.0%、键准 90.0%
        # （见 ADR-301：打词率只计词组字符占总已输入字符的比率，
        # 键准只计按键正确率，二者不互推）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=60.0, wordTypingRate=40.0, keyAccuracy=90.0)
        )
        records = gateway.get_records(50)
        assert records[0]["wordTypingRate"] == 40.0
        assert records[0]["keyAccuracy"] == 90.0

    def test_records_order_newest_first_word_typing_rates_preserved(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(wordTypingRate=20.0))
        gateway.append_record(_record(wordTypingRate=55.5))
        gateway.append_record(_record(wordTypingRate=80.0))
        records = gateway.get_records(50)
        assert [r["wordTypingRate"] for r in records] == [80.0, 55.5, 20.0]
        assert sum(r["wordTypingRate"] for r in records) == 155.5

    def test_trend_avg_peak_word_typing_rate_from_session_rates(self) -> None:
        # 同一字段、不同聚合粒度：趋势逐周期 avgWordTypingRate /
        # peakWordTypingRate 是周期内各场原值的均值 / 最大值（见 ADR-301 /
        # 321），最近成绩表打词率列是单场原值；单日两场时二者与单场原值
        # 满足均值 = 单场原值之和 / 场次、峰值 = 单场原值最大值。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(),
            today_provider=lambda: date(2026, 11, 10),
        )
        gateway.append_record(_record(date="2026-11-10 10:00:00", wordTypingRate=40.0))
        gateway.append_record(_record(date="2026-11-10 11:00:00", wordTypingRate=60.0))
        trend = gateway.get_trend("day")
        assert trend[-1]["avgWordTypingRate"] == 50.0
        assert trend[-1]["peakWordTypingRate"] == 60.0
        records = gateway.get_records(50)
        assert [r["wordTypingRate"] for r in records] == [60.0, 40.0]
        assert (
            sum(r["wordTypingRate"] for r in records) / 2
            == trend[-1]["avgWordTypingRate"]
        )


class TestRecentResultsRenderSessionWordTypingRate:
    def test_fourteen_headers_in_order_with_word_typing_rate_last(self) -> None:
        code = _read(RECENT)
        assert "id: hWordTypingRate" in code
        assert 'text: qsTr("打词率")' in code
        # 既有十三列顺序不动，打词率列在退格之后、表头末位。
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
        )

    def test_word_typing_rate_header_width_and_alignment(self) -> None:
        code = _read(RECENT)
        hbc = code[code.index("id: hWordTypingRate") :]
        assert "Layout.preferredWidth: 70" in hbc[:400]
        assert "horizontalAlignment: Text.AlignRight" in hbc[:400]

    def test_word_typing_rate_format_one_decimal_percent_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatWordTypingRate(rate)" in code
        assert (
            'if (rate === undefined || rate === null || rate < 0) return "-";' in code
        )
        assert "isNaN(v)" in code
        assert 'return v.toFixed(1) + "%";' in code

    def test_delegate_cell_reads_row_word_typing_rate_at_row_end(self) -> None:
        code = _read(RECENT)
        assert (
            'text: rowData ? _formatWordTypingRate(rowData.wordTypingRate) : "-"'
            in code
        )
        # 行末单元格：退格单元格仍在打词率单元格之前。
        assert code.index("_formatBackspaceCount(rowData.backspaceCount)") < code.index(
            "_formatWordTypingRate(rowData.wordTypingRate)"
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
        assert "Math.min(count * 36, 240)" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 打词率列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestDocsReferencePhase109:
    def test_adr_and_architecture_reference_part1(self) -> None:
        assert ADR.is_file(), "missing ADR-365"
        assert "Phase 109-part1" in _read(ADR)
        assert "Phase 109-part1" in _read(ARCH)
        assert "ADR-365" in _read(ARCH)
