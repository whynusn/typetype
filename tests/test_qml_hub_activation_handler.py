"""载文中心激活编排与导航子系统组件化接口测试（Phase 4-part29）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的页面激活编排、
成功通知辅助与跟打页跳转必须整体位于 HubActivationHandler 内，
页面只做实例化、输入供给与信号接线，组件不直写页面属性、
不直引桥接与各面板 / 对话框。

关键语义（逐字保留原页面实现）：
- 激活时（非激活不做任何事）：initialSource 与 currentSource 不同
  时只发来源应用信号（页面接线先写 currentSource、再清
  initialSource；写入同步触发来源切换处理，先复位、再加载——
  与原体执行顺序一致）；来源未变时直接发加载信号；两种情形
  最后都发切片偏好信号；
- 来源切换时：先发复位信号（页面接线复位选中项 / 预览 / 错误 /
  状态 / 三路列表错误 / hasProgress 八项），激活状态下再发加载
  信号（if (active) 守卫逐字保留）；
- 通知与跳转：组件自身是 Item，函数体在组件作用域内解析
  Window.window（与 TypingNotifier / TypingHubNavigator 惯例一致），
  跳转 URL 以组件所在 hub/ 目录为基准拼出 pages/TypingPage.qml。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubActivationHandler.qml"
QMLDIR = HUB_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_component_and_qmldir_registration_exist():
    assert COMPONENT.is_file(), "missing HubActivationHandler.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubActivationHandler 254\.0 HubActivationHandler\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubActivationHandler"


def test_component_inputs_and_activation_signals():
    code = _code(_read(COMPONENT))
    for prop in (
        "property bool active: false",
        'property string initialSource: ""',
        'property string currentSource: ""',
    ):
        assert prop in code, f"missing {prop}"
    for signal in (
        "signal applyInitialSourceRequested(string source)",
        "signal sourceResetRequested()",
        "signal loadCurrentRequested()",
        "signal loadSlicePrefsRequested()",
        # ADR-457 H7：激活焦点锚点。
        "signal focusSwitcherRequested()",
    ):
        assert signal in code, f"missing {signal}"


def test_component_activation_body():
    code = _code(_read(COMPONENT))
    assert "onActiveChanged: {" in code
    assert "if (!root.active) return" in code
    assert (
        "var sourceChanged = root.initialSource && "
        "root.initialSource !== root.currentSource" in code
    )
    assert "root.applyInitialSourceRequested(root.initialSource)" in code
    assert "root.loadCurrentRequested()" in code
    assert "root.loadSlicePrefsRequested()" in code
    # ADR-457 H7：激活末尾发焦点锚点信号（页面以 callLater 接到切换器）；
    # 来源未变才直接加载：应用信号分支与直接加载分支互斥，切片偏好在
    # 两种情形下都在激活处理末尾发出，焦点信号在其后。
    assert "root.focusSwitcherRequested()" in code
    active_body = code[code.index("onActiveChanged: {") :]
    assert active_body.index("loadSlicePrefsRequested") < active_body.index(
        "focusSwitcherRequested"
    )
    assert active_body.index("applyInitialSourceRequested") < active_body.index(
        "loadSlicePrefsRequested"
    )
    assert active_body.index("loadCurrentRequested") < active_body.index(
        "loadSlicePrefsRequested"
    )


def test_component_source_change_body():
    code = _code(_read(COMPONENT))
    assert "onCurrentSourceChanged: {" in code
    change_body = code[code.index("onCurrentSourceChanged: {") :]
    assert "root.sourceResetRequested()" in change_body
    assert "if (root.active) root.loadCurrentRequested()" in change_body
    # 复位先于加载（原体 onCurrentSourceChanged 的执行顺序）。
    assert change_body.index("sourceResetRequested") < change_body.index(
        "loadCurrentRequested"
    )


def test_component_notify_and_navigate_body():
    code = _code(_read(COMPONENT))
    assert "function notifySuccess(message, duration) {" in code
    assert "Window.window.appNotificationManager.show(" in code
    assert "Severity.Success" in code
    assert "function navigateToTyping() {" in code
    assert "Window.window.navigationView" in code
    # Qt.resolvedUrl 以组件所在 hub/ 目录为基准，与原页面内联调用
    # 的 pages/TypingPage.qml 绝对 URL 一致。
    assert 'Qt.resolvedUrl("../pages/TypingPage.qml")' in code


def test_component_notify_with_actions_h2():
    """HCI H2（ADR-426）：带动作的通知辅助（信任引导 toast 用）。

    severity / actions / onAction 一律由调用方传入，组件只做
    Window.window 作用域内的转发（AGENTS.md 陷阱：Connections 里
    不能引用 Window.window），不解释动作语义、不碰 appBridge。
    """
    code = _code(_read(COMPONENT))
    assert (
        "function notifyWithActions(severity, message, duration, actions, onAction) {"
        in code
    )
    assert "actions: actions || []" in code
    assert "onAction: onAction" in code


def test_component_subscription_added_split_h2():
    """HCI H2（ADR-426）：订阅成功通知分流位于本组件（页面零根级具名函数）。

    分流函数初版落在页面根，被页面瘦身门禁（根级具名函数清零 +
    行数预算 650）抓出后迁入本组件；页面只做实例化、输入供给
    （bridge）与信号接线。分流语义逐字保留：pending 改发信任引导
    toast，其余回落普通成功通知；信任动作经信号回页面，组件不直
    引对话框、不直引 appBridge（只读页面绑定的 bridge 属性）。
    """
    code = _code(_read(COMPONENT))
    assert "property var bridge: null" in code
    assert "signal confirmTrustRequested(string repoId, string url)" in code
    assert "signal viewSubscriptionsRequested()" in code
    assert (
        "function notifySubscriptionAdded(url, name, plainMessage, plainDuration) {"
        in code
    )
    assert "function _pendingTrustRepo(url) {" in code
    assert "root._pendingTrustRepo(url)" in code
    assert "root.notifySuccess(plainMessage, plainDuration)" in code
    assert "root.notifyWithActions(" in code
    assert "Severity.Warning" in code
    assert 'qsTr("已订阅%1。脚本类文本源需你确认信任后才启用。")' in code
    assert '{id: "confirm-trust", label: qsTr("去确认信任")}' in code
    assert '{id: "view-subscriptions", label: qsTr("稍后在「我的订阅」里确认")}' in code
    assert "root.confirmTrustRequested(pending.repoId, url)" in code
    assert "root.viewSubscriptionsRequested()" in code
    # pending 查表读 bridge 摘要（页面绑定的 appBridge）。
    assert "root.bridge.getRepos()" in code
    assert '(repos[i].trust_state || "") === "pending"' in code


def test_page_wires_subscription_added_split_h2():
    page = _code(_read(PAGE))
    assert "bridge: appBridge" in page
    assert "onConfirmTrustRequested:" in page
    assert "hubRepoDialogs.openRepoConfig(repoId, url, true)" in page
    assert "onViewSubscriptionsRequested:" in page
    # 两条订阅路径（发现页 / 目录直加）都调组件分流函数。
    assert page.count("hubActivation.notifySubscriptionAdded(") == 2
    # 页面不再持有分流本体（Phase 4 页面零根级具名函数）。
    assert "function _notifySubscriptionAdded" not in page
    assert "function _pendingTrustRepo" not in page


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 激活动作与页面写回一律经信号回页面，组件内不直引页面对象、
    # 不写页面属性、不调桥接与各面板 / 对话框。
    for forbidden in (
        "appBridge",
        "hubSourceStack",
        "hubRightPanel",
        "hubLaunchHandler",
        "hubSelection",
        "hubLoadDispatcher",
        "progressRestoreDialog",
        "hubRepoDialogs",
        "addRepoDialog",
        "selectedItem =",
        "previewContent =",
        "errorMessage =",
        "statusMessage =",
        "hasProgress =",
        "loadCurrentSource()",
        "loadSlicePrefs()",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_only_instantiates_and_wires():
    page = _code(_read(PAGE))
    assert page.count("HubActivationHandler {") == 1
    assert "id: hubActivation" in page
    for binding in (
        "active: root.active",
        "initialSource: root.initialSource",
        "currentSource: root.currentSource",
    ):
        assert binding in page, f"missing binding {binding}"
    for handler in (
        "onApplyInitialSourceRequested:",
        "onSourceResetRequested:",
        "onLoadCurrentRequested:",
        "onLoadSlicePrefsRequested:",
    ):
        assert handler in page, f"missing handler {handler}"
    # 来源应用接线：先写 currentSource、再清 initialSource。
    apply_body = page[page.index("onApplyInitialSourceRequested:") :]
    assert "root.currentSource = source" in apply_body
    assert "root.initialSource = " in apply_body
    assert apply_body.index("root.currentSource = source") < apply_body.index(
        "root.initialSource = "
    )
    # 复位接线：原体八项一一对应。
    reset_body = page[page.index("onSourceResetRequested:") :]
    for assignment in (
        "root.selectedItem = null",
        'root.previewContent = ""',
        'root.errorMessage = ""',
        'root.statusMessage = ""',
        'root.reposEntriesError = ""',
        'root.localListError = ""',
        'root.trainerListError = ""',
        "root.hasProgress = false",
    ):
        assert assignment in reset_body, f"missing reset {assignment}"
    # 页面不再持有激活、通知与跳转本体；调用点直接调组件函数。
    assert "function _notifySuccess" not in page
    assert "function navigateToTyping" not in page
    assert page.count("hubActivation.navigateToTyping()") == 3
    # 页面不再直接调 notifySuccess：订阅成功通知一律走分流函数，
    # 非 pending 回落才在组件内调 notifySuccess（见 H2 分流测试）。
    assert "hubActivation.notifySuccess(" not in page
    assert page.count("hubActivation.notifySubscriptionAdded(") == 2
    assert "root.navigateToTyping()" not in page
    assert "root._notifySuccess(" not in page
