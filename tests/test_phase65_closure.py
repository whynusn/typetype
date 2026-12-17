"""Phase 65 完成宣告收口门禁（见 ADR-278）。

审计 Phase 65 的既定范围是否全部落地：part1（ADR-277：个人中心
最近成绩表单场峰值速度列——历史记录自带单场峰值速度 peakSpeed
（单场内的峰值速度 ctx.peaks.speed，metrics.py 以
history_key="peakSpeed" 落库，网关 _normalize_record 以 _safe_float
归一：缺失 / 非法归一为 0.0，负值不钳制、由显示侧兜底，与单场 time
同款），趋势图已在 Phase 64-part1 下发逐周期 peakSpeed（周期内各场
peakSpeed 原值的最大值），但最近成绩表（日期 / 段 / 速度 / 键准 /
字数 / 耗时 / 错字 / 正确字）仍无单场峰值速度：同速度同字数同耗时
同错字数的两场在最近成绩表上看不出单场内瞬时峰值的差别（例如两场
各打 100 字、速度同为 60、一场峰值 120 一场峰值 150，速度列同高，
峰值仍需心算；趋势图峰值速度是逐周期最大值，也分不出同周期内的
两场）。本轮：记录 peakSpeed 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“峰值速度”列（表头末位、行末单元格），
单场峰值速度读逐场 peakSpeed 原值、数值 1 位小数，与速度列同款
无单位裸数显示、柱色主色（速率量纲，与趋势图峰值速度指标同款，
见 ADR-275）；缺失 / 非法 / 负值以 "-" 兜底。既有八列顺序、取值、
行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、
统计卡片、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 65 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 65 的 ADR 是连续的——277（part1），本收口为 278。
"""

import re
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
PART1_TEST = REPO_ROOT / "tests/test_phase65_part1_recent_results_peak_speed.py"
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
]
METRIC_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "正确率",
    "速度",
    "场次",
    "最高速度",
    "键准",
    "峰值速度",
    "平均峰值速度",
    "平均正确率",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "平均码长",
    "平均打词率",
    "峰值码长",
    "平均峰值码长",
    "峰值击键",
    "平均峰值击键",
    "平均击键",
    "平均有效速度",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "平均错字",
    "峰值错字",
    "平均修正",
    "峰值修正",
    "平均退格",
    "峰值退格",
    "平均标顶",
    "峰值标顶",
    "平均耗时",
    "峰值耗时",
    "平均字数",
    "峰值字数",
    "平均正确字数",
    "峰值正确字数",
    "平均击键总数",
    "峰值击键总数",
    "总击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "峰值最长连对",
]

# ADR-468：指标条已按统计口径分组（总量 / 速率 / 平均 / 峰值 / 平均峰值）；
# 文件内文案顺序是组顺序，扁平顺序由 metricGroupFlatIndices 还原——
# 顺序断言用此表，集合与缺省仍以 METRIC_LABELS 为准。
GROUP_ORDER_LABELS = [
    "字数",
    "耗时",
    "错误字",
    "正确字",
    "场次",
    "总击键数",
    "总修正次数",
    "总退格次数",
    "总标顶次数",
    "总击键总数",
    "正确率",
    "速度",
    "键准",
    "平均正确率",
    "平均码长",
    "平均打词率",
    "平均击键",
    "平均有效速度",
    "平均错字",
    "平均修正",
    "平均退格",
    "平均标顶",
    "平均耗时",
    "平均字数",
    "平均正确字数",
    "平均击键总数",
    "平均最慢字耗时",
    "平均最长连对",
    "平均最长连错",
    "最高速度",
    "峰值速度",
    "峰值码长",
    "峰值击键",
    "峰值有效速度",
    "峰值正确率",
    "峰值打词率",
    "峰值键准",
    "峰值错字",
    "峰值修正",
    "峰值退格",
    "峰值标顶",
    "峰值耗时",
    "峰值字数",
    "峰值正确字数",
    "峰值击键总数",
    "峰值最长连对",
    "平均峰值速度",
    "平均峰值码长",
    "平均峰值击键",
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


class TestPhase65Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(277)
        assert "峰值速度" in part1
        assert "peakSpeed" in part1
        assert "Phase 65-part1" in part1
        closure = _read_adr(278)
        assert "完成" in closure
        assert "峰值速度" in closure
        assert "peakSpeed" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 65-part1 测试文件必须仍在"

    def test_architecture_declares_phase65_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 65 已收口完成" in arch
        assert "ADR-278" in arch


class TestGatewayRecentPeakSpeedCaliber:
    def _gateway(self, records):
        return TypingHistoryGateway(InMemoryTypingHistoryStore(records))

    def test_same_speed_same_chars_same_time_same_errors_different_peak_differs(
        self,
    ) -> None:
        # 鉴别例：两场各打 100 字、速度同为 60、耗时同为 300 秒、
        # 错字同为 5——前八列同高时峰值速度列 120.0 与 150.0 不再同高。
        gateway = self._gateway([])
        gateway.append_record(
            _record(speed=60.0, time=300.0, wrongNum=5, peakSpeed=120.0)
        )
        gateway.append_record(
            _record(speed=60.0, time=300.0, wrongNum=5, peakSpeed=150.0)
        )
        records = gateway.get_records(50)
        assert len(records) == 2
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert records[0]["time"] == records[1]["time"] == 300.0
        assert records[0]["wrongNum"] == records[1]["wrongNum"] == 5
        assert records[0]["peakSpeed"] == 150.0
        assert records[1]["peakSpeed"] == 120.0

    def test_peak_speed_is_not_max_speed(self) -> None:
        # 峰值速度不是最高速度：两场 speed 同为 60.0（摘要 max_speed
        # 60.0），peakSpeed 各 100 与 200，峰值速度列不同高。
        gateway = self._gateway([])
        gateway.append_record(_record(speed=60.0, peakSpeed=100.0))
        gateway.append_record(_record(speed=60.0, peakSpeed=200.0))
        assert gateway.get_summary()["max_speed"] == 60.0
        records = gateway.get_records(50)
        assert [r["peakSpeed"] for r in records] == [200.0, 100.0]

    def test_missing_or_invalid_peak_speed_normalizes_to_zero(self) -> None:
        gateway = self._gateway([])
        gateway.append_record(_record(speed=80.0))
        gateway.append_record(_record(speed=80.0, peakSpeed="bad"))
        gateway.append_record(_record(speed=80.0, peakSpeed=None))
        records = gateway.get_records(50)
        assert [r["peakSpeed"] for r in records] == [0.0, 0.0, 0.0]

    def test_negative_peak_speed_kept_by_gateway_guarded_by_formatter(self) -> None:
        # 负值不在网关层归零：归一化只接非法 / 缺失，显示侧
        # _formatPeakSpeed 的 value < 0 分支兜底 "-"（与单场 time
        # 同款“负值由显示侧兜底”，见 Phase 51 收口）。
        gateway = self._gateway([])
        gateway.append_record(_record(speed=80.0, peakSpeed=-30.0))
        assert gateway.get_records(50)[0]["peakSpeed"] == -30.0
        code = _read(RECENT)
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )


class TestRecentResultsPeakSpeedColumn:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        code = _read(RECENT)
        assert "id: hPeak" in code
        assert 'text: qsTr("峰值速度")' in code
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

    def test_peak_header_width_alignment_and_primary_color(self) -> None:
        code = _read(RECENT)
        hpeak = code[code.index("id: hPeak") :]
        assert "Layout.preferredWidth: 70" in hpeak[:400]
        assert "horizontalAlignment: Text.AlignRight" in hpeak[:400]
        # 行末峰值速度单元格柱色主色（速率量纲，与速度列同款）：
        # 正确字单元格到峰值速度单元格之间的片段含强调文字色。
        correct = code.index("_formatCorrectChars(rowData.charNum, rowData.wrongNum)")
        peak = code.index("_formatPeakSpeed(rowData.peakSpeed)")
        # ADR-809：主色文字迁 textAccentColor（悬停底 primary 4.33:1 不过 AA）
        assert "textAccentColor" in code[correct:peak]

    def test_peak_speed_format_one_decimal_and_fallback(self) -> None:
        code = _read(RECENT)
        assert "function _formatPeakSpeed(value)" in code
        assert (
            'if (value === undefined || value === null || value < 0) return "-";'
            in code
        )
        assert "isNaN(v)" in code
        assert "return v.toFixed(1);" in code

    def test_delegate_cell_reads_row_peak_speed_at_row_end(self) -> None:
        code = _read(RECENT)
        assert 'text: rowData ? _formatPeakSpeed(rowData.peakSpeed) : "-"' in code
        # 行末单元格：正确字单元格仍在峰值速度单元格之前。
        assert code.index(
            "_formatCorrectChars(rowData.charNum, rowData.wrongNum)"
        ) < code.index("_formatPeakSpeed(rowData.peakSpeed)")

    def test_recent_results_still_fed_from_snapshot_not_bridge(self) -> None:
        code = _read(RECENT)
        assert "property var typingHistoryRecords: []" in code
        assert "appBridge.typingHistoryRecords" not in code
        # 峰值速度列不进导出：最近成绩表只做展示与右键复制 scoreText。
        assert "export" not in code.lower()


class TestExistingEightColumnsUntouched:
    def test_existing_eight_columns_order_values_and_formatters(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS[:8]:
            assert f'text: qsTr("{label}")' in code
        # 既有八列取值与格式化函数原样不动。
        assert "function _formatSessionTime(seconds)" in code
        assert "function _formatErrorChars(count)" in code
        assert "function _formatCorrectChars(charNum, wrongNum)" in code
        assert "Number(rowData.speed).toFixed(1)" in code
        assert 'rowData.charNum + qsTr("字")' in code

    def test_row_height_zebra_key_accuracy_coloring_unchanged(self) -> None:
        code = _read(RECENT)
        assert "height: 36" in code
        assert "Math.min(count * 36, 240)" in code
        assert "index % 2 === 0" in code
        assert "subtleColor" in code
        assert (
            "if (ka >= 98) return Theme.currentTheme.colors.systemSuccessColor;" in code
        )
        assert (
            "if (ka >= 95) return Theme.currentTheme.colors.systemAttentionColor;"
            in code
        )

    def test_right_click_copy_and_empty_state_unchanged(self) -> None:
        code = _read(RECENT)
        # ADR-790：左键点行同步焦点行，右键仍复制该行。
        assert "acceptedButtons: Qt.LeftButton | Qt.RightButton" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录" in code
        assert "Layout.minimumHeight: 60" in code


class TestNeighbouringSurfacesUntouched:
    def test_trend_chart_seventeen_metrics_unchanged(self) -> None:
        # Phase 133 的趋势图四十九指标原样不动：最近成绩表只补峰值速度列，
        # 不动趋势图（趋势峰值速度是逐周期最大值、最近成绩表峰值速度
        # 是单场原值，口径见 ADR-275/277）。
        code = _code(_read(TREND))
        assert "id: trendMetricSelector" in code
        positions = [
            code.index(f'SegmentedItem {{ text: qsTr("{label}") }}')
            for label in GROUP_ORDER_LABELS
        ]
        assert positions == sorted(positions), (
            "ADR-468：指标条已按统计口径分组，文件内文案顺序须为组顺序"
            "（总量 / 速率 / 平均 / 峰值 / 平均峰值）；扁平顺序由 "
            "metricGroupFlatIndices 还原，见 test_adr468_trend_metric_grouping.py"
        )
        assert "property real maxPeakSpeed" in code
        assert "Number(displayData[i].peakSpeed)" in code

    def test_stats_cards_twelve_cards_with_average_peak_speed_last(self) -> None:
        # Phase 50 / 57 / 59 的统计卡片九卡原样不动；Phase 65 本轮
        # 不给统计卡片加峰值速度卡片；Phase 66-part1 演进：统计卡片
        # 十张，最高峰值速度在总正确字数之后、模型末位；Phase 67-part1
        # 演进：统计卡片十一张，平均正确率在最高峰值速度之后、模型末位；
        # Phase 70-part1 演进：统计卡片十二张，平均峰值速度在平均正确率
        # 之后、模型末位。
        code = _code(_read(CARDS))
        for label in [
            "今日字数",
            "平均速度",
            "平均键准",
            "总字数",
            "总耗时",
            "总场次",
            "最高速度",
            "总错误字数",
            "总正确字数",
            "最高峰值速度",
            "平均正确率",
            "平均峰值速度",
        ]:
            assert f'qsTr("{label}")' in code
        assert code.index('qsTr("平均键准")') < code.index('qsTr("总场次")')
        assert code.index('qsTr("总正确字数")') < code.index('qsTr("最高峰值速度")')
        assert code.index('qsTr("最高峰值速度")') < code.index('qsTr("平均正确率")')
        assert code.index('qsTr("平均正确率")') < code.index('qsTr("平均峰值速度")')
        assert "columns: width >= 760 ? 3 : 2" in code

    def test_settings_daily_trend_and_single_char_charts_untouched(self) -> None:
        # Phase 38 的设置页按日趋势当日总耗时分图原样不动。
        code = _read(SETTINGS_TREND)
        assert 'metricField === "total_ms"' in code
        assert 'metricField === "avg_ms"' in code
        # Phase 34 / 35 的单字轨迹错误字数与正确字数折线图原样不动。
        assert ERROR_COUNT_CHART.exists()
        assert "systemCriticalColor" in _read(ERROR_COUNT_CHART)
        assert CORRECT_COUNT_CHART.exists()
        assert "systemSuccessColor" in _read(CORRECT_COUNT_CHART)

    def test_recent_results_does_not_touch_other_components(self) -> None:
        code = _code(_read(RECENT))
        assert "ProfileStatsCards {" not in code
        assert "ProfileTrendChart {" not in code
