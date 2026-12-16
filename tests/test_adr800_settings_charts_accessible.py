"""ADR-800：设置页图表无障碍收口。

ADR-799 只收了个人中心趋势图；设置页 CharStatsSyncSection 的
9 张 ChartView 图（按日趋势/质量分图/榜单柱状/单字历史五图+
区间图）同为裸 ChartView 无无障碍接口，图例与横轴标签已由
ADR-798 可读、图上的值读屏全静默。双区间发散图行内已有
「字 + 差值文本」可读，不重复建节点。

决策：每图 Graphic 角色 + 图名 + 数据摘要 description，摘要与
画线同源（recordedSeries/displayDays/displayEntries + 同款
_pointValue/_metricValue 清洗），精度与纵轴刻度同款；占位天
不进摘要、不报假 0，区间图 minMs 哨兵 0 不报，空态报空态句。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SETTINGS = ROOT / "src/qml/settings"

CHARTS = {
    "DailyTrendChart.qml": 'qsTr("按日击键与错误趋势图")',
    "DailyTrendMetricChart.qml": 'qsTr("按日%1图").arg(metricLabel)',
    "DailyRankingBarChart.qml": 'chartTitle + qsTr("榜单图")',
    "DailyCharHistoryChart.qml": 'qsTr("单字历史错误率图")',
    "DailyCharHistoryMetricChart.qml": 'qsTr("单字历史%1图").arg(metricLabel)',
    "DailyCharHistoryRangeChart.qml": 'qsTr("单字历史耗时区间图")',
    "DailyCharHistoryCorrectCountChart.qml": 'qsTr("单字历史正确字数图")',
    "DailyCharHistoryErrorCountChart.qml": 'qsTr("单字历史错误字数图")',
    "DailyCharHistoryTotalTimeChart.qml": 'qsTr("单字历史当日总耗时图")',
}


def _read(name: str) -> str:
    return (SETTINGS / name).read_text(encoding="utf-8")


def test_every_settings_chartview_is_accessible():
    # 设置页全部 ChartView 都在清单内，一张不漏、一张不多
    on_disk = {
        p.name
        for p in SETTINGS.glob("*Chart.qml")
        if "ChartView {" in p.read_text(encoding="utf-8")
    }
    assert on_disk == set(CHARTS)
    for name, label in CHARTS.items():
        src = _read(name)
        assert src.count("ChartView {") == 1, name
        assert src.count("Accessible.role: Accessible.Graphic") == 1, name
        assert f"Accessible.name: {label}" in src or label in src, name
        assert "Accessible.description: accessibleSummary" in src, name
        assert "property string accessibleSummary" in src, name
        # 摘要是浏览时读的，不主动播报刷屏
        assert "Accessible.announce" not in src, name


def test_history_summaries_share_recorded_source():
    for name in CHARTS:
        if "CharHistory" not in name:
            continue
        src = _read(name)
        # 与画线同源：只数有记录天，占位天不进摘要报假 0
        assert "var recorded = recordedSeries || []" in src, name
        assert 'return qsTr("暂无有记录天")' in src, name


def test_range_summary_skips_min_sentinel():
    src = _read("DailyCharHistoryRangeChart.qml")
    # minMs 哨兵 0 不是真最快，不进摘要
    assert "minMs > 0" in src
    assert 'qsTr("区间最高 %1 毫秒")' in src


def test_trend_and_ranking_empty_states():
    assert 'return qsTr("该区间内暂无日记录")' in _read("DailyTrendChart.qml")
    assert 'return qsTr("该区间内暂无日记录")' in _read("DailyTrendMetricChart.qml")
    ranking = _read("DailyRankingBarChart.qml")
    assert 'return qsTr("暂无达标字")' in ranking
    assert 'qsTr("共 %1 个字，第一名「%2」%3%4")' in ranking


def test_delta_chart_rows_already_readable():
    # 发散图无 ChartView，行内字与差值文本已由 ADR-798 可读，不另建节点
    src = _read("DailyRangeComparisonDeltaChart.qml")
    assert "ChartView {" not in src
    assert "accessibleSummary" not in src
