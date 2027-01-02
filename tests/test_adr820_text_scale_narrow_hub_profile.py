"""ADR-820：文字放大 × 窄窗叠加收口（载文/开源文库/个人中心）。

盘点实证（真实 app 离屏探针，三页四档文字 × 560/800/1024）：
SegmentedItem 行高固定 32，150%/200% 时来源条/指标条 tab 文字
上下裁切；趋势指标条视口 150%×560 只剩 49px、200%×560 为 0；
分组条 200% 宽 462 超卡内宽 433；开源文库条目徽章高固定
16/18、元信息列固定 112，200% 时徽章文字溢出药丸、元信息
左省略成「…容 刚刚」。个人中心空态探针溢出为居中文本
boundingRect 假阳性（item 本体整宽居中），只把空态高随倍率。
上传页四档干净（只剩 FluentPage 容器 51px 既有项）。

决策：SegmentedItem 行高随内容（100% 仍 32）；趋势标题行改
GridLayout，指标视口将小于 120×倍率时落第二行独占整宽，
范围/分组条包横向 Flickable + 选中项跟随滚动；条目徽章与
元信息列随倍率（上限行宽一半）。文字一字不删，100%×宽窗
几何与改前一致（探针实测指标视口 140@560/444@1024 不变）。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_segmented_item_height_scales():
    item = _read("RinUI/components/Navigation/SegmentedItem.qml")
    assert "implicitHeight: Math.max(32, row.implicitHeight + 11)" in item
    mods = _read("RinUI/LOCAL_MODIFICATIONS.md")
    assert "## 31. SegmentedItem 行高随文字倍率" in mods


def test_trend_title_row_stacks_metric_strip():
    chart = _read("src/qml/profile/ProfileTrendChart.qml")
    assert "id: trendTitleGrid" in chart
    assert "120 * Utils.textScale + 10" in chart
    assert "Layout.columnSpan: trendTitleGrid._trendTitleStacked ? 2 : 1" in chart
    # 嵌套 GridLayout 的 fillWidth 不拉伸，显式父列宽
    assert "Layout.preferredWidth: parent.width" in chart
    # 范围/分组条横向滚动 + 选中跟随
    assert 'objectName: "trendRangeFlickable"' in chart
    assert 'objectName: "trendMetricGroupFlickable"' in chart
    assert chart.count("ensureRangeVisible(currentIndex)") == 2
    assert chart.count("ensureGroupVisible(currentIndex)") == 2


def test_repo_entries_badges_and_meta_scale():
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    assert panel.count("16 * Utils.textScale") == 5  # 组徽章 3 + 折叠图标宽高
    assert panel.count("18 * Utils.textScale") == 6  # 条目徽章 2 + 头部图标/忙碌 4
    assert "Math.min(112 * Utils.textScale," in panel
    assert "Math.min(132 * Utils.textScale," in panel
    assert "Layout.preferredHeight: 32 * Utils.textScale" in panel


def test_profile_empty_state_height_scales():
    recent = _read("src/qml/profile/ProfileRecentResults.qml")
    assert "Layout.preferredHeight: 60 * Utils.textScale" in recent
