"""ADR-833：下拉与数字框键盘收口（ComboBox/ContextMenu/SpinBox）。

QQC ComboBox 原生只有 Space 开弹窗、关闭态 PageUp/PageDown
无反应；弹窗 ContextMenu 列表只有上下单步、ItemDelegate 不在
ADR-832 按钮族内 Enter 选不中；QQC SpinBox 只有上下单步、
PageUp/PageDown 无反应（大范围逐格按）。离屏探针实证后收口到
RinUI 三个基类单点：Enter 开弹窗/选定、翻页键跳十项/十步、
弹窗列表翻页与首末键，修饰键与可编辑语义不接管。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMBO = (ROOT / "RinUI/components/BasicInput/ComboBox.qml").read_text(encoding="utf-8")
MENU = (ROOT / "RinUI/components/ContextMenu.qml").read_text(encoding="utf-8")
SPIN = (ROOT / "RinUI/components/Text/SpinBox.qml").read_text(encoding="utf-8")


def test_combo_enter_opens_popup():
    assert "Keys.onReturnPressed: function(event) { _enterOpen(event) }" in COMBO
    assert "Keys.onEnterPressed: function(event) { _enterOpen(event) }" in COMBO
    assert "menu.open()" in COMBO
    # 可编辑时 Enter 是提交语义、弹窗已开时 Enter 是选定，均不接管
    assert "if (root.editable || menu.visible)" in COMBO
    # 只认无修饰（小键盘除外），长按不连发
    assert "event.modifiers !== Qt.NoModifier" in COMBO
    assert "event.modifiers !== Qt.KeypadModifier" in COMBO
    assert "event.isAutoRepeat" in COMBO


def test_combo_closed_page_keys_jump_ten():
    assert "function _pageKey(event)" in COMBO
    assert "Qt.Key_PageDown" in COMBO and "Qt.Key_PageUp" in COMBO
    assert "? 10 : -10" in COMBO
    # 两端钳制、未选时 PageDown 落首项
    assert "Math.max(0, Math.min(root.count - 1," in COMBO
    assert "root.currentIndex = 0" in COMBO


def test_context_menu_page_home_end_and_enter_select():
    # 弹窗列表翻页/首末键，播报走既有 onCurrentIndexChanged
    assert "listView.positionViewAtIndex(target, ListView.Contain)" in MENU
    assert "Qt.Key_Home" in MENU and "Qt.Key_End" in MENU
    assert "contextMenu.keyboardNavigation = true" in MENU
    # Enter 选定走 clicked() 单点，与鼠标同路
    assert "Keys.onReturnPressed: function(event) { _enterSelect(event) }" in MENU
    assert "Keys.onEnterPressed: function(event) { _enterSelect(event) }" in MENU
    assert "clicked()" in MENU
    assert "contextMenu.itemSelected(index)" in MENU


def test_spinbox_page_keys_ten_steps():
    assert "Keys.onPressed: function(event) { _pageStep(event) }" in SPIN
    assert "? 10 : -10) * root.stepSize" in SPIN
    # 两端钳制、值变才发 valueModified
    assert "Math.max(root.from, Math.min(root.to, root.value + delta))" in SPIN
    assert "if (next !== root.value)" in SPIN
    assert "root.valueModified()" in SPIN
    # 只认无修饰，Alt/Meta 组合留上层
    assert "event.modifiers !== Qt.NoModifier" in SPIN
