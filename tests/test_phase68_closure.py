"""Phase 68 完成宣告收口门禁（见 ADR-284）。

审计 Phase 68 的既定范围是否全部落地：part1（ADR-283：个人中心
最近成绩表单场正确率列——历史记录自带单场字数 charNum 与单场错误
字数 wrongNum（网关 _normalize_record 以 _safe_int 归一：缺失 /
非法归一为 0，负值钳制为 0），趋势图已在 Phase 55-part1 下发逐周期
accuracy（周期内正确字数 / 字数 × 100，取整 1 位小数），统计卡片
已在 Phase 67-part1 下发全库平均正确率（各场正确率原值的均值），
但最近成绩表（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度）仍无单场正确率：同速度同键准同字数的两场在
最近成绩表上看不出字符正确率的差别（例如两场各打 100 字、速度
同为 60、键准同为 90.0，一场错 5 字一场错 15 字，键准列同高，
正确率 95.0% 与 85.0% 仍需逐场心算；趋势图正确率是逐周期汇总比值，
也分不出同周期内的两场；统计卡片平均正确率是全库均值，同样分不出
单场）。
本轮：记录 charNum / wrongNum 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“正确率”列（表头末位、行末单元格），
单场正确率由行内 charNum − wrongNum 派生（下限钳制为 0，防脏数据
wrongNum 大于 charNum，与摘要 average_accuracy 的单场原值、趋势
accuracy 同款派生口径），数值 1 位小数、单位“%”，与键准列同款
百分数量纲、阈值着色（≥98 成功色、≥95 提示色）；字数为 0 的场无
正确率可言、缺失 / 非法 / 负值以 "-" 兜底。既有九列顺序、取值、
行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、
统计卡片、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
只把 part1 既定范围固化为自动化门禁并宣告 Phase 68 完成。
不联网、不启动 UI；QML 真实加载由 tests/ui_probe 冒烟覆盖。

编号说明：Phase 68 的 ADR 是连续的——283（part1），本收口为 284。
"""

import re
from datetime import date
from pathlib import Path

from src.backend.application.gateways.typing_history_gateway import (
    TypingHistoryGateway,
)

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
SNAPSHOT = PROFILE_DIR / "ProfileSnapshot.qml"
CARDS = PROFILE_DIR / "ProfileStatsCards.qml"
TREND = PROFILE_DIR / "ProfileTrendChart.qml"
RECENT = PROFILE_DIR / "ProfileRecentResults.qml"
SETTINGS_TREND = REPO_ROOT / "src/qml/settings/DailyTrendMetricChart.qml"
ERROR_COUNT_CHART = REPO_ROOT / "src/qml/settings/DailyCharHistoryErrorCountChart.qml"
CORRECT_COUNT_CHART = (
    REPO_ROOT / "src/qml/settings/DailyCharHistoryCorrectCountChart.qml"
)
PART1_TEST = REPO_ROOT / "tests/test_phase68_part1_recent_results_accuracy.py"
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
CARD_LABELS = [
    "今日字数",
    "总字数",
    "平均速度",
    "最高速度",
    "平均键准",
    "总场次",
    "总耗时",
    "总错误字数",
    "总正确字数",
    "最高峰值速度",
    "平均正确率",
    # Phase 70-part1 演进：卡片随平均峰值速度下发而扩为十二张（见 ADR-287），
    # 平均峰值速度末位。
    "平均峰值速度",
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


class TestPhase68Adrs:
    def test_part1_and_closure_adrs_exist(self) -> None:
        part1 = _read_adr(283)
        assert "正确率" in part1
        assert "_formatAccuracy" in part1
        assert "Phase 68-part1" in part1
        closure = _read_adr(284)
        assert "完成" in closure
        assert "正确率" in closure
        assert "_formatAccuracy" in closure
        # 收口 ADR 必须明言仍未做的事项，不许把阻塞项写成已完成。
        assert "多设备水位同步" in closure
        assert "52dazi" in closure

    def test_part1_test_file_still_present(self) -> None:
        assert PART1_TEST.exists(), "Phase 68-part1 测试文件必须仍在"

    def test_architecture_declares_phase68_closed(self) -> None:
        arch = _read(ARCH)
        assert "Phase 68 已收口完成" in arch
        assert "ADR-284" in arch


class TestGatewaySessionAccuracyCaliber:
    def _gateway(self, records):
        return TypingHistoryGateway(InMemoryTypingHistoryStore(records))

    def test_same_speed_key_accuracy_chars_different_accuracy_differs(self) -> None:
        # 鉴别例：两场速度 / 键准 / 字数完全相同（60 / 90.0 / 100 字），
        # 只错字数不同（5 与 15）——最近成绩表前九列同高，正确率列
        # 95.0% 与 85.0% 不再同高。
        gateway = self._gateway(
            [
                _record(speed=60.0, keyAccuracy=90.0, charNum=100, wrongNum=5),
                _record(speed=60.0, keyAccuracy=90.0, charNum=100, wrongNum=15),
            ]
        )
        records = gateway.get_records(50)
        assert records[0]["speed"] == records[1]["speed"] == 60.0
        assert records[0]["keyAccuracy"] == records[1]["keyAccuracy"] == 90.0
        assert records[0]["charNum"] == records[1]["charNum"] == 100
        assert (
            TypingHistoryGateway._accuracy(
                records[0]["charNum"], records[0]["wrongNum"]
            )
            == 95.0
        )
        assert (
            TypingHistoryGateway._accuracy(
                records[1]["charNum"], records[1]["wrongNum"]
            )
            == 85.0
        )

    def test_accuracy_is_not_key_accuracy(self) -> None:
        # 正确率不是键准：单场键准 80.0（击键准确率），错字 0，
        # 正确率 100.0（字符正确字数占比，见 ADR-273）。
        gateway = self._gateway(
            [_record(speed=60.0, keyAccuracy=80.0, charNum=100, wrongNum=0)]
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

    def test_zero_chars_has_no_accuracy(self) -> None:
        # 字数为 0 的场无正确率可言：网关逐周期口径为 0.0，行内显示侧
        # 以 "-" 兜底（见 _accuracyValue 的 null 分支）。
        assert TypingHistoryGateway._accuracy(0, 0) == 0.0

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


class TestRecentResultsAccuracyColumn:
    def test_ten_headers_in_order_with_accuracy_last(self) -> None:
        code = _read(RECENT)
        for label in HEADER_LABELS:
            assert f'text: qsTr("{label}")' in code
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
        assert "100.0 * Math.max(c - w, 0) / c" in code

    def test_accuracy_value_null_for_zero_chars(self) -> None:
        code = _read(RECENT)
        value = code[code.index("function _accuracyValue") :]
        assert "c <= 0) return null" in value[:800]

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


class TestExistingColumnsUntouched:
    def test_existing_nine_columns_and_behaviour_untouched(self) -> None:
        code = _read(RECENT)
        assert "function _formatSessionTime(seconds)" in code
        assert "function _formatErrorChars(count)" in code
        assert "function _formatCorrectChars(charNum, wrongNum)" in code
        assert "function _formatPeakSpeed(value)" in code
        # 行高 36、上限 240、斑马纹、右键复制、无记录占位均不动。
        assert "height: 36" in code
        assert "Math.min(count * 36, 240)" in code
        assert "index % 2 === 0" in code
        assert "copyToClipboard(data.scoreText)" in code
        assert "暂无历史记录，打完一局后会自动记录" in code

    def test_accuracy_column_does_not_bind_bridge_directly(self) -> None:
        # 正确率列不直绑桥接属性，记录仍走页面下发的快照。
        code = _read(RECENT)
        assert "appBridge.typingHistoryRecords" not in code
        assert "property var typingHistoryRecords: []" in code


class TestNeighbouringSurfacesUntouched:
    def test_trend_chart_seventeen_metrics_unchanged(self) -> None:
        # Phase 133 的趋势图四十九指标原样不动：最近成绩表只补正确率列，
        # 不动趋势图（趋势逐周期正确率是周期内汇总比值、最近成绩表
        # 正确率是单场原值，口径见 ADR-257/283）。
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

    def test_stats_cards_twelve_cards_unchanged(self) -> None:
        # Phase 70-part1 演进：统计卡片十二卡，平均峰值速度在平均正确率
        # 之后、模型末位；最近成绩表只补正确率列，不动统计卡片（统计卡片
        # 平均正确率是各场正确率原值的均值、最近成绩表正确率是单场原值，
        # 口径见 ADR-281/283）。
        code = _code(_read(CARDS))
        positions = [code.index(f'qsTr("{label}")') for label in CARD_LABELS]
        assert positions == sorted(positions), (
            "十二卡顺序必须为今日字数 / 总字数 / 平均速度 / 最高速度 / "
            "平均键准 / 总场次 / 总耗时 / 总错误字数 / 总正确字数 / "
            "最高峰值速度 / 平均正确率 / 平均峰值速度，平均峰值速度末位"
        )
        assert "columns: width >= 760 ? 3 : 2" in code
        assert "typingHistoryAverageAccuracy.toFixed(1)" in code
        assert "typingHistoryAveragePeakSpeed.toFixed(1)" in code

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
        assert "ProfileTrendChart {" not in code
        assert "ProfileStatsCards {" not in code
