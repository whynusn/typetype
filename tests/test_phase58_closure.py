"""Phase 58 完成宣告收口门禁（见 ADR-264）。

审计 Phase 58 的既定范围是否全部落地：part1（ADR-263：个人中心
最近成绩表单场错误字数列——历史记录自带单场错误字数 wrongNum
（经 _normalize_record 以 _safe_int 归一），统计卡片已在
Phase 57-part1 下发总错误字数，趋势图已在 Phase 53-part1 下发
逐周期 errorChars，单字轨迹已在 Phase 34-part1 下发错误字数折线图，
设置页按日趋势主图已画逐日总错误数，但最近成绩表仍没有单场错误字数：
六列（日期 / 段 / 速度 / 键准 / 字数 / 耗时）只看得到速度、键准与字数，
同速度同字数同耗时不同错字数的两场在最近成绩表上看不出差别。
本轮：记录 wrongNum 经网关归一化已在最近 50 条记录里（Bridge /
快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“错字”列（表头末位、行末单元格），
整数字数、单位“字”；显示侧对 undefined / null / 负值 / NaN
再以 "-" 兜底；既有六列顺序、取值、行高、斑马纹、键准着色、
右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与
明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 58 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 58 的 ADR 是连续的——263（part1），本收口为 264。
"""

import re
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
PART1_TEST = REPO_ROOT / "tests/test_phase58_part1_recent_results_error_chars.py"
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


class TestPhase58Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(263)
        assert "错字" in part1
        assert "wrongNum" in part1
        assert "Phase 58-part1" in part1
        closure = _read_adr(264)
        assert "完成" in closure
        assert "错字" in closure
        assert "wrongNum" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 58-part1 测试文件必须仍在"

    def test_architecture_declares_phase58_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 58 已收口完成" in arch
        assert "ADR-264" in arch


class TestGatewayRecordsCarrySessionErrorChars:
    def test_same_speed_chars_time_different_errors_distinguished(self) -> None:
        # 鉴别例：两场各打 500 字、速度同为 100 字/分、耗时同为 300 秒，
        # 一场错 10 字、一场错 50 字——前六列同高时错字列不再同高。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(
            _record(speed=100.0, time=300.0, charNum=500, wrongNum=10)
        )
        gateway.append_record(
            _record(speed=100.0, time=300.0, charNum=500, wrongNum=50)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 100.0
        assert records[0]["charNum"] == records[1]["charNum"] == 500
        assert records[0]["time"] == records[1]["time"] == 300.0
        assert records[0]["wrongNum"] == 50
        assert records[1]["wrongNum"] == 10

    def test_wrong_num_is_raw_value_not_derived_from_chars(self) -> None:
        # 脏数据下错误字数仍为原值：单场 10 字却错 25 字时 wrongNum 为 25，
        # 不由字数减正确字数反推（与摘要 total_error_chars 同款口径）。
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(charNum=10, wrongNum=25))
        assert gateway.get_records(50)[0]["wrongNum"] == 25

    def test_missing_or_invalid_wrong_num_normalizes_to_zero(self) -> None:
        gateway = TypingHistoryGateway(InMemoryTypingHistoryStore())
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, wrongNum="bad"))
        gateway.append_record(_record(speed=80.0, wrongNum=None))
        gateway.append_record(_record(speed=80.0, wrongNum=-5))
        records = gateway.get_records(50)
        assert [r["wrongNum"] for r in records] == [0, 0, 0, 0]


class TestRecentResultsRenderSessionErrorChars:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        code = _code(_read(RECENT))
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
        positions = [code.index(f"id: {header_id}") for header_id in HEADER_IDS]
        assert positions == sorted(positions), "十列顺序必须为既有九列 + 正确率末位"

    def test_error_header_width_and_alignment(self) -> None:
        code = _code(_read(RECENT))
        herr = code[code.index("id: hErr") :]
        assert "Layout.preferredWidth: 50" in herr[:400]
        assert "horizontalAlignment: Text.AlignRight" in herr[:400]

    def test_error_chars_format_integer_and_fallback(self) -> None:
        code = _code(_read(RECENT))
        assert "function _formatErrorChars(count)" in code
        assert (
            'if (count === undefined || count === null || count < 0) return "-";'
            in code
        )
        assert "isNaN(n)" in code
        assert 'return Math.trunc(n) + qsTr("字");' in code

    def test_delegate_cell_reads_row_wrong_num_at_row_end(self) -> None:
        code = _code(_read(RECENT))
        assert 'text: rowData ? _formatErrorChars(rowData.wrongNum) : "-"' in code
        # 行末单元格：耗时单元格仍在错字单元格之前。
        assert code.index("_formatSessionTime(rowData.time)") < code.index(
            "_formatErrorChars(rowData.wrongNum)"
        )

    def test_existing_columns_and_behaviour_untouched(self) -> None:
        code = _code(_read(RECENT))
        # 六列既有表头与取值原样不动。
        assert "function _formatSessionTime(seconds)" in code
        assert "Math.min(count * 36, 240)" in code
        assert "height: 36" in code
        assert "subtleColor" in code
        assert "if (ka >= 98)" in code
        assert "systemSuccessColor" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code
        # 错字列不直绑桥接，记录仍走页面下发的快照。
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestNeighbouringSurfacesUntouched:
    def test_stats_cards_nine_cards_with_total_correct_last(self) -> None:
        # Phase 57 的统计卡片八张原样不动：总错误字数仍在总耗时之后；
        # Phase 59-part1 演进：总正确字数在总错误字数之后、模型末位，九张。
        code = _code(_read(CARDS))
        assert 'qsTr("总耗时")' in code
        assert 'qsTr("总错误字数")' in code
        assert 'qsTr("总正确字数")' in code
        assert code.index('qsTr("总耗时")') < code.index('qsTr("总错误字数")')
        assert code.index('qsTr("总错误字数")') < code.index('qsTr("总正确字数")')
        assert "columns: width >= 760 ? 3 : 2" in code

    def test_trend_chart_error_metric_still_present(self) -> None:
        # Phase 53 的趋势图错误字指标原样不动。
        code = _code(_read(TREND))
        assert 'SegmentedItem { text: qsTr("错误字") }' in code
        assert "Number(displayData[i].errorChars)" in code
        assert "systemCriticalColor" in code

    def test_settings_daily_trend_total_ms_still_present(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图原样不动。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code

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
