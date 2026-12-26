"""ADR-840：文本编辑菜单收口（鼠标/键盘都打得开、菜单内键盘完整）。

探针实证（改前）：TextField/SpinBox 内层右键打不开编辑菜单
（MouseArea 被内层文本盖住、TextInput 右键传播被当弹窗外
按压）；TextArea 右键能开但菜单被 enter 动画甩到窗口左上
角外（position -1 的 posX/posY 自引用 + scenePosition 叠
父项偏移）；Shift+F10/Menu 键无反应；菜单内 Home/End/翻
页/首字母跳转无反应，Tab 在菜单项间打转，Esc 关菜单后
焦点丢到窗口根，Ctrl+Down 移项、Ctrl+Space/Ctrl+Enter
照样触发，键盘当前项无底色。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


MENU = "RinUI/components/MenusAndToolbars/Menu.qml"
MENU_ITEM = "RinUI/components/MenusAndToolbars/MenuItem.qml"
TEXT_MENU = "RinUI/components/MenusAndToolbars/TextInputMenu.qml"
BASES = (
    "RinUI/components/Text/TextField.qml",
    "RinUI/components/Text/TextArea.qml",
    "RinUI/components/Text/TextInput.qml",
)


def test_keyboard_open_keys_on_all_text_bases():
    for rel in BASES:
        s = _read(rel)
        assert "Qt.Key_Menu" in s, rel
        assert "Qt.Key_F10" in s, rel
        assert "event.modifiers === Qt.ShiftModifier" in s, rel
        assert "contextMenu.popupAtCursor()" in s, rel
        # 长按不连开
        assert "if (!event.isAutoRepeat)" in s, rel


def test_mouse_open_uses_parent_relative_coords():
    for rel in BASES:
        s = _read(rel)
        assert "contextMenu.popup(mouse.x, mouse.y)" in s, rel
        assert "popup(mouse.scenePosition)" not in s, rel
    # TextField/TextInput 的 MouseArea 抬到内层文本之上，
    # 右键才到得了；只接右键，左键点选不受影响
    for rel in (BASES[0], BASES[2]):
        s = _read(rel)
        assert "z: 1" in s, rel
        assert "acceptedButtons: Qt.RightButton" in s, rel
        assert "propagateComposedEvents: false" in s, rel


def test_free_position_menu_not_animated_offscreen():
    s = _read(MENU)
    assert "from: position === -1 ? root.x" in s
    assert "to: position === -1 ? root.x : posX" in s
    assert "from: position === -1 ? root.y" in s
    assert "to: position === -1 ? root.y : posY" in s


def test_menu_keyboard_navigation_single_point():
    s = _read(MENU)
    assert "function _menuKey(event)" in s
    # Home/End/翻页/首字母跳转
    assert "root._firstEnabledIndex()" in s
    assert "root._lastEnabledIndex()" in s
    assert "root._pageIndex(10)" in s
    assert "root._pageIndex(-10)" in s
    assert "root._typeAhead(event.text)" in s
    # Tab/Shift+Tab 关菜单移焦（两形态 Shift+Tab 同收）
    assert "root._closeWithFocusMove(1)" in s
    assert "root._closeWithFocusMove(-1)" in s
    assert "Qt.Key_Backtab" in s
    # 带修饰的导航/激活键吞键（ADR-835/838 口径）
    assert "if (navKey && !plain)" in s
    # 键盘打开落首个可用项，焦点归还/移焦在 onClosed
    assert "focusFirstItemOnOpen" in s
    assert "function onClosed()" in s
    assert "nextItemInFocusChain(move > 0)" in s
    # contentItem 兜底转发
    assert "Keys.onPressed: function(event) { root._menuKey(event) }" in s


def test_menu_item_forwards_keys_and_shows_highlight():
    s = _read(MENU_ITEM)
    # 守卫挂菜单项本体：Tab/Space 原生处理在冒泡之前
    assert "root.menu._menuKey(event)" in s
    # 键盘当前项有底色
    assert "(highlighted || hovered)" in s


def test_text_menu_cursor_popup_and_return_focus():
    s = _read(TEXT_MENU)
    assert "returnFocusItem: target" in s
    assert "function popupAtCursor()" in s
    assert "contextMenu.focusFirstItemOnOpen = true" in s
    assert "contextMenu.popup(rect.x, rect.y + rect.height)" in s
    # 剪切/复制/粘贴/全选四动作与快捷键不变
    for shortcut in ('"Ctrl+X"', '"Ctrl+C"', '"Ctrl+V"', '"Ctrl+A"'):
        assert shortcut in s
