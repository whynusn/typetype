"""ADR-837：ComboBox 弹窗键盘收口二（Tab 移焦、Alt+Up、首字母跳转）。

探针实证：Tab/Shift+Tab 在弹窗内被困（弹窗不关、焦点不动）、
Alt+Down 能开弹窗却没有 Alt+Up 关、首字母跳转只在关闭态原生
可用。改动只在 RinUI ContextMenu 基类单点。
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _menu():
    return (ROOT / "RinUI/components/ContextMenu.qml").read_text(encoding="utf-8")


def test_tab_and_backtab_commit_close_and_move_focus():
    menu = _menu()
    assert "Keys.onTabPressed" in menu
    assert "contextMenu._commitAndClose(1)" in menu
    assert "Keys.onBacktabPressed" in menu
    assert "contextMenu._commitAndClose(-1)" in menu
    # 移焦挂 onClosed（close 焦点恢复晚于同步移焦），且尊重
    # ComboBox 上的 KeyNavigation 覆盖
    assert "onClosed:" in menu
    assert "combo.KeyNavigation.tab" in menu
    assert "combo.KeyNavigation.backtab" in menu
    assert "combo.nextItemInFocusChain(focusMove > 0)" in menu


def test_alt_up_commits_and_closes():
    menu = _menu()
    up = menu.split("Keys.onUpPressed", 1)[1].split("Keys.onDownPressed", 1)[0]
    assert "Qt.AltModifier" in up
    assert "contextMenu._commitAndClose(0)" in up
    # 无修饰 Up 移高亮不回归，带其他修饰不移（ADR-835）
    assert "listView.decrementCurrentIndex()" in up


def test_type_ahead_prefix_and_repeat_cycle():
    menu = _menu()
    assert "function _typeAhead(ch)" in menu
    assert "_typeAheadBuffer" in menu
    # 800ms 缓冲窗、同字连按轮换、环绕搜索、焦点跟随
    assert "> 800" in menu
    assert "(start + step) % count" in menu
    assert "listView.currentItem.forceActiveFocus()" in menu
    # 选项文字按模型形态取（ListModel get / 数组直取）
    assert 'typeof m.get === "function"' in menu
    # 空格是选定不进缓冲；带 Ctrl/Alt/Meta 不接管
    assert 'event.text > " "' in menu
    assert "Qt.ShiftModifier" in menu


def test_escape_and_enter_paths_untouched():
    menu = _menu()
    # Esc 仍走原生关弹窗（closePolicy 不变），Enter 选定不变
    assert "closePolicy: Popup.CloseOnPressOutside" in menu
    assert "function _enterSelect(event)" in menu
    assert "contextMenu.itemSelected(index)" in menu
