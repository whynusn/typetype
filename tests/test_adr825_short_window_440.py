"""ADR-825：短窗重排——最小窗高 520→440。

盘点实证（真实 app 离屏探针，六页 × 560/1024 ×
440/400/360 × 100/200%）：页面内容均由页内滚动承接，
440 高下无不可达内容；真裁切只有两处——导航底区
20% 高度上限在 440 高下为 80px < 两项自然高 82px，
末项（设置）bottom=450 出窗 10px，且缩窗后
contentY 不贴底；跟打页底部合计条标题在
200%×560 换行两行（高 82 > 条高 60），下半出窗
17px（520 高下同样溢出条外）。九弹窗 200%×560×440
全部 y=12、h≤416 不溢出（ADR-822/823 钳制承接）。

决策：最小窗高降到 440；导航顶/底固定区先保两项
自然高（≤96px）再按 20% 上限滚动，底区视口高变化
时保持贴底；合计条两段文字单行省略。文字不删。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_minimum_window_height_440():
    main = _read("src/qml/Main.qml")
    assert "minimumWidth: 560" in main
    assert "minimumHeight: 440" in main


def test_nav_fixed_sections_keep_natural_height():
    bar = _read("RinUI/components/Navigation/NavigationBar.qml")
    # 顶/底区同口径：20% 上限与两项自然高（≤96）取大。
    assert bar.count("Math.min(topNavigationColumn.implicitHeight, 96)") == 1
    assert bar.count("Math.min(bottomNavigationColumn.implicitHeight, 96)") == 1
    assert bar.count("(parent.height - 40) * 0.2") == 2


def test_nav_bottom_stays_pinned_on_resize():
    bar = _read("RinUI/components/Navigation/NavigationBar.qml")
    assert "onHeightChanged" in bar
    assert "contentY = contentHeight - height" in bar


def test_totals_bar_single_line_elide():
    totals = _read("src/qml/typing/TypingTotalsBar.qml")
    assert totals.count("maximumLineCount: 1") == 2
    assert totals.count("wrapMode: Text.NoWrap") == 2
    assert totals.count("elide: Text.ElideRight") == 2
