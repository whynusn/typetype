"""ADR-792：Segmented 键盘收口（单 Tab 停点 + 焦点环 + Home/End）。

RinUI SegmentedItem（TabButton）此前每项都进 Tab 链且无焦点
指示：六来源切换要 Tab 六次才穿过，焦点落在未选中项时背景
只有 checked/hovered 两态、毫无指示（离屏探针实证 Tab 逐项
停、indicators 为空）；其余常用控件（Button/PillButton/
ToolButton/Hyperlink/CheckBox/ComboBox/Switch）都经 RinUI
Button 或自带 FocusIndicator，唯独 SegmentedItem 没有。
整组改单停点（checked 项）、补同款 FocusIndicator、Home/End
直达首/末项（TabBar 原生只有 Left/Right）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ITEM = (ROOT / "RinUI/components/Navigation/SegmentedItem.qml").read_text(
    encoding="utf-8"
)
SWITCHER = (ROOT / "src/qml/hub/HubSourceSwitcher.qml").read_text(encoding="utf-8")


def test_single_tab_stop_on_checked_item():
    assert "activeFocusOnTab: checked" in ITEM
    # 不再无条件进 Tab 链（每项一站的旧形态）
    assert "activeFocusOnTab: true" not in ITEM


def test_focus_indicator_like_other_controls():
    assert "FocusIndicator {" in ITEM
    assert "control: root" in ITEM


def test_home_end_jump_to_first_last():
    assert "Qt.Key_Home" in ITEM
    assert "Qt.Key_End" in ITEM
    assert "root.TabBar.tabBar" in ITEM
    assert "bar.currentIndex = index" in ITEM
    assert "item.forceActiveFocus()" in ITEM
    # 非 Home/End 不吞键，Left/Right 仍走 TabBar 原生
    assert "event.accepted = true" in ITEM


def test_switcher_comment_no_longer_claims_no_focus_ring():
    assert "无焦点环绘制" not in SWITCHER


def test_no_used_control_left_without_focus_indicator():
    """盘点结论锁死：src 实际用到的 RinUI 可聚焦控件都有焦点环。

    Button 系（PillButton/ToolButton/RoundButton/Hyperlink）经
    RinUI Button 继承，CheckBox/ComboBox/RadioButton/Slider/
    Switch/NavigationItem 自带，SegmentedItem 本 ADR 补齐。
    """
    rinui = ROOT / "RinUI/components"
    for rel in (
        "BasicInput/Button.qml",
        "BasicInput/CheckBox.qml",
        "BasicInput/ComboBox.qml",
        "BasicInput/RadioButton.qml",
        "BasicInput/Slider.qml",
        "BasicInput/Switch.qml",
        "Navigation/NavigationItem.qml",
        "Navigation/SegmentedItem.qml",
    ):
        text = (rinui / rel).read_text(encoding="utf-8")
        assert "FocusIndicator" in text, rel
    # Button 系根类型是 RinUI Button（继承其 FocusIndicator）
    for rel in (
        "BasicInput/PillButton.qml",
        "BasicInput/ToolButton.qml",
        "BasicInput/RoundButton.qml",
        "BasicInput/Hyperlink.qml",
    ):
        text = (rinui / rel).read_text(encoding="utf-8")
        assert "../../components" in text, rel
