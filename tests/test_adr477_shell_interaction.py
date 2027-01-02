"""ADR-477（主壳 R4 第三遍）：通知内「去更新」按钮 Tab 可达实测 + 6000ms 复核。

静态契约测试（无需 Qt），锁死第三遍的两项结论与修复：

- 修复：历史表 TableView 会吞 Tab——焦点进表后 Tab 再也走不出去
  （实测改前 40 次 Tab 仍停在表上，_currentRow 不变），链上下一位的
  「去更新」按钮够不着。表内键盘模型是行式（上下键 + Enter/Space/
  Ctrl+C，ADR-449），没有单元格间 Tab 移动，故 Tab/Shift+Tab 显式交棒
  给链上下一/上一项（nextItemInFocusChain + forceActiveFocus）。
- 结论：按钮本身可聚焦（RinUI Button，activeFocusOnTab 真、focusPolicy
  StrongFocus、无 NoFocus 覆盖），在链上（表后第 1 位）；从跟打输入框
  出发 3 次 Tab、406ms 获焦，按 Space 推设置页——6000ms 保留。
  实测证据：hidden_files/screenshots/adr477/（tab-focus-chain.json、
  update-action-focused.png/crop、update-action-keyboard-settings.png）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HISTORY = REPO_ROOT / "src/qml/typing/HistoryArea.qml"
NOTIFIER = REPO_ROOT / "src/qml/shell/MainGlobalNotifier.qml"
NOTIFICATION = REPO_ROOT / "src/qml/components/AppNotification.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _table_view_block(code: str) -> str:
    match = re.search(r"TableView\s*\{(.*)\n    \}", code, flags=re.DOTALL)
    assert match is not None, "TableView block not found"
    return match.group(1)


def test_history_table_tab_hands_off_to_next_in_chain():
    code = _code(_read(HISTORY))
    table = _table_view_block(code)
    # Tab 显式交棒给链上下一项，不得再被表吞掉。
    assert "Keys.onTabPressed" in table
    assert "tableView.nextItemInFocusChain(true)" in table
    assert "next.forceActiveFocus()" in table
    assert "event.accepted = true" in table


def test_history_table_backtab_hands_off_to_previous_in_chain():
    code = _code(_read(HISTORY))
    table = _table_view_block(code)
    # Shift+Tab 对称交棒给链上上一项（反向同样会困在表里）。
    assert "Keys.onBacktabPressed" in table
    assert "tableView.nextItemInFocusChain(false)" in table
    assert "prev.forceActiveFocus()" in table


def test_history_table_row_keyboard_model_unchanged():
    code = _code(_read(HISTORY))
    table = _table_view_block(code)
    # Tab 交棒不碰行式模型：表仍进 Tab 链、上下键移行、Enter/Space/Ctrl+C 复制。
    assert "activeFocusOnTab: true" in table
    assert "Keys.onUpPressed" in table
    assert "Keys.onDownPressed" in table
    assert "Keys.onReturnPressed" in table
    assert "Keys.onSpacePressed" in table
    assert "Qt.Key_C" in table


def test_update_action_button_is_tab_focusable():
    code = _code(_read(NOTIFICATION))
    # 动作按钮是 RinUI Button（QQC Button，默认 StrongFocus），不得被
    # NoFocus 覆盖或踢出 Tab 链；实测 activeFocusOnTab 真、focusPolicy 11。
    assert 'objectName: "notificationActionButton"' in code
    assert "focusPolicy: Qt.NoFocus" not in code
    assert "activeFocusOnTab: false" not in code


def test_update_notification_duration_kept_at_6000ms():
    code = _code(_read(NOTIFIER))
    # 复核结论：从跟打输入框出发 3 次 Tab、406ms 即获焦，6000ms 有
    # 近 15 倍余量，保留不延长；标题与动作接线一字不动。
    assert "6000" in code
    assert '{id: "go-update", label: qsTr("去更新")}' in code
    assert 'qsTr("发现新版本")' in code
