"""ADR-819：文字放大 × 窄窗叠加收口（跟打胶囊行 + 薄弱字页换列）。

盘点实证（真实 app 离屏探针，两页四档文字 × 560/800/1024）：
胶囊行 100%×560 溢窗 69px、200%×1024 溢 140px 且行高钉死
36 裁切；薄弱字页内容列被生成器四行 RowLayout 撑到 778px，
控件溢窗最多 324px、空态文字溢 629px。

决策：胶囊行 GridLayout 按可用宽/倍率算列数、高度随行数；
薄弱字四行换列 + minimumWidth 0 打破隐式宽循环；控件尺寸
随倍率；空态换行不撑列。
"""

from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_score_pills_wrap_by_width():
    score = _read("src/qml/typing/ScoreArea.qml")
    assert "GridLayout {  // ADR-819" in score
    assert "Math.floor((root.width - 28) / (102 * Utils.textScale))" in score
    assert "implicitHeight: Math.max(36, gridLayout.implicitHeight + 8)" in score
    layout = _read("src/qml/typing/TypingMainLayout.qml")
    # 胶囊区高度随行数，合计/字帖/分片条高度随倍率
    assert "Layout.preferredHeight: implicitHeight" in layout
    assert layout.count("30 * Utils.textScale") == 6
    assert layout.count("40 * Utils.textScale") == 2


def test_weak_generator_rows_wrap():
    gen = _read("src/qml/weakchars/WeakPracticeGenerator.qml")
    assert "readonly property bool wrapRows" in gen
    assert "width < 404 * Utils.textScale" in gen
    assert gen.count("GridLayout {  // ADR-819") == 4
    # 不以隐式宽撑出页面列，否则 wrapRows 永不触发
    assert gen.count("Layout.minimumWidth: 0") >= 9
    assert gen.count("Layout.preferredWidth: 96 * Utils.textScale") == 3
    assert "Layout.preferredWidth: 120 * Utils.textScale" in gen
    assert gen.count("Layout.columnSpan:") == 2


def test_weak_panels_and_card_scale():
    sort_bar = _read("src/qml/weakchars/WeakCharsSortBar.qml")
    assert "Layout.preferredWidth: 140 * Utils.textScale" in sort_bar
    weight = _read("src/qml/weakchars/WeakCharsWeightPanel.qml")
    assert "GridLayout {  // ADR-819" in weight
    assert weight.count("Layout.preferredWidth: 56 * Utils.textScale") == 3
    card = _read("src/qml/weakchars/WeakCharsCharCard.qml")
    assert "height: 72 * Utils.textScale" in card
    assert "Layout.preferredWidth: 48 * Utils.textScale" in card
    assert card.count("elide: Text.ElideRight  // ADR-819") == 5


def test_empty_state_wraps_not_stretches():
    empty = _read("src/qml/components/EmptyState.qml")
    assert "wrapMode: Text.Wrap" in empty
    assert "Layout.minimumWidth: 0" in empty
