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


def test_resize_handle_has_keyboard_equivalent_adr452():
    """ADR-452（R4 第三遍，I18b）：上 pane 高度拖动柄键盘等价。

    此前柄是纯 MouseArea 拖动，键盘用户够不到高度调节。现柄进 Tab 链，
    上 / 下键按一行行高调高度（行高为 0 时退 10px），焦点环是分隔线上
    叠一条 3px 主色带（子项溢出绘制，不改布局高度）；鼠标点柄同步键盘
    焦点（ADR-449 I4 同款）。
    """
    source = LAYOUT.read_text(encoding="utf-8")

    # 焦点环颜色由页面以主题主色供给，布局本体不直读主题（回退灰同款约定）。
    assert 'property color focusAccentColor: "#0078d4"' in source
    assert 'objectName: "typingMainLayout"' in source

    # 柄进 Tab 链 + 上下键调高度 + 事件受理（不冒泡到页面快捷键）。
    assert 'objectName: "upperPaneResizeHandle"' in source
    assert "activeFocusOnTab: true" in source
    assert "Keys.onUpPressed: function(event) {" in source
    assert "Keys.onDownPressed: function(event) {" in source
    # ADR-804：上下键收进 _adjustByKeyboard 共用入口（真变才
    # 播报新高度），仍经 setUpperPaneHeight 钳制。
    assert "root.setUpperPaneHeight(before + direction * step)" in source
    assert "(root.lineHeight > 0 ? root.lineHeight : 10)" in source
    assert source.count("event.accepted = true") >= 2

    # 鼠标点柄同步键盘焦点（此后上下键从当前高度继续调）。
    assert "resizeArea.forceActiveFocus()" in source

    # 焦点环：3px 主色带，获焦才显，不占布局高度。
    assert 'objectName: "upperPaneResizeFocusRing"' in source
    assert "height: 3" in source
    assert "color: root.focusAccentColor" in source
    assert "visible: resizeArea.activeFocus" in source

    # 拖动本体未动：仍是 MouseArea 拖动 + setUpperPaneHeight 钳制。
    assert "onPositionChanged: function(mouse) {" in source
    assert "root.resizingUpperPane = false" in source


def test_typing_page_supplies_focus_accent_from_theme():
    """ADR-452：页面以主题主色供给焦点环颜色（无主题时退 Fluent 蓝）。"""
    page = (PROJECT_ROOT / "src/qml/pages/TypingPage.qml").read_text(encoding="utf-8")
    assert (
        "focusAccentColor: Theme.currentTheme ? "
        'Theme.currentTheme.colors.primaryColor : "#0078d4"' in page
    )
