"""“布局自己会说话”新主线 R4 第三遍（交互：ADR-457）——静态契约测试。

只动交互，不动功能逻辑、不动文案（R4 第三遍：焦点顺序、键盘可达、
反馈时序）。本文件锁死载文中心（TextLoadHubPage + hub/ + 即时源面板）
的交互接线，行为断言由 ui-probe app 场景 app-hub-interaction-pass3
覆盖：

1. 本地文章管理两对话框补 H9 三件套（此前 Esc 全无反应）。
2. 重命名输入框 Enter 提交（此前 Enter 无事发生）。
3. 即时源主操作按钮（晴发文 / AI 共用）加载结束焦点回落。
4. 右栏操作区：刷新 / 载入跟打加载结束焦点回落；「继续上次进度」
   只禁用不消失。
5. 右栏标题行编辑行只禁用不消失；图标按钮悬停提示获焦时也显示。
6. 页面激活焦点锚点：激活末尾把焦点交给顶部切换器的当前 tab 项。
7. 方向键切 tab 不另接线——QQC2 TabBar 原生支持（ADR-457 审计探针
   实测 6/6），HubSourceSwitcher 内不得出现方向键处理。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
COMP_DIR = REPO_ROOT / "src/qml/components"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
DELETE_DIALOG = HUB_DIR / "HubDeleteArticleDialog.qml"
RENAME_DIALOG = HUB_DIR / "HubRenameArticleDialog.qml"
INSTANT_PANEL = COMP_DIR / "InstantSourcePanel.qml"
ACTION_BAR = HUB_DIR / "HubActionBar.qml"
HEADER_BAR = HUB_DIR / "HubHeaderBar.qml"
ACTIVATION = HUB_DIR / "HubActivationHandler.qml"
SWITCHER = HUB_DIR / "HubSourceSwitcher.qml"
MAIN_LAYOUT = HUB_DIR / "HubMainLayout.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# H1. 删除确认对话框：H9 三件套
# ---------------------------------------------------------------------------


def test_delete_dialog_h9_three_piece_set():
    """删除对话框 focus + CloseOnEscape + 内容根 Keys 兜底（此前全缺）。"""
    code = _code(_read(DELETE_DIALOG))
    assert "focus: true" in code
    assert "closePolicy: QQC.Popup.CloseOnEscape" in code
    assert "Keys.onEscapePressed" in code
    assert "root.close(); event.accepted = true" in code
    # 内容包进 ColumnLayout 挂 Keys 兜底（HubAddRepoDialog 同款结构）。
    assert "ColumnLayout {" in code
    assert 'objectName: "deleteArticleDialog"' in code


def test_delete_dialog_keeps_accept_body():
    """删除本体不变：确认文本 + bridge.deleteLocalArticle 调用。"""
    code = _code(_read(DELETE_DIALOG))
    assert 'title: qsTr("确认删除")' in code
    assert "modal: true" in code
    assert "standardButtons: Dialog.Ok | Dialog.Cancel" in code
    assert "root.bridge.deleteLocalArticle(id)" in code


# ---------------------------------------------------------------------------
# H2. 重命名对话框：H9 三件套 + 输入框 Enter 提交
# ---------------------------------------------------------------------------


def test_rename_dialog_h9_three_piece_set():
    """重命名对话框 focus + CloseOnEscape + 内容根 Keys 兜底。"""
    code = _code(_read(RENAME_DIALOG))
    assert "focus: true" in code
    assert "closePolicy: QQC.Popup.CloseOnEscape" in code
    assert "Keys.onEscapePressed" in code
    assert "root.close(); event.accepted = true" in code
    assert 'objectName: "renameArticleDialog"' in code
    # 输入框供探针定位（场景：Enter 提交走查）。
    assert 'objectName: "renameTextField"' in code


def test_rename_dialog_enter_submits():
    """输入框 Enter 直接提交，与标准「确定」同一入口。"""
    code = _code(_read(RENAME_DIALOG))
    assert "onAccepted: root.accept()" in code
    # 打开时回填并全选聚焦的既有行为不变。
    assert "renameTextField.selectAll()" in code
    assert "renameTextField.forceActiveFocus()" in code
    assert "root.bridge.renameLocalArticle(id, newName)" in code


# ---------------------------------------------------------------------------
# H3. 即时源面板：主操作按钮加载结束焦点回落
# ---------------------------------------------------------------------------


def test_instant_panel_focus_return_wired():
    """主操作按钮点下记目标、加载结束焦点仍无家可归才回按钮。"""
    code = _code(_read(INSTANT_PANEL))
    assert 'property string _focusReturnTarget: ""' in code
    assert "function _focusIsHomeless()" in code
    assert "function _maybeRestoreFocus()" in code
    assert "onLoadingChanged: {" in code
    assert "if (!root.loading) root._maybeRestoreFocus()" in code
    assert "id: actionButton" in code
    assert 'root._focusReturnTarget = "action"' in code
    assert "root.loadRequested()" in code
    # 回落只在按钮已恢复可用时发生；焦点已有去处时不抢。
    assert "if (actionButton.enabled) actionButton.forceActiveFocus()" in code
    assert "if (!root._focusIsHomeless()) return" in code


# ---------------------------------------------------------------------------
# H4. 右栏操作区：刷新 / 载入跟打焦点回落 + 继续按钮只禁用不消失
# ---------------------------------------------------------------------------


def test_action_bar_focus_return_wired():
    """刷新 / 载入跟打点下记目标，加载结束焦点仍无家可归才回发起处。"""
    code = _code(_read(ACTION_BAR))
    assert 'property string _focusReturnTarget: ""' in code
    assert "function _focusIsHomeless()" in code
    assert "function _maybeRestoreFocus()" in code
    assert "id: refreshButton" in code
    assert 'objectName: "actionBarRefreshButton"' in code
    assert 'objectName: "actionBarContinueButton"' in code
    assert 'root._focusReturnTarget = "refresh"' in code
    assert 'root._focusReturnTarget = "load"' in code
    assert "onCurrentSourceLoadingChanged: {" in code
    assert "if (!root.currentSourceLoading) root._maybeRestoreFocus()" in code
    assert "if (!root.federatedContentLoading) root._maybeRestoreFocus()" in code
    assert "refreshButton.forceActiveFocus()" in code
    assert "loadButton.forceActiveFocus()" in code


def test_action_bar_continue_only_disabled_not_hidden():
    """「继续上次进度」只禁用不消失：visible 只取 supportsProgress。"""
    code = _code(_read(ACTION_BAR))
    assert "visible: root.supportsProgress" in code
    assert "visible: root.supportsProgress && root.canContinue" not in code
    assert "enabled: root.canContinue" in code


def test_action_bar_copy_tooltip_shows_on_focus():
    """错误复制图标按钮：悬停提示获焦时也显示（图标按钮唯一名称）。"""
    code = _code(_read(ACTION_BAR))
    assert (
        "visible: (parent.hovered || parent.activeFocus"
        " || copyTip.hovered) && !parent.pressed" in code
    )


# ---------------------------------------------------------------------------
# H6. 右栏标题行：编辑行只禁用不消失 + 提示获焦可见
# ---------------------------------------------------------------------------


def test_header_bar_edit_row_only_disabled_not_hidden():
    """编辑行 visible 只取 supportsEdit，未选中态由按钮置灰表达。"""
    code = _code(_read(HEADER_BAR))
    assert "visible: root.supportsEdit" in code
    assert "visible: root.supportsEdit && root.hasSelected" not in code
    assert code.count("enabled: root.hasSelected && !root.selectedIsBundled") == 2
    # 两按钮供探针定位（场景：未选中置灰 / 选中可用 / 对话框打开走查）。
    assert 'objectName: "hubHeaderRenameButton"' in code
    assert 'objectName: "hubHeaderDeleteButton"' in code


def test_header_bar_tooltips_show_on_focus():
    """重命名 / 删除图标按钮：悬停提示获焦时也显示。"""
    code = _code(_read(HEADER_BAR))
    assert code.count("|| parent.activeFocus || ") == 2
    assert "renameTip.hovered" in code and "deleteTip.hovered" in code


# ---------------------------------------------------------------------------
# H7. 页面激活焦点锚点
# ---------------------------------------------------------------------------


def test_activation_emits_focus_switcher_request():
    """激活末尾发焦点锚点信号（页面以 callLater 接到切换器）。"""
    code = _code(_read(ACTIVATION))
    assert "signal focusSwitcherRequested()" in code
    assert "root.focusSwitcherRequested()" in code


def test_switcher_focus_current_item():
    """切换器：focusCurrentItem 取当前 tab 项强制获焦，不另接方向键。"""
    code = _code(_read(SWITCHER))
    assert "function focusCurrentItem()" in code
    assert "root.itemAt(root.currentIndex)" in code
    assert "item.forceActiveFocus()" in code
    # 六 tab 项各有 objectName，供探针定位（场景：激活焦点锚点走查）。
    assert 'objectName: "hubSourceSwitcher"' in code
    for key in ("local", "repos", "trainer", "wenlai", "ai", "custom"):
        assert f'objectName: "hubSourceTab-{key}"' in code
    # QQC2 TabBar 原生支持方向键切 tab（ADR-457 审计探针实测），不另接。
    assert "Keys.onLeftPressed" not in code
    assert "Keys.onRightPressed" not in code


def test_main_layout_forwards_focus_and_page_wires_it():
    """主布局转发焦点方法；页面激活接线以 callLater 调它。"""
    layout = _code(_read(MAIN_LAYOUT))
    assert "function focusCurrentSourceItem()" in layout
    assert "sourceSwitcher.focusCurrentItem()" in layout
    page = _code(_read(PAGE))
    assert "onFocusSwitcherRequested: Qt.callLater" in page
    assert "hubMainLayout.focusCurrentSourceItem()" in page
