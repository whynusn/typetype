"""ADR-835：修饰键组合不误触改值/激活控件（RinUI 基类单点）。

QQC 原生控件无视修饰键：ComboBox Ctrl/Shift/Alt+方向键改选中、
SpinBox Alt/Ctrl/Shift/Meta+Up 步进、AbstractButton Ctrl+Space
激活、TabBar Ctrl+Right 切页（离屏探针逐项实证）。改值/激活键
只认无修饰（ADR-832/833 同口径），带修饰吞键；Alt+Down 改为
开弹窗（ARIA combobox 惯例）。纯导航键（列表/滚动面 Ctrl 同义，
ADR-829/830 既定）不在本收口范围。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_button_family_space_guard():
    for rel in (
        "RinUI/components/BasicInput/Button.qml",
        "RinUI/components/BasicInput/Switch.qml",
        "RinUI/components/BasicInput/CheckBox.qml",
        "RinUI/components/BasicInput/RadioButton.qml",
    ):
        text = _read(rel)
        assert "Keys.onPressed: function(event) { _spaceGuard(event) }" in text, rel
        assert "event.key === Qt.Key_Space" in text, rel
        # 带修饰吞键；无修饰不设 accepted，原生 Space 不变
        assert "event.modifiers !== Qt.NoModifier" in text, rel
        assert "event.modifiers !== Qt.KeypadModifier" in text, rel


def test_combo_modifier_arrows_swallowed_alt_down_opens():
    combo = _read("RinUI/components/BasicInput/ComboBox.qml")
    # Alt+Down 开弹窗，不再静默改选中
    assert "event.modifiers === Qt.AltModifier" in combo
    assert "menu.open()" in combo
    # Up/Down/Home/End 带修饰吞键不改值
    for key in ("Qt.Key_Up", "Qt.Key_Down", "Qt.Key_Home", "Qt.Key_End"):
        assert key in combo
    assert "function _pageKey(event)" in combo


def test_spinbox_modifier_arrows_swallowed():
    spin = _read("RinUI/components/Text/SpinBox.qml")
    assert "event.key === Qt.Key_Up || event.key === Qt.Key_Down" in spin
    assert "function _pageStep(event)" in spin
    # 内层文本导航键不碰
    assert "Qt.Key_Left" not in spin
    assert "Qt.Key_Home" not in spin


def test_segmented_modifier_keys_swallowed():
    seg = _read("RinUI/components/Navigation/SegmentedItem.qml")
    for key in (
        "Qt.Key_Left",
        "Qt.Key_Right",
        "Qt.Key_Home",
        "Qt.Key_End",
        "Qt.Key_Space",
    ):
        assert key in seg
    assert "event.accepted = true" in seg


def test_context_menu_modifier_arrows_do_not_move_highlight():
    menu = _read("RinUI/components/ContextMenu.qml")
    assert "Keys.onUpPressed: function(event)" in menu
    assert "Keys.onDownPressed: function(event)" in menu
    assert menu.count("event.modifiers !== Qt.NoModifier") >= 3
