"""TypingMainLayout 跟打区高度拖动（ADR-146 子部分 2）。

仅做 QML 文本断言；不启动 Qt 渲染。
"""

from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
LAYOUT = PROJECT_ROOT / "src/qml/typing/TypingMainLayout.qml"


def test_typing_main_layout_supports_resizing_upper_pane():
    source = LAYOUT.read_text(encoding="utf-8")

    assert "property real upperPaneHeight" in source
    assert (
        "property real upperPaneHeight: root.lineHeight > 0 ? root.lineHeight * 4 : 80"
        in source
    )
    assert "readonly property real upperPaneMinHeight" in source
    assert "readonly property real upperPaneMaxHeight: 600" in source
    assert "property bool resizingUpperPane: false" in source
    assert "function setUpperPaneHeight(height)" in source
    assert "Layout.preferredHeight: root.upperPaneHeight" in source
    assert "Layout.minimumHeight: root.upperPaneMinHeight" in source
    assert "id: upperPaneResizeHandle" in source
    assert "cursorShape: Qt.SizeVerCursor" in source
    assert "root.setUpperPaneHeight" in source
    assert "root.resizingUpperPane = true" in source
    assert "acceptedButtons: Qt.NoButton" in source
