"""ADR-793：图标按钮无障碍名收口（Accessible.name + 获焦提示）。

src 13 个 ToolButton 全是纯图标（或「✕」字形）：text 为空时
Qt 不给 Accessible 名（离屏探针实证 accName=''，有文字按钮
则自动取 text），读屏只报「按钮」；其中 7 个的 ToolTip 只认
hovered，键盘 Tab 到时名称不可见（ADR-457 只修了载文中心
3 个）。本 ADR 把提示文案收进 Accessible.name，获焦提示
补齐到全部可聚焦图标按钮；RinUI 导航项标题在内层 Text 里、
按钮 text 为空，同款为空，一并收口（LOCAL_MODIFICATIONS 13）。
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src/qml"
RINUI = ROOT / "RinUI/components"


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


def test_every_src_tool_button_has_accessible_name():
    total = 0
    for path in sorted(SRC.rglob("*.qml")):
        text = path.read_text(encoding="utf-8")
        buttons = text.count("ToolButton {")
        if not buttons:
            continue
        total += buttons
        assert text.count("Accessible.name:") >= buttons, path
    assert total == 13


def test_focusable_icon_buttons_show_tooltip_on_focus():
    # 获焦也显示提示（ADR-457 口径补齐）；只剩 NoFocus 的搜索
    # 清除按钮保留 hovered-only（永不获焦，ADR-434 Tab 链不变）。
    for rel in (
        "src/qml/components/RepoEntriesPanel.qml",
        "src/qml/typing/TextInfoCard.qml",
        "src/qml/typing/TextSourceListPanel.qml",
        "src/qml/hub/HubSourceStack.qml",
        "src/qml/hub/HubHeaderBar.qml",
        "src/qml/hub/HubActionBar.qml",
    ):
        # ADR-814：visible 另并入提示自身 hovered（指针移到
        # 提示上不消失，WCAG 1.4.13），形态随 id 而异
        assert re.search(
            r"visible: \(parent\.hovered \|\| parent\.activeFocus"
            r" \|\| \w+\.hovered\) && !parent\.pressed",
            _read(rel),
        ), rel
    # delay 600：无延迟提示在按下/松开间弹出吃掉点击（4 场景实证）
    for rel in (
        "src/qml/components/RepoEntriesPanel.qml",
        "src/qml/typing/TextInfoCard.qml",
        "src/qml/typing/TextSourceListPanel.qml",
        "src/qml/hub/HubSourceStack.qml",
        "src/qml/hub/HubHeaderBar.qml",
        "src/qml/hub/HubActionBar.qml",
        "src/qml/settings/UpdateSection.qml",
    ):
        assert "delay: 600" in _read(rel), rel
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    # ADR-807：NoFocus 清除钮提示也补 activeFocus 条件（与全仓同式），
    # 不再有 hover 专属的按钮提示
    assert panel.count("visible: parent.hovered }") == 0
    assert "focusPolicy: Qt.NoFocus" in panel


def test_dynamic_names_match_tooltip_text():
    card = _read("src/qml/typing/TextInfoCard.qml")
    expr = 'root.content.length >= 1000 ? qsTr("复制预览（前 1000 字）") : qsTr("复制预览")'
    assert card.count(expr) == 2  # Accessible.name 与 ToolTip 同表达式
    panel = _read("src/qml/components/RepoEntriesPanel.qml")
    assert panel.count('qsTr("只刷新这个源（内容未变不刷新时间）")') == 2
    assert panel.count('qsTr("只刷新这个源")') == 2


def test_glyph_button_name_is_not_the_glyph():
    dialog = _read("src/qml/hub/HubRegistryDiscoveryDialog.qml")
    assert 'Accessible.name: qsTr("清除搜索")' in dialog


def test_rinui_navigation_titles_reach_accessible_name():
    item = (RINUI / "Navigation/NavigationItem.qml").read_text(encoding="utf-8")
    assert "Accessible.name: itemData.title" in item
    assert 'Accessible.name: collapsed ? qsTr("展开") : qsTr("收起")' in item
    sub = (RINUI / "Navigation/NavigationSubItem.qml").read_text(encoding="utf-8")
    assert "Accessible.name: itemData.title" in sub
    bar = (RINUI / "Navigation/NavigationBar.qml").read_text(encoding="utf-8")
    assert "Accessible.name: collapsed" in bar
    assert (
        "(parent.hovered || parent.activeFocus || navTip.hovered)"
        " && !parent.pressed" in bar
    )


def test_rinui_combobox_icon_buttons_named():
    combo = (RINUI / "BasicInput/ComboBox.qml").read_text(encoding="utf-8")
    assert 'Accessible.name: qsTr("展开选项")' in combo
    assert 'Accessible.name: qsTr("清除")' in combo


def test_trust_consequence_tooltips_show_on_focus():
    code = _read("src/qml/components/RepoConfigDialog.qml")
    assert code.count("Accessible.description:") == 2
    assert (
        len(
            re.findall(
                r"visible: \(parent\.hovered \|\| parent\.activeFocus"
                r" \|\| \w+\.hovered\) && !parent\.pressed",
                code,
            )
        )
        == 2
    )
