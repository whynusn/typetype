"""个人中心打字趋势子系统组件化接口测试（Phase 4-part35）。

无需 Qt 的静态接口交叉检查：ProfilePage 的打字趋势区块
（趋势范围切换 + 柱状趋势图 + 自定义横轴标签 + 无数据占位）
必须整体位于 profile/ProfileTrendChart 内，页面只做实例化，
组件不直写页面其他区块的状态与控件。

关键语义（逐字保留原页面实现）：
- 范围切换：Segmented 默认 currentIndex 为 1（按天），四项
  按小时 / 按天 / 按周 / 按月，切换时按索引映射
  hour/day/week/month 调 appBridge.setTrendRange；
- 趋势数据：源自 appBridge.typingHistoryDailyTrend，派生
  displayData / hasData / maxChars / axisMax / labelStride /
  plotLeft / plotWidth / axisLabelWidth / chartValues /
  chartCategories，柱宽按条数分档（>30 时 0.45，否则 0.72）；
- 横轴标签：formatAxisLabel 按 period 分支（hour 取 11-13 位
  + “时”、week 取 “-W” 后缀 + “第 N 周”、month 取 5-7 位
  + “月”，其余取 5-10 位），labelStride > 1 时隔行留空；
- 图表：ChartView + BarCategoryAxis（透明标签）+ ValueAxis
  （min 0、max axisMax、tickCount 4）+ BarSeries/BarSet，
  无数据时 EmptyState 占位文案为“暂无趋势数据”；
- 间距常量：原页面根属性 __sm=8、__md=16 在组件内自给，
  页面不再供给；组件桥接经上下文 appBridge 直引。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
PROFILE_DIR = REPO_ROOT / "src/qml/profile"
PAGE = REPO_ROOT / "src/qml/pages/ProfilePage.qml"
COMPONENT = PROFILE_DIR / "ProfileTrendChart.qml"
QMLDIR = PROFILE_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing ProfileTrendChart.qml"
    qmldir = _read(QMLDIR)
    assert "module profile" in qmldir
    assert re.search(
        r"^ProfileTrendChart 254\.0 ProfileTrendChart\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for ProfileTrendChart"


def test_component_holds_trend_range_and_chart():
    code = _code(_read(COMPONENT))
    assert "Frame {" in code
    assert 'text: qsTr("打字趋势")' in code
    # 范围切换
    assert "id: trendRangeSelector" in code
    assert "currentIndex: 1" in code
    assert '["hour", "day", "week", "month"][currentIndex]' in code
    assert "appBridge.setTrendRange(range)" in code
    # 趋势数据派生
    assert "id: trendChart" in code
    # ADR-146 子部分 3：趋势改走页面下发的快照
    assert "property var typingHistoryDailyTrend: []" in code
    assert "property var trendData: typingHistoryDailyTrend" in code
    assert "appBridge.typingHistoryDailyTrend" not in code
    assert "property var displayData" in code
    assert "property bool hasData" in code
    assert "property real maxChars" in code
    assert "property real axisMax" in code
    assert "property int labelStride" in code
    assert "property real plotLeft" in code
    assert "property real plotWidth" in code
    assert "property real axisLabelWidth" in code
    assert "property var chartValues" in code
    assert "property var chartCategories" in code
    assert "function formatAxisLabel(item, index)" in code
    assert "displayData.length > 30 ? 0.45 : 0.72" in code
    # 图表本体与无数据占位
    assert "ChartView {" in code
    assert "id: trendChartView" in code
    assert "BarCategoryAxis {" in code
    assert "ValueAxis {" in code
    assert "BarSeries {" in code
    assert "BarSet {" in code
    assert "暂无趋势数据" in code
    # 间距常量组件内自给
    assert "readonly property int __sm: 8" in code
    assert "readonly property int __md: 16" in code
    for forbidden in (
        "typingHistoryCount",
        "typingHistoryRecords",
        "historyList",
        "todayTypedChars",
        "totalTypedChars",
        "LocalArticle",
        "SettingsPage",
    ):
        assert forbidden not in code, f"component must not reference {forbidden}"


def test_component_axis_label_branches():
    code = _code(_read(COMPONENT))
    assert 'period === "hour"' in code
    assert 'period === "week"' in code
    assert 'period === "month"' in code
    assert '"-W"' in code
    assert "labelStride > 1" in code


def test_page_only_instantiates_trend_chart():
    code = _code(_read(PAGE))
    assert "ProfileTrendChart {" in code
    assert "Layout.fillWidth: true" in code
    for residue in (
        "trendChart",
        "trendChartView",
        "trendRangeSelector",
        "setTrendRange",
        "formatAxisLabel",
        "chartValues",
        "chartCategories",
        "ChartView",
        "BarCategoryAxis",
        "BarSeries",
    ):
        assert residue not in code, f"page must not hold {residue}"
    # 页面不再直接用 QtCharts：图表导入随组件迁移。
    assert "import QtCharts" not in code
    # 页面其余区块在本轮（Phase 4-part36）已随整页组件化迁出：
    # 最近成绩由 ProfileRecentResults 持有，页面只做实例化与快照持有
    # （ADR-146 子部分 3：页面快照读取含 typingHistoryDailyTrend /
    # typingHistoryRecords，属快照持有而非 UI 本体）。
    assert "ProfileRecentResults {" in code
    assert "historyList" not in code
