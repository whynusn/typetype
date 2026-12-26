"""“布局自己会说话”新主线 R4 第三遍（打字页键盘导航收口，ADR-449）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I3：历史表键盘可达——表进 Tab 链，上下键移焦点行、Enter/Space/Ctrl+C
  复制当前行成绩，焦点环只在表获焦时描；鼠标点行同步焦点行。
- I4：文本信息卡键盘可展开——卡进 Tab 链，Enter/Space 与鼠标同入口翻
  展开态，焦点环 2px 主色描边；鼠标点卡同步焦点。
- I11：文本列表面板键盘可达——列表进 Tab 链，上下键移焦点行、Enter/Space
  选中当前行，焦点环与选中态分离；搜索框 Down 进列表；刷新按钮禁用时
  焦点回落到搜索框。
- I8：成绩区 6 个 pill 是纯展示——不进 Tab 链、不可勾选（checked 保留，
  外观不变）。
- I18a：上 pane 只读文本区不进 Tab 链——此前停在上面 Enter 会冒泡到页面
  根触发暂停（误触）；鼠标点选仍可聚焦。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
TYPING_DIR = REPO_ROOT / "src/qml/typing"

HISTORY = TYPING_DIR / "HistoryArea.qml"
INFO_CARD = TYPING_DIR / "TextInfoCard.qml"
LIST_PANEL = TYPING_DIR / "TextSourceListPanel.qml"
SCORE = TYPING_DIR / "ScoreArea.qml"
UPPER = TYPING_DIR / "UpperPane.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# I3：历史表键盘可达
# ---------------------------------------------------------------------------


def test_i3_history_table_is_keyboard_navigable():
    """I3：历史表进 Tab 链，上下键自管焦点行（TableView 无 keyNavigationEnabled）。"""
    code = _code(_read(HISTORY))
    assert 'objectName: "historyTableView"' in code
    assert "activeFocusOnTab: true" in code
    assert "property int _currentRow: -1" in code
    assert "Keys.onUpPressed:" in code
    assert "Keys.onDownPressed:" in code
    assert "positionViewAtRow(root._currentRow, TableView.Visible)" in code
    # 获焦时焦点行从首行起。
    assert "root._currentRow = 0" in code
    # 上下键不越界。
    assert "root._currentRow > 0" in code
    assert "root._currentRow < model.rows.length - 1" in code


def test_i3_history_table_keyboard_copy():
    """I3：Enter/Space/Ctrl+C 复制当前行成绩（与右键复制同一入口）。"""
    code = _code(_read(HISTORY))
    assert "function _copyRow(row)" in code
    assert (
        "Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root._copyRow(root._currentRow); event.accepted = true }"
        in code
    )
    assert (
        "Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root._copyRow(root._currentRow); event.accepted = true }"
        in code
    )
    assert (
        "Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root._copyRow(root._currentRow); event.accepted = true }"
        in code
    )
    assert "Qt.Key_C" in code
    assert "appBridge.copyToClipboard(rowData.scoreText)" in code
    # 越界行不复制。
    assert "row >= tableView.model.rows.length" in code


def test_i3_history_table_focus_ring_and_mouse_sync():
    """I3：焦点行描边只在表获焦时显；鼠标点行同步键盘焦点行。"""
    code = _code(_read(HISTORY))
    assert "row === root._currentRow && tableView.activeFocus" in code
    assert (
        "border.width: (row === root._currentRow && tableView.activeFocus) ? 2 : 1"
        in code
    )
    assert "acceptedButtons: Qt.LeftButton | Qt.RightButton" in code
    assert "root._currentRow = row" in code
    assert "tableView.forceActiveFocus()" in code
    # 右键复制仍走同一入口，不再内联复制逻辑。
    assert "root._copyRow(row)" in code


# ---------------------------------------------------------------------------
# I4：文本信息卡键盘可展开
# ---------------------------------------------------------------------------


def test_i4_info_card_is_keyboard_expandable():
    """I4：信息卡进 Tab 链，Enter/Space 与鼠标同入口翻展开态。"""
    code = _code(_read(INFO_CARD))
    assert 'objectName: "textInfoCard"' in code
    assert "activeFocusOnTab: true" in code
    assert "function _toggleExpanded()" in code
    assert (
        "Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _toggleExpanded(); event.accepted = true }"
        in code
    )
    assert (
        "Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _toggleExpanded(); event.accepted = true }"
        in code
    )
    assert (
        "Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _toggleExpanded(); event.accepted = true }"
        in code
    )
    # ADR-908：无内容也记展开意图（预览异步未到不吞按键），
    # 可见绑定自带 content 守卫、内容到达即展开。
    assert "root._expanded = !root._expanded" in code


def test_i4_info_card_focus_ring_and_mouse_sync():
    """I4：卡片获焦时描 2px 主色环；鼠标点卡同步焦点。"""
    code = _code(_read(INFO_CARD))
    assert "visible: root.activeFocus" in code
    assert "border.width: 2" in code
    assert "root.forceActiveFocus()" in code
    assert "root._toggleExpanded()" in code


# ---------------------------------------------------------------------------
# I11：文本列表面板键盘可达
# ---------------------------------------------------------------------------


def test_i11_list_is_keyboard_navigable():
    """I11：列表是 keyNavigationEnabled + Tab 链，上下键由原生接管。"""
    code = _code(_read(LIST_PANEL))
    assert "keyNavigationEnabled: true" in code
    assert "activeFocusOnTab: true" in code
    # 焦点行从首行起（ADR-439 同款）。
    assert "onActiveFocusChanged:" in code
    assert "listView.currentIndex = 0" in code
    # 上下键不另接（留给 keyNavigationEnabled）；唯一的 onDownPressed 在
    # 搜索框（Down 进列表），列表本身没有。
    assert code.count("Keys.onUpPressed") == 0
    assert code.count("Keys.onDownPressed") == 1


def test_i11_list_keyboard_select_and_focus_ring():
    """I11：Enter/Space 选中当前行；焦点环与选中态分离。"""
    code = _code(_read(LIST_PANEL))
    assert "function _selectCurrentRow()" in code
    assert (
        "Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }"
        in code
    )
    assert (
        "Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }"
        in code
    )
    assert (
        "Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }"
        in code
    )
    assert "root.itemClicked(item.originalIndex)" in code
    assert "ListView.isCurrentItem && listView.activeFocus" in code
    assert "visible: rowDelegate.rowFocused" in code
    # 选中态仍是 highlighted 底色，不被焦点环取代。
    assert "highlighted: listView.currentIndex === index" in code


def test_i11_list_mouse_sync_and_search_down():
    """I11：鼠标点行同步焦点行；搜索框 Down 进列表。"""
    code = _code(_read(LIST_PANEL))
    assert "listView.forceActiveFocus()" in code
    assert "Keys.onDownPressed: function(event) {" in code
    # 搜索框 Down 只在有行时进列表。
    assert "if (listView.count > 0) {" in code


def test_i11_refresh_button_focus_fallback():
    """I11：刷新按钮禁用时焦点回落搜索框；加载结束不抢回焦点。"""
    code = _code(_read(LIST_PANEL))
    assert "import QtQuick.Window 2.15" in _read(LIST_PANEL)
    assert "id: refreshButton" in code
    assert "function _focusIsHomeless()" in code
    assert "win.activeFocusItem" in code
    assert "onEnabledChanged:" in code
    assert "if (searchField.visible) searchField.forceActiveFocus()" in code
    # 不做 enable 回落（异步加载期间用户早已走开）。
    assert "refreshButton.forceActiveFocus()" not in code


# ---------------------------------------------------------------------------
# I8：成绩 pill 纯展示
# ---------------------------------------------------------------------------


def test_i8_score_pills_not_focusable_nor_checkable():
    """I8：6 个成绩 pill 不进 Tab 链、不可勾选；高亮外观保留。

    ADR-805：高亮改 highlighted 直给，不再借 checked（checked
    会进无障碍状态位，读屏报假勾选按钮）。
    """
    code = _code(_read(SCORE))
    assert code.count("activeFocusOnTab: false") == 6
    assert code.count("checkable: false") == 6
    assert code.count("highlighted: true") == 6
    assert "checked: true" not in code
    assert code.count("PillButton {") == 6


# ---------------------------------------------------------------------------
# I18a：上 pane 只读区不进 Tab 链
# ---------------------------------------------------------------------------


def test_i18a_upper_pane_not_in_tab_chain():
    """I18a：只读上屏区 activeFocusOnTab: false；仍是只读展示。"""
    code = _code(_read(UPPER))
    assert 'objectName: "typingReader"' in code
    assert "readOnly: true" in code
    assert "activeFocusOnTab: false" in code
