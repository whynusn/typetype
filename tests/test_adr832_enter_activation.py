"""ADR-832：按钮族 Enter 激活收口（Button/Switch/CheckBox/RadioButton）。

QQC AbstractButton 原生只有 Space 激活：离屏探针实证聚焦设置页
Switch/Button 按 Enter 纹丝不动（checked 不变、down 不置），Space
正常。ADR-831 只给侧边导航单独补了 Enter，其余全应用按钮/开关/
复选框仍是缺口——键盘用户走到控件按 Enter（最自然的激活键）无
反应。改收口到 RinUI 按钮族基类单点：Button（ToolButton/
PillButton/ToggleButton 等根为本类自动继承）、Switch、CheckBox、
RadioButton 各接 Keys.onReturnPressed/onEnterPressed -> click()，
与鼠标点击同路。导航项的重复 Enter 分支退役，防双触发。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASIC = ROOT / "RinUI/components/BasicInput"
ITEM = (ROOT / "RinUI/components/Navigation/NavigationItem.qml").read_text(
    encoding="utf-8"
)


def _read(name):
    return (BASIC / f"{name}.qml").read_text(encoding="utf-8")


def test_button_family_enter_activates():
    for name in ("Button", "Switch", "CheckBox", "RadioButton"):
        src = _read(name)
        assert (
            "Keys.onReturnPressed: function(event) { _enterActivate(event) }" in src
        ), name
        assert (
            "Keys.onEnterPressed: function(event) { _enterActivate(event) }" in src
        ), name
        assert "function _enterActivate(event)" in src, name
        assert "click()" in src, name


def test_only_plain_enter_and_no_repeat_spam():
    for name in ("Button", "Switch", "CheckBox", "RadioButton"):
        src = _read(name)
        # 只认无修饰（小键盘 Enter 带 KeypadModifier），
        # Ctrl/Alt+Enter 留给上层快捷键、不吞
        assert "event.modifiers !== Qt.NoModifier" in src, name
        assert "event.modifiers !== Qt.KeypadModifier" in src, name
        # 长按重复只在 autoRepeat 时连发，与 Space 口径一致
        assert "event.isAutoRepeat && !autoRepeat" in src, name
        # 禁用态不激活；无修饰 Space 原生不变（ADR-835 起
        # 只守卫带修饰的 Space 组合，不接管无修饰激活）
        assert "if (!enabled" in src, name
        assert "function _spaceGuard(event)" in src, name


def test_derived_buttons_inherit_single_point():
    # ToolButton/PillButton/ToggleButton/RoundButton 根为 RinUI
    # Button（同目录类型优先于 Basic，探针继承链实证），不得
    # 各自再接 Enter，否则一次按键双触发
    for name in ("ToolButton", "PillButton", "ToggleButton", "RoundButton"):
        assert "_enterActivate" not in _read(name), name


def test_nav_enter_branch_retired():
    # ADR-831 的导航专用 Enter 分支退役：基类 click() 落到
    # onClicked -> activateItem 单点，方向键移焦分支保留
    assert "event.key === Qt.Key_Return" not in ITEM
    assert "onClicked: navigationItems.activateItem()" in ITEM
    assert "navigationBar.moveNavFocus(navigationItems, event.key," in ITEM
