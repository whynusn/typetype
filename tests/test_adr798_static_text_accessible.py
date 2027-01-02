"""ADR-798：静态文字无障碍收口（RinUI Text 默认 StaticText）。

探针实证（QAccessible 激活后遍历无障碍树）：RinUI Text 基于
QtQuick Text、无无障碍接口（QQC Label 自带 StaticText，Text
没有），src 399 处静态文字读屏全静默——删除确认弹窗的后果
正文不在树里。直接给默认 StaticText 后，按钮/开关/菜单/导航
内层标签与控件本体名字重复、Icon 字形（私有区字符）进树、
InfoBar 与 AlertMessage 全名重复；visible:false 仍留在树里，
须靠 ignored 排除（父级隐藏 Qt 树自动排除）。

决策：RinUI Text 默认 StaticText + 全文名 + 空/自隐藏忽略；
控件内层标签 37 处显式 Accessible.ignored: true 覆盖默认；
独立内容（SettingCard 标题/说明等）保留可读。ADR-805 起
InfoBadge 本体承载计数名，内层计数移入 ignored 组（共 38 处）。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# 控件内层标签：名字已由控件本体承载，内层 Text 必须忽略。
IGNORED = {
    "RinUI/components/BasicInput/Button.qml": 1,
    "RinUI/components/BasicInput/ToolButton.qml": 1,
    "RinUI/components/BasicInput/CheckBox.qml": 1,
    "RinUI/components/BasicInput/RadioButton.qml": 1,
    "RinUI/components/BasicInput/Switch.qml": 1,
    "RinUI/components/BasicInput/ColorPicker.qml": 4,
    "RinUI/components/BasicInput/DropDownColorPicker.qml": 1,
    "RinUI/components/ContextMenu.qml": 1,
    "RinUI/components/DateAndTime/Calendar.qml": 6,
    "RinUI/components/DateAndTime/CalendarDatePicker.qml": 1,
    "RinUI/components/DateAndTime/DatePicker.qml": 1,
    "RinUI/components/DateAndTime/PickerView.qml": 1,
    "RinUI/components/DateAndTime/TimePicker.qml": 3,
    "RinUI/components/DialogsAndFlyouts/Dialog.qml": 1,
    "RinUI/components/Icon.qml": 1,
    "RinUI/components/Media/Avatar.qml": 1,
    "RinUI/components/StatusAndInfo/InfoBar.qml": 2,
    "RinUI/components/StatusAndInfo/Toast.qml": 2,
    "RinUI/components/ListAndCollections/ListViewDelegate.qml": 1,
    "RinUI/components/MenusAndToolbars/MenuItem.qml": 2,
    "RinUI/components/Navigation/NavigationItem.qml": 1,
    "RinUI/components/Navigation/NavigationSubItem.qml": 1,
    "RinUI/components/Navigation/SegmentedItem.qml": 1,
    "RinUI/components/Navigation/SelectorBarItem.qml": 1,
    # ADR-805：徽章本体 StaticText 承载计数/语义名，内层裸数字忽略
    "RinUI/components/StatusAndInfo/InfoBadge.qml": 1,
}

# 独立内容：没有控件本体代言，静态文字就是信息本身，不得忽略。
KEPT = [
    "RinUI/components/ListAndCollections/SettingCard.qml",
    "RinUI/components/Layout/SettingItem.qml",
    "RinUI/components/Layout/SettingExpander.qml",
    "RinUI/components/Layout/Expander.qml",
    "RinUI/components/DialogsAndFlyouts/Flyout.qml",
    "RinUI/components/Navigation/ErrorPage.qml",
    "RinUI/components/Navigation/NavigationBar.qml",
    "RinUI/components/ListAndCollections/TableView.qml",
]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_rinui_text_defaults_to_static_text():
    src = _read("RinUI/components/Text/Text.qml")
    # ADR-802 后 role 按字级分流：Subtitle 标题 Heading，其余 StaticText
    assert "? Accessible.Heading : Accessible.StaticText" in src
    assert "Accessible.name: text" in src
    # 空文本与自隐藏不进无障碍树（visible:false 探针实证仍留树）
    assert "Accessible.ignored: text.length === 0 || !visible" in src


def test_control_inner_labels_ignored():
    total = 0
    for rel, expected in IGNORED.items():
        src = _read(rel)
        assert src.count("Accessible.ignored: true") == expected, rel
        total += expected
    assert total == 38


def test_standalone_content_kept_readable():
    for rel in KEPT:
        src = _read(rel)
        assert "Text {" in src, rel
        assert "Accessible.ignored: true" not in src, rel
