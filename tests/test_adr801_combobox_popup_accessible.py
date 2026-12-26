"""ADR-801：ComboBox 下拉选项无障碍收口。

探针实证（离屏 + QAccessible）：RinUI ComboBox 本体名是调用方
标签、description 空、QQC 无 value 接口，读屏只报标签不知道
当前值；下拉 ContextMenu 的 ItemDelegate 本体名为空，内层
Text 又被 ADR-798 ignored，选项读屏全静默，方向键移项无播报；
内层 TextField 是无名 EditableText 节点。

决策：本体 description = displayText（当前值）；delegate 选项
文字抽单一事实源 optionText，可见 Text 与 Accessible.name
同源，selectable + selected 跟 highlighted；列表名取本体标签
（Popup 非 Item，经 accessibleName 普通属性传入防警告），打开
即播当前项、移项播新项（ADR-797 同款，鼠标悬停不改
currentIndex 不误播）；内层 TextField 不可编辑时 ignored、
可编辑时名取本体标签。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMBO = ROOT / "RinUI/components/BasicInput/ComboBox.qml"
MENU = ROOT / "RinUI/components/ContextMenu.qml"


def test_combobox_reports_current_value_as_description():
    src = COMBO.read_text(encoding="utf-8")
    assert src.count("Accessible.description: displayText") == 1
    # 调用方只给标签名，不许在 src 里逐个补 description 绕过收口
    for qml in (ROOT / "src").rglob("*.qml"):
        text = qml.read_text(encoding="utf-8")
        if "ComboBox {" in text:
            assert "Accessible.name:" in text, qml


def test_popup_option_text_single_source_and_named():
    src = MENU.read_text(encoding="utf-8")
    assert "property string optionText:" in src
    assert "model[contextMenu.parent.textRole]" in src
    # 可见文字与无障碍名同源，内层 Text 保持 ignored 不重复播报
    assert "text: delegate.optionText" in src
    assert "Accessible.name: optionText" in src
    assert "Accessible.selectable: true" in src
    assert "Accessible.selected: highlighted" in src


def test_popup_announces_open_and_move():
    src = MENU.read_text(encoding="utf-8")
    # 打开即播当前项
    assert "onOpened:" in src
    assert "listView.Accessible.announce(" in src
    # 移项播新项，未打开时模型重建不播
    assert "onCurrentIndexChanged:" in src
    assert "contextMenu.visible && currentItem" in src
    # 列表名经普通属性传入（Popup 挂 Accessible 会刷警告）
    assert 'property string accessibleName: ""' in src
    assert "Accessible.name: contextMenu.accessibleName" in src
    combo = COMBO.read_text(encoding="utf-8")
    assert "accessibleName: root.Accessible.name" in combo


def test_inner_textfield_not_unnamed_node():
    src = COMBO.read_text(encoding="utf-8")
    assert "Accessible.name: root.Accessible.name" in src
    assert "Accessible.ignored: !root.editable" in src
