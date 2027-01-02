"""ADR-799：图表 / 分段组 / 打字进度无障碍收口。

探针实证（QAccessible 激活后查接口）：裸 ChartView 无无障碍
接口，趋势图柱值读屏全静默（横轴日期标签已由 ADR-798 可读，
值没有）；Segmented 是 PageTabList、子项 PageTab 带名与选中态，
但组名为空，8 组分段选择读屏只听见一串无上下文的 tab；
TypingProgressBar 是自绘 Rectangle，无接口，打字进度静默
（RinUI ProgressBar 4 处实例已在 ADR-795 命名）。

决策：图表给 Graphic 角色 + 名 + 数据摘要 description（当前
指标名取选中项文字、周期数、最高、最近，精度与纵轴同款）；
8 组 Segmented 补组名；打字进度条给 ProgressBar 角色 + 名，
百分比走 description（QML 无 value 接口可设），不 announce
防逐字刷屏。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

SEGMENTED_GROUPS = {
    "src/qml/profile/ProfileTrendChart.qml": [
        "总量指标",
        "速率指标",
        "平均指标",
        "峰值指标",
        "平均峰值指标",
        "趋势范围",
        "指标分组",
    ],
    "src/qml/hub/HubSourceSwitcher.qml": ["文本来源"],
}


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_typing_progress_bar_accessible():
    src = _read("src/qml/typing/TypingProgressBar.qml")
    assert "Accessible.role: Accessible.ProgressBar" in src
    assert 'Accessible.name: qsTr("打字进度")' in src
    # 百分比钳制 [0,1] 且 NaN 兜底 0，不 announce 防逐字刷屏
    assert "Math.max(0, Math.min(1, isFinite(progress) ? progress : 0))" in src
    assert "Accessible.announce" not in src


def test_segmented_groups_named():
    for rel, names in SEGMENTED_GROUPS.items():
        src = _read(rel)
        # 每组 Segmented 恰好一个组名，不多不少
        assert src.count("Segmented {") == len(names), rel
        for name in names:
            assert f'Accessible.name: qsTr("{name}")' in src, (rel, name)


def test_trend_chart_accessible_summary():
    src = _read("src/qml/profile/ProfileTrendChart.qml")
    assert "Accessible.role: Accessible.Graphic" in src
    assert 'Accessible.name: qsTr("打字趋势图")' in src
    assert "Accessible.description: trendChart.accessibleSummary" in src
    # 摘要：指标名取当前组条选中项文字，与可见选中态同源
    assert "sel.currentItem.text" in src
    assert 'qsTr("%1，共 %2 个周期，最高 %3，最近 %4")' in src
    # 无数据与空态占位文案一致，不报假摘要
    assert 'return qsTr("暂无趋势数据")' in src
    # 精度与纵轴刻度同源，不另发明一套
    assert 'axisLabelFormat === "%.2f"' in src
