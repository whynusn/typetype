"""Phase 60 完成宣告收口门禁（见 ADR-268）。

审计 Phase 60 的既定范围是否全部落地：part1（ADR-267：个人中心
最近成绩表单场正确字数列——历史记录自带单场字数 charNum 与单场
错误字数 wrongNum（经 _normalize_record 以 _safe_int 归一），
统计卡片已在 Phase 59-part1 下发总正确字数，趋势图已在
Phase 54-part1 下发逐周期 correctChars，单字轨迹已在
Phase 35-part1 下发正确字数折线图，最近成绩表已在
Phase 58-part1 下发单场错字列，但该表（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字）仍无单场正确字数：同字数同错字数的
两场本应正确字数相同，而同字数不同错字数的两场（例如两场各打
100 字、一场错 1 字一场错 25 字，正确字数 99 字与 75 字不同）
在最近成绩表上只看得到错字列 1 与 25，正确字数仍需逐场心算。
本轮：记录 charNum / wrongNum 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“正确字”列（表头末位、行末单元格），
单场正确字数由行内 charNum − wrongNum 派生、下限钳制为 0，
整数字数、单位“字”；缺失 / 非法 / 负值以 "-" 兜底。既有七列
顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 60 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 60 的 ADR 是连续的——267（part1），本收口为 268。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
PART1_TEST = REPO_ROOT / "tests/test_phase60_part1_recent_results_correct_chars.py"
ARCH = REPO_ROOT / "docs" / "ARCHITECTURE.md"

HEADER_LABELS = [
    "日期",
    "段",
    "速度",
    "键准",
    "字数",
    "耗时",
    "错字",
    "正确字",
    "峰值速度",
    "正确率",
]
HEADER_IDS = [
    "hDate",
    "hSeg",
    "hSpeed",
    "hAcc",
    "hChars",
    "hTime",
    "hErr",
    "hCorrect",
    "hPeak",
    "hAccuracy",
]


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _read_adr(number: int) -> str:
    matches = sorted((REPO_ROOT / "docs" / "decisions").glob(f"{number}-*.md"))
    assert len(matches) == 1, f"ADR-{number} 必须恰有一篇"
    return matches[0].read_text(encoding="utf-8")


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


def _derived_correct(record: dict) -> int:
    """最近成绩表行内派生口径：已归一字数减错误字数，下限钳制为 0。"""
    return max(record["charNum"] - record["wrongNum"], 0)


class TestPhase60Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(267)
        assert "正确字" in part1
        assert "charNum" in part1
        assert "wrongNum" in part1
        assert "Phase 60-part1" in part1
        closure = _read_adr(268)
        assert "完成" in closure
        assert "正确字" in closure
        assert "charNum" in closure
        assert "wrongNum" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 60-part1 测试文件必须仍在"

    def test_architecture_declares_phase60_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 60 已收口完成" in arch
        assert "ADR-268" in arch


class TestGatewayRecordsCarrySessionCorrectInputs:
    def test_same_chars_different_errors_different_derived_correct(self) -> None:
        # 鉴别例：两场各打 100 字、速度同为 100 字/分、耗时同为 300 秒，
        # 一场错 1 字、一场错 25 字——前七列同高时正确字列 99 字与
        # 75 字不再同高。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=100.0, time=300.0, charNum=100, wrongNum=1))
        gateway.append_record(
            _record(speed=100.0, time=300.0, charNum=100, wrongNum=25)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 300.0
        assert records[0]["wrongNum"] == 25
        assert records[1]["wrongNum"] == 1
        assert _derived_correct(records[0]) == 75
        assert _derived_correct(records[1]) == 99

    def test_dirty_wrong_num_kept_raw_derived_correct_clamps_to_zero(self) -> None:
        # 脏数据下错误字数仍为原值：单场 10 字却错 25 字时 wrongNum 为 25，
        # 不由字数减正确字数反推（与摘要 total_error_chars 同款口径，
        # 见 ADR-261）；行内派生下限钳制为 0（10 − 25 → 0 字）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(charNum=10, wrongNum=25))
        record = gateway.get_records(50)[0]
        assert record["wrongNum"] == 25
        assert _derived_correct(record) == 0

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
        assert [_derived_correct(r) for r in records] == [0, 0, 0, 100]

    def test_derived_correct_matches_summary_and_trend_caliber(self) -> None:
        # 单场正确字数与摘要 total_correct_chars、逐周期 correctChars
        # 同口径、仅聚合粒度不同：两日正确 97 + 93，摘要 190，趋势逐日
        # correctChars 之和亦为 190，逐场派生之和亦为 190（干净数据下
        # 逐场钳制与逐周期钳制等价）。
        gateway = TypingHistoryGateway(
            InMemoryTypingHistoryStore(
                [
                    {
                        "date": "2026-11-05 10:00:00",
                        "charNum": 100,
                        "wrongNum": 3,
                    },
                    {
                        "date": "2026-11-06 10:00:00",
                        "charNum": 100,
                        "wrongNum": 7,
                    },
                ]
            ),
            today_provider=lambda: date(2026, 11, 6),
        )
        summary = gateway.get_summary()
        trend = gateway.get_trend("day")
        records = gateway.get_records(50)
        assert summary["total_correct_chars"] == 190
        assert sum(item["correctChars"] for item in trend) == 190
        assert trend[-2]["correctChars"] == 97
        assert trend[-1]["correctChars"] == 93
        assert sum(_derived_correct(r) for r in records) == 190


class TestRecentResultsRenderSessionCorrectChars:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        code = _code(_read(RECENT))
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        positions = [code.index(f"id: {header_id}") for header_id in HEADER_IDS]
        assert positions == sorted(positions), "十列顺序必须为既有九列 + 正确率末位"

    def test_correct_header_width_and_alignment(self) -> None:
        code = _code(_read(RECENT))
        hcorrect = code[code.index("id: hCorrect") :]
        assert "Layout.preferredWidth: 50" in hcorrect[:400]
        assert "horizontalAlignment: Text.AlignRight" in hcorrect[:400]

    def test_correct_chars_format_integer_clamp_and_fallback(self) -> None:
        code = _code(_read(RECENT))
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
        code = _code(_read(RECENT))
        assert (
            'text: rowData ? _formatCorrectChars(rowData.charNum, rowData.wrongNum) : "-"'
            in code
        )
        # 行末单元格：错字单元格仍在正确字单元格之前。
        assert code.index("_formatErrorChars(rowData.wrongNum)") < code.index(
            "_formatCorrectChars(rowData.charNum, rowData.wrongNum)"
        )

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _code(_read(RECENT))
        # 七列既有表头与取值原样不动。
        assert "function _formatSessionTime(seconds)" in code
        assert "function _formatErrorChars(count)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "height: 36" in code
        assert "subtleColor" in code
        assert "if (ka >= 98)" in code
        assert "systemSuccessColor" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 正确字列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestNeighbouringSurfacesUntouched:
    def test_stats_cards_twelve_cards_with_average_peak_speed_last(self) -> None:
        # Phase 59-part1 演进：统计卡片九张，总正确字数在总错误字数
        # 之后、模型末位；Phase 66-part1 演进：统计卡片十张，最高峰值
        # 速度在总正确字数之后、模型末位；Phase 67-part1 演进：统计卡片
        # 十一张，平均正确率在最高峰值速度之后、模型末位；Phase 70-part1
        # 演进：统计卡片十二张，平均峰值速度在平均正确率之后、模型末位；
        # Phase 60 本轮不碰统计卡片。
        code = _code(_read(CARDS))
        assert 'qsTr("总耗时")' in code
        assert 'qsTr("总错误字数")' in code
        assert 'qsTr("总正确字数")' in code
        assert 'qsTr("最高峰值速度")' in code
        assert 'qsTr("平均正确率")' in code
        assert 'qsTr("平均峰值速度")' in code
        assert code.index('qsTr("总耗时")') < code.index('qsTr("总错误字数")')
        assert code.index('qsTr("总错误字数")') < code.index('qsTr("总正确字数")')
        assert code.index('qsTr("总正确字数")') < code.index('qsTr("最高峰值速度")')
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        assert "columns: width >= 760 ? 3 : 2" in code

    def test_trend_chart_correct_metric_still_present(self) -> None:
        # Phase 54 的趋势图正确字指标原样不动：卡片只补最近成绩表
        # 单场正确字列，不动逐周期 correctChars 指标。
        code = _code(_read(TREND))
        assert 'SegmentedItem { text: qsTr("正确字") }' in code
        assert "Number(displayData[i].correctChars)" in code
        assert "systemSuccessColor" in code

    def test_settings_daily_trend_total_ms_still_present(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图原样不动。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code

    def test_single_char_correct_count_chart_untouched(self) -> None:
        # Phase 35 的单字轨迹正确字数折线图原样不动。
        assert CORRECT_COUNT_CHART.exists()
        code = _read(CORRECT_COUNT_CHART)
        assert "systemSuccessColor" in code

    def test_single_char_error_count_chart_untouched(self) -> None:
        # Phase 34 的单字轨迹错误字数折线图原样不动。
        assert ERROR_COUNT_CHART.exists()
        code = _read(ERROR_COUNT_CHART)
        assert "systemCriticalColor" in code

    def test_recent_results_does_not_touch_other_components_or_export(self) -> None:
        code = _code(_read(RECENT))
        assert "ProfileStatsCards {" not in code
        assert "ProfileTrendChart {" not in code
        assert "export" not in code.lower()
