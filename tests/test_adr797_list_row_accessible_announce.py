"""ADR-797：键盘可达列表行无障碍收口（行名 + 移行播报）。

探针实证（QAccessible 激活后查接口）：6 个 ListView 本体无无障碍
接口；Rectangle/Item delegate 行无接口；ListViewDelegate 行有
ListItem 角色但名为空（标题在内层 Text，不在无障碍树）；HistoryArea
表头/单元格同样无接口。键盘导航（ADR-439/448/449/790）焦点在列表
本体、currentIndex 移动，读屏完全静默——能 Tab 进列表，却不知道
移到了哪行。

决策：列表本体给 Accessible.name；每行给 ListItem 角色 + 取可见
主文字的行名 + selectable/selected（有持久选中态的列表 selected
指持久选中：字体=当前字体、开源条目=已选条目；其余指键盘焦点行）；
onCurrentIndexChanged 且列表获焦时 Accessible.announce 行名
（Polite），Tab 进列表已有焦点行也播一次。鼠标点行先设
currentIndex 后 forceActiveFocus，未获焦时不播。HistoryArea 同款：
表名 + ColumnHeader/Cell 名（列头 + 值）+ _currentRow 变化播报
行摘要；列头/角色键抽单一事实源。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel: str) -> str:
    return (ROOT / rel).read_text(encoding="utf-8")


LISTS = {
    "src/qml/typing/TextSourceListPanel.qml": "文本源列表",
    "src/qml/components/SubscriptionsDialog.qml": "我的订阅列表",
    "src/qml/settings/FontManagerDialog.qml": "字体列表",
    "src/qml/components/RepoEntriesPanel.qml": "开源文本列表",
    "src/qml/hub/HubRegistryDiscoveryDialog.qml": "Hub 发现列表",
    "src/qml/profile/ProfileRecentResults.qml": "历史成绩列表",
}


def test_every_keyboard_list_named_and_announces_row():
    for rel, name in LISTS.items():
        src = _read(rel)
        assert f'Accessible.name: qsTr("{name}")' in src, rel
        # 移行播报：获焦才播，读当前行名
        assert "onCurrentIndexChanged" in src, rel
        assert "currentItem.Accessible.name" in src, rel
        assert "Accessible.announce(currentItem.Accessible.name" in src, rel
        assert "Accessible.Polite" in src, rel


def test_row_names_from_visible_text():
    panel = _read("src/qml/typing/TextSourceListPanel.qml")
    # ListViewDelegate 自带 ListItem 角色，只补名与选中态
    assert "Accessible.name: model.subtitle.length > 0" in panel
    assert "Accessible.selected: ListView.isCurrentItem" in panel

    subs = _read("src/qml/components/SubscriptionsDialog.qml")
    assert "Accessible.role: Accessible.ListItem" in subs
    assert '+ (row.statusText.length > 0 ? "，" + row.statusText : "")' in subs

    font = _read("src/qml/settings/FontManagerDialog.qml")
    assert "Accessible.role: Accessible.ListItem" in font
    # selected = 当前字体（持久选中），不是键盘焦点行
    assert "fontDlgDelegate.fontIndex === root.selectedFontIndex" in font
    assert 'qsTr("%1，当前字体")' in font

    repo = _read("src/qml/components/RepoEntriesPanel.qml")
    assert "Accessible.role: Accessible.ListItem" in repo
    # 组头展开态写进行名（Qt Accessible 无 expanded 位）
    assert 'qsTr("已展开")' in repo and 'qsTr("已收起")' in repo
    assert 'qsTr("显示更早 %1 条")' in repo
    # selected 只给条目持久选中态
    assert "root._isSelected(rowLoader.rowEntry)" in repo

    hub = _read("src/qml/hub/HubRegistryDiscoveryDialog.qml")
    assert "Accessible.role: Accessible.ListItem" in hub
    assert "root._statusText(modelData.status)" in hub

    profile = _read("src/qml/profile/ProfileRecentResults.qml")
    assert "Accessible.role: Accessible.ListItem" in profile
    assert 'qsTr("%1，速度 %2，键准 %3，字数 %4")' in profile
    # 完整成绩文本进 description，与复制同源
    assert "Accessible.description: rowData" in profile
    assert "rowData.scoreText" in profile


def test_history_table_cells_and_row_announce():
    src = _read("src/qml/typing/HistoryArea.qml")
    assert 'Accessible.name: qsTr("历史成绩表")' in src
    assert "Accessible.role: Accessible.ColumnHeader" in src
    assert "Accessible.role: Accessible.Cell" in src
    # 列头/角色键单一事实源，单元格文本与无障碍名共用
    assert "readonly property var _columnHeaders" in src
    assert "readonly property var _columnKeys" in src
    assert "function _cellText(row, column)" in src
    assert "text: root._cellText(row, column)" in src
    assert src.count('"segmentNo", "speed"') == 1
    # 移行播报行摘要，获焦才播
    assert "function _rowAnnounceText(row)" in src
    assert "on_CurrentRowChanged" in src
    assert "if (tableView.activeFocus)" in src
    assert "Accessible.announce(message, Accessible.Polite)" in src
