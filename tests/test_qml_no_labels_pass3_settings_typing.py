"""“布局自己会说话”新主线 R4 第三遍（设置页 / 打字页交互收口，ADR-448）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I1：8 个对话框补 H9 三件套（focus + CloseOnEscape + 内容根 Keys 兜底）；
  登录对话框打开即进用户名输入框。
- I2：字体管理对话框字体列表改 ListView——上下键移焦点行、Enter/Space
  选中、Delete 删除、焦点环；行内删除按钮不进 Tab 链。
- I7：文本列表面板错误块移出 ListView——错态 + 重试按钮恢复渲染。
- I5：分片上一段 / 下一段只禁用不消失；焦点在其上的按钮被禁用时回落。
- I9：AI 生成结束焦点回下 pane 输入区（只在焦点已滑出本页时）。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGES_DIR = REPO_ROOT / "src/qml/pages"

FONT_MANAGER = SETTINGS_DIR / "FontManagerDialog.qml"
KEYBOARD = SETTINGS_DIR / "KeyboardDevicesSection.qml"
WENLAI = SETTINGS_DIR / "WenlaiSection.qml"
CHAR_STATS = SETTINGS_DIR / "CharStatsSyncSection.qml"
LIST_PANEL = TYPING_DIR / "TextSourceListPanel.qml"
SLICE_STATUS = TYPING_DIR / "SliceStatusBar.qml"
RESTORE_DIALOG = TYPING_DIR / "SliceProgressRestoreDialog.qml"
SIGNAL_CONNECTIONS = TYPING_DIR / "TypingSignalConnections.qml"
TYPING_PAGE = PAGES_DIR / "TypingPage.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def _dialog_block(code: str, dialog_id: str) -> str:
    """取某 Dialog 的代码块（从 id: 行起到下一个同级 Dialog 或文件尾）。"""
    start = code.index(f"id: {dialog_id}")
    # 块头在上方的 "Dialog {" 行。
    head = code.rfind("Dialog {", 0, start)
    nxt = code.find("\n    Dialog {", start)
    return code[head : nxt if nxt != -1 else len(code)]


# ---------------------------------------------------------------------------
# I1：8 个对话框 H9 三件套
# ---------------------------------------------------------------------------

# (文件, 对话框 id, Keys 兜底里关窗的目标 id)
I1_DIALOGS = [
    (FONT_MANAGER, "root", "root"),
    (KEYBOARD, "keyboardManagerDialog", "keyboardManagerDialog"),
    (WENLAI, "wenlaiLoginDialog", "wenlaiLoginDialog"),
    (CHAR_STATS, "restoreConfirmDialog", "restoreConfirmDialog"),
    (CHAR_STATS, "dailyDetailConfirmDialog", "dailyDetailConfirmDialog"),
    (CHAR_STATS, "dailyDetailRestoreConfirmDialog", "dailyDetailRestoreConfirmDialog"),
    (CHAR_STATS, "dailyDetailDeleteConfirmDialog", "dailyDetailDeleteConfirmDialog"),
    (RESTORE_DIALOG, "root", "root"),
]


def test_i1_dialogs_have_h9_triple():
    """I1：8 个对话框各有 focus + CloseOnEscape + 内容根 Keys 兜底。"""
    for path, dialog_id, close_target in I1_DIALOGS:
        code = _code(_read(path))
        block = _dialog_block(code, dialog_id)
        assert "focus: true" in block, f"{path.name} {dialog_id} 缺 focus"
        assert "closePolicy: QQC.Popup.CloseOnEscape" in block, (
            f"{path.name} {dialog_id} 缺 closePolicy"
        )
        assert (
            f"Keys.onEscapePressed: function(event) {{ if (event.modifiers !== Qt.NoModifier "
            f"&& event.modifiers !== Qt.KeypadModifier) return; {close_target}.close(); "
            f"event.accepted = true }}" in block
        ), f"{path.name} {dialog_id} 缺 Keys 兜底"
        assert "NoAutoClose" in _read(path), f"{path.name} 缺 H9 注释"


def test_i1_login_dialog_focuses_username_on_open():
    """I1：登录对话框打开即把焦点给用户名输入框。"""
    code = _code(_read(WENLAI))
    block = _dialog_block(code, "wenlaiLoginDialog")
    # ADR-812：onOpened 先清旧错误行再给焦点
    assert "wenlaiUsernameField.forceActiveFocus()" in block


def test_i1_qqc_import_present_where_needed():
    """I1：新用 QQC.Popup 的两个文件有 `as QQC` 导入（AGENTS.md 约定）。"""
    for path in (WENLAI, CHAR_STATS):
        assert "import QtQuick.Controls 2.15 as QQC" in _read(path), path.name


# ---------------------------------------------------------------------------
# I2：字体列表键盘选行
# ---------------------------------------------------------------------------


def test_i2_font_list_is_keyboard_navigable():
    """I2：字体列表是 ListView + 键盘导航（上下键由 keyNavigationEnabled 接管）。"""
    code = _code(_read(FONT_MANAGER))
    assert "ListView {" in code
    assert "id: fontListView" in code
    assert "keyNavigationEnabled: true" in code
    assert "activeFocusOnTab: true" in code
    assert "QQC.ScrollView" not in code, "ScrollView 应已随 Repeater 一并移除"
    assert "Repeater {" not in code, "Repeater 应已换成 ListView"
    # 焦点行从首行起（ADR-439 同款）。
    assert "onActiveFocusChanged:" in code
    assert "fontListView.currentIndex = 0" in code


def test_i2_font_list_keyboard_actions():
    """I2：Enter/Space 选中当前行、Delete 删当前行（内置字体跳过）。"""
    code = _code(_read(FONT_MANAGER))
    assert "Keys.onReturnPressed:" in code
    assert "Keys.onEnterPressed:" in code
    assert "Keys.onSpacePressed:" in code
    assert "Keys.onDeletePressed:" in code
    assert "_selectCurrentRow()" in code
    assert "_deleteCurrentRow()" in code
    assert "root.fontSelected(currentIndex, item.filePath)" in code
    assert "item.fontIsBundled" in code
    # ADR-812：Delete 键改走确认弹窗，不再直删
    assert "root._requestDeleteFont(item.fontName, item.fontLabel)" in code


def test_i2_font_list_focus_ring_and_mouse_sync():
    """I2：焦点环只在列表获焦时显示；鼠标点行同步键盘焦点行。"""
    code = _code(_read(FONT_MANAGER))
    assert "readonly property bool rowFocused:" in code
    assert "ListView.isCurrentItem && fontListView.activeFocus" in code
    assert "visible: fontDlgDelegate.rowFocused" in code
    assert "border.width: 2" in code
    assert "fontListView.currentIndex = fontDlgDelegate.fontIndex" in code
    assert "fontListView.forceActiveFocus()" in code


def test_i2_font_delete_button_not_in_tab_chain():
    """I2：行内删除按钮不进 Tab 链（键盘删字体走焦点行的 Delete 键）。"""
    code = _code(_read(FONT_MANAGER))
    assert "activeFocusOnTab: false" in code


# ---------------------------------------------------------------------------
# I7：错误块移出 ListView
# ---------------------------------------------------------------------------


def _matching_brace(code: str, open_at: int) -> int:
    """返回 open_at 处 '{' 对应的 '}' 下标（忽略字符串/注释里的括号已足够用）。"""
    depth = 0
    for i in range(open_at, len(code)):
        if code[i] == "{":
            depth += 1
        elif code[i] == "}":
            depth -= 1
            if depth == 0:
                return i
    raise AssertionError("括号不匹配")


def test_i7_error_block_is_sibling_of_list_view():
    """I7：错误块与 ListView 平级（此前是 ListView 子项，错时随列表一起隐藏）。"""
    code = _code(_read(LIST_PANEL))
    list_at = code.index("ListView {")
    list_end = _matching_brace(code, code.index("{", list_at))
    error_at = code.index("visible: root.errorText.length > 0")
    assert error_at > list_end, "错误块仍在 ListView 内部"
    assert "visible: root.errorText.length === 0" in code, "列表错时隐藏的条件还在"
    assert "id: errorRetryButton" in code
    assert 'objectName: "listErrorRetryButton"' in code
    assert "onClicked: root.refreshRequested()" in code


# ---------------------------------------------------------------------------
# I5：分片导航按钮只禁用不消失 + 焦点回落
# ---------------------------------------------------------------------------


def test_i5_nav_buttons_stay_visible_when_disabled():
    """I5：上一段 / 下一段到端只禁用不消失（删 visible: enabled）。"""
    code = _code(_read(SLICE_STATUS))
    assert "visible: enabled" not in code
    assert "enabled: root.sliceIndex > 1" in code
    assert "enabled: root.sliceIndex < root.totalSliceCount" in code
    assert "id: prevSliceButton" in code
    assert "id: nextSliceButton" in code
    assert "id: randomSliceButton" in code


def test_i5_focus_returns_when_focused_button_disables():
    """I5：焦点在其上的导航按钮被禁用时，回落到仍可用的导航按钮。

    失能瞬间 Qt 已先清掉按钮焦点（onEnabledChanged 里 live 的 activeFocus
    恒为 false，app 探针实测），所以交接不看 live 焦点：失能时下一帧
    再判——焦点仍无家可归（落在窗口内容根）才回落，焦点已有去处时不抢。
    """
    code = _code(_read(SLICE_STATUS))
    assert "_focusNextNavButton" in code
    assert "_refocusAfterDisable" in code
    assert "onEnabledChanged:" in code
    # 三个按钮失能时都下一帧交接（不看 live 的 activeFocus）。
    assert (
        "if (!enabled) Qt.callLater(function() { root._refocusAfterDisable(prevSliceButton) })"
        in code
    )
    assert (
        "if (!enabled) Qt.callLater(function() { root._refocusAfterDisable(nextSliceButton) })"
        in code
    )
    assert (
        "if (!enabled) Qt.callLater(function() { root._refocusAfterDisable(randomSliceButton) })"
        in code
    )
    # 延迟判定：焦点无家可归（落在状态条祖先链上）才回落；按钮其间恢复
    # 可用时焦点回它。
    body = code[code.index("function _refocusAfterDisable") :]
    assert "if (fromButton.enabled) {" in body
    assert "fromButton.forceActiveFocus()" in body
    assert "root._focusIsHomeless()" in body
    assert "root._focusNextNavButton(fromButton)" in body
    body = code[code.index("function _focusIsHomeless") :]
    assert "win.activeFocusItem" in body
    # QML 侧 parentItem 读不到（恒 falsy，实测 walk 0 步），走 parent 链。
    assert "root.parent" in body
    assert "parentItem" not in body
    assert "node === item" in body
    # 回落顺序：下一段 → 上一段 → 随机段。
    body = code[code.index("function _focusNextNavButton") :]
    assert body.index("nextSliceButton.forceActiveFocus()") < body.index(
        "prevSliceButton.forceActiveFocus()"
    )
    assert body.index("prevSliceButton.forceActiveFocus()") < body.index(
        "randomSliceButton.forceActiveFocus()"
    )


# ---------------------------------------------------------------------------
# I9：AI 生成结束焦点回下 pane 输入区
# ---------------------------------------------------------------------------


def test_i9_generation_end_forwarded_active_guarded():
    """I9：生成结束只转发“结束”一刻，且只在页面活跃时转发。"""
    code = _code(_read(SIGNAL_CONNECTIONS))
    assert "signal aiTextLoadingFinished" in code
    assert "function onAiTextLoadingChanged()" in code
    assert "if (root.bridge && !root.bridge.aiTextLoading)" in code
    assert "root.aiTextLoadingFinished();" in code


def test_i9_page_restores_focus_only_when_focus_slid_away():
    """I9：生成结束时焦点已不在本页任何控件上才回落到下 pane 输入区。"""
    code = _code(_read(TYPING_PAGE))
    assert "onAiTextLoadingFinished:" in code
    assert "if (!typingMainLayout.activeFocus)" in code
    assert "Qt.callLater(lowerPane.focusInput)" in code
