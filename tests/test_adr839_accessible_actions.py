"""ADR-839：自定义元素读屏动作收口（宣告的动作必须真能执行）。

探针实证：TextInfoCard 是 Button 角色、actionNames 含 Press，
但全仓无一处 Accessible.onPressAction，读屏激活毫无反应；
六个自定义列表行、历史单元格、拖动柄、文本预览同理只有
角色+名、没有动作处理器。真控件（Button/Switch/CheckBox/
ComboBox/SpinBox/ItemDelegate）走 QQC 原生动作，不在本轮。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _read(rel):
    return (ROOT / rel).read_text(encoding="utf-8")


def test_text_info_card_press_and_toggle():
    s = _read("src/qml/typing/TextInfoCard.qml")
    assert "Accessible.onPressAction: root._toggleExpanded()" in s
    assert "Accessible.onToggleAction: root._toggleExpanded()" in s
    # ADR-908：无内容也翻（预览未到先记展开意图），checkable
    # 仍只在有内容时宣告，动作不许诺假展开
    assert "Accessible.checkable: root.content.length > 0" in s


def test_preview_scroll_actions_share_keyboard_path():
    s = _read("src/qml/typing/TextInfoCard.qml")
    assert 'Accessible.onScrollUpAction: _scrollBy("up")' in s
    assert 'Accessible.onScrollDownAction: _scrollBy("down")' in s
    assert 'Accessible.onPreviousPageAction: _scrollBy("pageUp")' in s
    assert 'Accessible.onNextPageAction: _scrollBy("pageDown")' in s
    # 键盘与读屏共用 _scrollBy，几何仍走 FocusScroll 单点
    # 定义 + 键盘入口各一处
    assert s.count("_scrollBy(action)") == 2
    assert "FocusScroll.keyScrollY(" in s


def test_splitter_increase_decrease():
    s = _read("src/qml/typing/TypingMainLayout.qml")
    assert "Accessible.onIncreaseAction:" in s
    assert "_adjustByKeyboard(1, Qt.NoModifier)" in s
    assert "Accessible.onDecreaseAction:" in s
    assert "_adjustByKeyboard(-1, Qt.NoModifier)" in s


def test_list_rows_press_syncs_then_activates():
    cases = {
        "src/qml/components/SubscriptionsDialog.qml": (
            "repoList.currentIndex = index",
            "root._activateCurrentRow()",
        ),
        "src/qml/settings/FontManagerDialog.qml": (
            "fontListView.currentIndex = fontDlgDelegate.fontIndex",
            "root.fontSelected(fontDlgDelegate.fontIndex,",
        ),
        "src/qml/components/RepoEntriesPanel.qml": (
            "groupList.currentIndex = index",
            "root._activateCurrentRow(false)",
        ),
        "src/qml/hub/HubRegistryDiscoveryDialog.qml": (
            "discoveryList.currentIndex = rowIndex",
            "root._subscribeCurrentRow()",
        ),
        "src/qml/profile/ProfileRecentResults.qml": (
            "historyList.currentIndex = index",
            "historyList._copyCurrentRow()",
        ),
    }
    for rel, (sync, act) in cases.items():
        s = _read(rel)
        assert "Accessible.onPressAction: {" in s, rel
        # 先同步焦点行再激活：读屏停在非当前行时不能作用到另一行
        assert s.index(sync) < s.index(act, s.index(sync)), rel


def test_history_cell_press_copies_that_row():
    s = _read("src/qml/typing/HistoryArea.qml")
    assert "Accessible.onPressAction: {" in s
    assert "root._currentRow = row" in s
    assert "root._copyRow(row)" in s


def test_no_custom_role_left_without_action():
    # 自定义可操作角色（Button/ListItem/Cell/Splitter）所在文件
    # 必须带动作处理器；Graphic/StaticText/ColumnHeader/ProgressBar
    # 是只读角色，不宣告动作。
    actionable = (
        "Accessible.Button",
        "Accessible.ListItem",
        "Accessible.Cell",
        "Accessible.Splitter",
    )
    for path in (ROOT / "src/qml").rglob("*.qml"):
        text = path.read_text(encoding="utf-8")
        if any(f"Accessible.role: {role}" in text for role in actionable):
            assert (
                "Accessible.onPressAction" in text
                or "Accessible.onIncreaseAction" in text
            ), path
