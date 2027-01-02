"""ADR-790：个人中心历史表键盘可达（最后一个 ListView 收口）。

ProfileRecentResults 的 historyList 此前是全仓唯一不可键盘到达的
ListView：不在 Tab 链、方向键移不了行、右键复制成绩只有鼠标
路径。口径与 HistoryArea（ADR-449）/字体列表（ADR-448）一致：
进 Tab 链、上下键移焦点行、Enter/Space/Ctrl+C 复制当前行、
焦点环只在列表获焦时描、点行同步焦点行；获焦/模型晚到补首行、
缩短钳末行（ADR-789 守卫同款）。右键复制口径不变，与键盘路径
共用 _copyRowData。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = (ROOT / "src/qml/profile/ProfileRecentResults.qml").read_text(encoding="utf-8")


def test_history_list_in_tab_chain_with_key_navigation():
    assert 'objectName: "profileHistoryList"' in SRC
    assert "keyNavigationEnabled: true" in SRC
    assert "activeFocusOnTab: true" in SRC


def test_focus_row_guards():
    # 获焦补首行 + 模型晚到/缩短补/钳（ADR-789 同款；ADR-797 后
    # 获焦处理先 `if (!activeFocus) return`，补行 guard 不重复它）
    assert "if (currentIndex < 0 && count > 0)" in SRC
    assert "onCountChanged" in SRC
    assert "if (!activeFocus) return" in SRC
    assert "currentIndex = count - 1" in SRC


def test_keyboard_copy_current_row():
    for handler in (
        "Keys.onReturnPressed",
        "Keys.onEnterPressed",
        "Keys.onSpacePressed",
    ):
        assert handler in SRC
    assert "event.key === Qt.Key_C" in SRC
    assert "_copyCurrentRow()" in SRC
    assert "_copyRowData(typingHistoryRecords[currentIndex])" in SRC


def test_focus_ring_only_when_list_focused():
    assert "ListView.isCurrentItem && historyList.activeFocus" in SRC
    assert "border.width: rowFocused ? 2 : 0" in SRC


def test_click_syncs_focus_row_and_right_click_copies():
    assert "acceptedButtons: Qt.LeftButton | Qt.RightButton" in SRC
    assert "historyList.currentIndex = index" in SRC
    assert "historyList.forceActiveFocus()" in SRC
    assert "historyList._copyRowData(modelData)" in SRC
    # 复制真落地才报成功（ADR-639）口径保留
    assert "copyToClipboard(data.scoreText)" in SRC
    assert "copied === true" in SRC


def test_no_listview_left_keyboard_unreachable():
    """全仓 ListView 都进 Tab 链（本 ADR 的盘点结论锁死）。"""
    import re

    offenders = []
    for qml in (ROOT / "src/qml").rglob("*.qml"):
        text = qml.read_text(encoding="utf-8")
        for m in re.finditer(r"(?m)^(\s*)ListView \{", text):
            block = text[m.start() : m.start() + 4000]
            if "activeFocusOnTab: true" not in block:
                offenders.append(qml.relative_to(ROOT).as_posix())
    assert offenders == []
