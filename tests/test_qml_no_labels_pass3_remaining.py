"""“布局自己会说话”新主线 R4 第三遍（剩余交互缺口收口，ADR-451）。

无需 Qt 的静态契约测试，断言状态与接线、不断言文案：

- I10：打字页载文失败持久错误行 +「重试」按钮——错误信息与 kind
  成对存取、重试按 kind 分发到上次载文入口。
- I12：更新区块焦点丢失三处——检查 / 下载结束焦点回落、下载行只禁用
  不消失、忽略按钮 ToolTip 键盘获焦时也显示。
- I13：字体删除按钮状态机——进行中标志改挂对话框级，回包两路清、
  焦点回列表。
- I14：刷新类操作进行中反馈——键盘设备刷新（ADR-470 起走 worker 异步，
  两路回包信号清标志；首次填表亦派发异步首扫）与字提示刷新（worker
  异步，两路回包清标志）各加禁用 + 转圈；ADR-471 起失败文案进错误行
  展示（成功 / 新一轮刷新时清掉）。
- I19：分片导航加载中不再静默吞键——发 blocked 信号，调用方 toast
  瞬时反馈；通知器新增 Info 级瞬时通知。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SETTINGS_DIR = REPO_ROOT / "src/qml/settings"
TYPING_DIR = REPO_ROOT / "src/qml/typing"
PAGES_DIR = REPO_ROOT / "src/qml/pages"

UPDATE = SETTINGS_DIR / "UpdateSection.qml"
FONT_MANAGER = SETTINGS_DIR / "FontManagerDialog.qml"
APPEARANCE = SETTINGS_DIR / "AppearanceSection.qml"
KEYBOARD = SETTINGS_DIR / "KeyboardDevicesSection.qml"
ZITI = SETTINGS_DIR / "ZitiSection.qml"
ERROR_BAR = TYPING_DIR / "TypingLoadErrorBar.qml"
MAIN_LAYOUT = TYPING_DIR / "TypingMainLayout.qml"
LOAD_HANDLER = TYPING_DIR / "TypingLoadResultHandler.qml"
NOTIFIER = TYPING_DIR / "TypingNotifier.qml"
NAVIGATOR = TYPING_DIR / "TypingSegmentNavigator.qml"
TYPING_PAGE = PAGES_DIR / "TypingPage.qml"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


# ---------------------------------------------------------------------------
# I10：载文失败持久错误行 + 重试
# ---------------------------------------------------------------------------


def test_error_bar_renders_message_and_retry_only_when_failed():
    code = _code(_read(ERROR_BAR))
    assert "property string errorText" in code
    assert "signal retryRequested" in code
    assert "visible: root.errorText.length > 0" in code
    assert 'objectName: "loadErrorRetryButton"' in code
    assert 'text: qsTr("重试")' in code
    assert "onClicked: root.retryRequested()" in code
    # 错误态区域：红字 + 卡片边框，不是悬空文案。
    assert "systemCriticalColor" in code


def test_main_layout_wires_error_bar():
    code = _code(_read(MAIN_LAYOUT))
    assert "property string loadErrorText" in code
    assert "signal loadErrorRetryRequested" in code
    assert "TypingLoadErrorBar {" in code
    assert "errorText: root.loadErrorText" in code
    assert "onRetryRequested: root.loadErrorRetryRequested()" in code


def test_failed_signal_carries_kind_for_retry_dispatch():
    code = _code(_read(LOAD_HANDLER))
    assert "signal failed(string title, string message, string kind)" in code
    assert "root.failed(title, message, kind)" in code


def test_page_stores_kind_and_dispatches_retry_by_kind():
    page = _read(TYPING_PAGE)
    assert "property string loadErrorKind" in page
    assert "property string _lastLoadSourceKey" in page
    assert "typingPage.loadErrorKind = kind" in page
    assert "typingPage._lastLoadSourceKey = key" in page
    assert "loadErrorText: typingPage.loadErrorMessage" in page
    assert "onLoadErrorRetryRequested:" in page
    # 按 kind 分发：晴发文重抽、AI 重生成、本地分片重打当前片、其余
    # 走上次标准载文入口；入口 key 都没有时不发请求。
    assert 'if (typingPage.loadErrorKind === "wenlai")' in page
    assert "appBridge.loadRandomWenlaiText()" in page
    assert 'else if (typingPage.loadErrorKind === "ai")' in page
    assert "appBridge.requestAiText()" in page
    assert 'else if (typingPage.loadErrorKind === "local"' in page
    assert "appBridge.handleSliceRetypeNoDecrease()" in page
    assert (
        "var key = typingPage._lastLoadSourceKey || appBridge.startupTextSourceKey"
        in page
    )
    assert "if (key) appBridge.requestLoadText(key)" in page


# ---------------------------------------------------------------------------
# I12：更新区块焦点丢失三处
# ---------------------------------------------------------------------------


def test_update_focus_return_target_and_restore():
    code = _code(_read(UPDATE))
    assert 'property string _focusReturnTarget: ""' in code
    assert "function _focusIsHomeless()" in code
    assert "function _maybeRestoreFocus()" in code
    # 检查按钮点下记目标，检查结束（成功 / 失败单出口）回落。
    assert 'root._focusReturnTarget = "check"' in code
    assert "root._maybeRestoreFocus()" in code
    # 下载按钮点下记目标，下载结束（done / error）回落。
    assert 'root._focusReturnTarget = "download"' in code
    assert "id: updateDownloadButton" in code
    # 下载行只禁用不消失。
    assert "visible: updateAvailable\n" in code
    assert "enabled: !updateDownloading" in code
    # 忽略按钮 ToolTip：键盘获焦时也显示。
    assert (
        "visible: (dismissButton.hovered || dismissButton.activeFocus"
        " || dismissTip.hovered) && !dismissButton.pressed" in code
    )


# ---------------------------------------------------------------------------
# I13：字体删除按钮状态机
# ---------------------------------------------------------------------------


def test_font_delete_flag_is_dialog_level_and_cleared_on_reply():
    code = _code(_read(FONT_MANAGER))
    # 标志改挂对话框级，不再挂 delegate 自身。
    assert 'property string _deletingFontName: ""' in code
    assert "property bool _deleting" not in code
    assert "enabled: root._deletingFontName !== fontDlgDelegate.fontName" in code
    # ADR-812：_deletingFontName 改在确认弹窗 onAccepted 置位
    assert "root._deletingFontName = root._pendingDeleteFontName" in code
    assert "appBridge.removeFont(root._pendingDeleteFontName)" in code
    # 回包处理：清标志 + 焦点回列表。
    assert "function notifyFontRemoved()" in code
    assert 'root._deletingFontName = ""' in code
    assert "fontListView.forceActiveFocus()" in code


def test_appearance_section_clears_delete_flag_on_reply():
    code = _code(_read(APPEARANCE))
    assert "function onFontRemoved(success, message)" in code
    assert "fontManagerDialog.notifyFontRemoved()" in code


# ---------------------------------------------------------------------------
# I14：刷新类操作进行中反馈
# ---------------------------------------------------------------------------


def test_keyboard_refresh_disables_button_and_spins_until_reply():
    code = _code(_read(KEYBOARD))
    assert "property bool _refreshingDevices: false" in code
    assert "enabled: !keyboardManagerDialog._refreshingDevices" in code
    # ADR-470：扫描已走 worker，调用即返回，不再需要 callLater 递延一帧。
    assert "Qt.callLater(function() {" not in code
    # 派发返回 bool：未派发（无 key listener）时无信号可等，立即清标志。
    assert "var dispatched = appBridge" in code
    assert "appBridge.refreshInputDevices()" in code
    # ADR-725：派发结果只认真 bool，未派发（!== true）立即清标志。
    assert "if (dispatched !== true)" in code
    assert "keyboardManagerDialog._refreshingDevices = false" in code
    assert "running: keyboardManagerDialog._refreshingDevices" in code
    # 标志由回包信号清：成功与失败各一路。
    assert "function onKeyboardDevicesChanged()" in code
    assert "function onKeyboardDevicesRefreshFailed(message)" in code
    assert code.count("keyboardManagerDialog._refreshingDevices = false") == 3


def test_keyboard_first_load_dispatches_async_refresh():
    code = _code(_read(KEYBOARD))
    # ADR-470：首次填表不再同步首扫——缓存未建时派发异步刷新，
    # 等 keyboardDevicesChanged 回包再填表。
    assert "property bool _deviceListLoaded: false" in code
    assert "if (!_deviceListLoaded)" in code
    assert "_deviceListLoaded = true" in code
    assert "appBridge.refreshInputDevices()" in code


def test_keyboard_refresh_failure_shows_error_row():
    code = _code(_read(KEYBOARD))
    # ADR-471：扫描失败文案进错误行展示（R2 例外：错误行动项，文案
    # 本身就是反馈，不可删；InstantSourcePanel / UpdateSection 同款：
    # Caption + systemCriticalColor + 可见条件绑文案长度）。
    assert 'property string _refreshErrorMessage: ""' in code
    assert 'objectName: "keyboardRefreshErrorText"' in code
    assert "visible: keyboardManagerDialog._refreshErrorMessage.length > 0" in code
    assert "text: keyboardManagerDialog._refreshErrorMessage" in code
    assert "color: Theme.currentTheme.colors.systemCriticalColor" in code
    assert "wrapMode: Text.Wrap" in code
    # 失败置文案、成功清文案、新一轮刷新清文案（各一处）。
    # ADR-631：失败文案为空时兜底，赋值形态改为三元。
    # ADR-725：失败文案只认非空 string。
    assert 'typeof message === "string" && message.length > 0' in code
    assert "? message" in code
    assert code.count('keyboardManagerDialog._refreshErrorMessage = ""') == 2
    # 错误行在按钮行之后、设备列表之前。
    assert code.index("refreshErrorText") > code.index("恢复自动发现")
    assert code.index("refreshErrorText") < code.index("QQC.ScrollView")


def test_ziti_refresh_disables_button_and_spins_until_reply():
    code = _code(_read(ZITI))
    assert "property bool _refreshingSchemes: false" in code
    assert "function _requestZitiSchemes()" in code
    assert "enabled: !root._refreshingSchemes" in code
    assert "running: root._refreshingSchemes" in code
    # 回包两路清标志——失败只发 loadFailed，不发 loaded。
    assert "function onZitiSchemesLoaded(items)" in code
    assert "function onZitiSchemesLoadFailed(message)" in code
    assert code.count("root._refreshingSchemes = false") == 2


# ---------------------------------------------------------------------------
# I19：分片导航加载中不再静默吞键
# ---------------------------------------------------------------------------


def test_segment_nav_emits_blocked_signal_while_loading():
    code = _code(_read(NAVIGATOR))
    assert "signal navigationBlockedWhileLoading" in code
    # 三路请求加载中都发信号，不再直接 return。
    assert code.count("root.navigationBlockedWhileLoading();") == 3
    assert "return;" in code


def test_notifier_has_info_level_transient_toast():
    code = _code(_read(NOTIFIER))
    assert "function notifyInfo(message, duration)" in code
    assert "Severity.Info" in code


def test_page_toasts_when_nav_blocked_while_loading():
    page = _read(TYPING_PAGE)
    assert "onNavigationBlockedWhileLoading:" in page
    assert 'typingNotifier.notifyInfo(qsTr("正在加载，请稍候"), 1600)' in page
