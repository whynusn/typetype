"""载文中心加载分派与就绪判定子系统组件化接口测试（Phase 4-part28）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的来源列表加载分派、
切片偏好加载、当前来源加载状态、就绪判定与联邦载文超时兜底定时器
必须整体位于 HubLoadDispatcher 内，页面只做薄转发与信号接线，
组件不直写页面属性、不直引左右栏面板与启动编排。

关键语义（逐字保留原页面实现）：
- 加载分派：桥接为空时不做任何赋值；repos 来源先同步 per-source
  健康状态（零网络）再走注册表分派，顺序不变；无列表来源的
  null 状态消息不写 statusMessage；
- 切片偏好：桥接 / 偏好为空或 key_stroke_min 未定义时不写面板；
  speed / accuracy / passCount 默认值与 onFailAction 三路映射不变；
- 就绪判定：桥接为空时 canLoad 为 false；custom 只看字数，其余
  来源只看选中项（repos 不依赖预览内容）；canContinue =
  hasProgress && canLoad；加载状态走 SrcBehav.isLoading 分派；
- 超时兜底：单发 45s 定时器，超时只发信号，守卫与报错写回由
  页面信号接线执行；启停方法供启动与联邦接线调用。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubLoadDispatcher.qml"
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
    assert COMPONENT.is_file(), "missing HubLoadDispatcher.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubLoadDispatcher 254\.0 HubLoadDispatcher\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubLoadDispatcher"


def test_component_inputs_and_timeout_signal():
    code = _code(_read(COMPONENT))
    for prop in (
        "property var bridge: null",
        'property string currentSource: ""',
        "property var selectedItem: null",
        "property int customTextLength: 0",
        "property bool hasProgress: false",
    ):
        assert prop in code, f"missing {prop}"
    assert "signal federatedLoadTimedOut()" in code
    assert "function restartFederatedTimeout() {" in code
    assert "federatedLoadTimeoutTimer.restart()" in code
    assert "function stopFederatedTimeout() {" in code
    assert "federatedLoadTimeoutTimer.stop()" in code


def test_component_load_dispatch_body():
    code = _code(_read(COMPONENT))
    assert "function loadCurrentSource() {" in code
    assert "if (!root.bridge) return { applied: false" in code
    assert 'var isRepos = root.currentSource === "repos"' in code
    assert "root.bridge.getFederatedSourceStatuses() || {}" in code
    assert "SrcBehav.loadList(root.bridge, root.currentSource)" in code
    assert "statusMessage: msg" in code
    # 健康状态同步在列表分派之前（原体顺序）。
    assert code.index("getFederatedSourceStatuses") < code.index(
        "SrcBehav.loadList(root.bridge"
    )


def test_component_slice_prefs_body():
    code = _code(_read(COMPONENT))
    assert "function loadSlicePrefs() {" in code
    assert "if (!root.bridge) return null" in code
    assert "root.bridge.loadSliceMetricsPrefs()" in code
    assert "if (!prefs || prefs.key_stroke_min === undefined) return null" in code
    # ADR-696：0 是合法阈值，取值走 pickDefined 不用 || 吞 0
    assert "keyStrokeMin: SliceCriteria.pickDefined(prefs.key_stroke_min, 6.0)" in code
    assert "speedMin: SliceCriteria.pickDefined(prefs.speed_min, 100)" in code
    assert "accuracyMin: SliceCriteria.pickDefined(prefs.accuracy_min, 95)" in code
    assert "passCountMin: SliceCriteria.pickDefined(prefs.pass_count_min, 1)" in code
    assert "conditionOn: SliceCriteria.pickDefined(prefs.condition_on, false)" in code
    assert 'if (prefs.on_fail_action === "shuffle") onFailAction = "shuffle"' in code
    assert 'else if (prefs.on_fail_action === "retype") onFailAction = "retype"' in code
    assert "onFailAction: onFailAction" in code
    assert (
        "autoDecreaseEnabled: SliceCriteria.pickDefined(prefs.auto_decrease_enabled, false)"
        in code
    )
    assert (
        "keyStrokeDecrease: SliceCriteria.pickDefined(prefs.key_stroke_decrease, 0.0)"
        in code
    )
    assert "speedDecrease: SliceCriteria.pickDefined(prefs.speed_decrease, 0)" in code
    assert (
        "accuracyDecrease: SliceCriteria.pickDefined(prefs.accuracy_decrease, 0)"
        in code
    )


def test_component_readiness_and_timer_body():
    code = _code(_read(COMPONENT))
    assert "function currentSourceLoading() {" in code
    assert "SrcBehav.isLoading(root.currentSource, root.bridge, null)" in code
    assert "function canLoad() {" in code
    assert "if (!root.bridge) return false" in code
    assert (
        'if (root.currentSource === "custom") return root.customTextLength > 0' in code
    )
    assert "return root.selectedItem !== null" in code
    # ADR-725 回归：selectedItem 是桥接 dict（QVariantMap），
    # 不得用 "[object Object]" 判定（会误杀全部合法选中项）。
    assert '"object" === typeof root.selectedItem' in code
    assert '=== "[object Object]"' not in code
    assert "function canContinue() {" in code
    assert "return root.hasProgress && canLoad()" in code
    assert "id: federatedLoadTimeoutTimer" in code
    assert "interval: 45000" in code
    assert "repeat: false" in code
    assert "onTriggered: root.federatedLoadTimedOut()" in code


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 分派与判定一律经返回值回页面，超时动作经信号回页面，
    # 组件内不直引页面对象、不写页面属性。
    for forbidden in (
        "appBridge",
        "hubSourceStack",
        "hubRightPanel",
        "hubLaunchHandler",
        "hubSelection",
        "progressRestoreDialog",
        "hubRepoDialogs",
        "navigateToTyping",
        "federatedSourceStatuses =",
        "federatedContentLoading =",
        "errorMessage =",
        "statusMessage =",
        "selectedItem =",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_only_instantiates_delegates_and_wires():
    page = _code(_read(PAGE))
    assert page.count("HubLoadDispatcher {") == 1
    assert "id: hubLoadDispatcher" in page
    for binding in (
        "bridge: appBridge",
        "currentSource: root.currentSource",
        "selectedItem: root.selectedItem",
        "customTextLength: root.customTextLength",
        "hasProgress: root.hasProgress",
    ):
        assert binding in page, f"missing binding {binding}"
    # Phase 4-part45 起页面不再持有薄转发函数：激活接线与刷新接线
    # 直接调组件并按返回值执行赋值，判定由绑定点直调组件方法。
    for delegation in (
        "hubLoadDispatcher.loadCurrentSource()",
        "hubLoadDispatcher.loadSlicePrefs()",
        "hubLoadDispatcher.currentSourceLoading()",
        "hubLoadDispatcher.canLoad()",
        "hubLoadDispatcher.canContinue()",
    ):
        assert delegation in page, f"missing delegation {delegation}"
    # ADR-725：isRepos 只认 === true 且 federatedStatuses 为普通对象才写状态。
    assert "if (result.isRepos === true" in page
    assert "root._shape.isPlainObject(result.federatedStatuses)" in page
    assert "root.federatedSourceStatuses = result.federatedStatuses" in page
    assert 'if (typeof result.statusMessage === "string"' in page
    assert "statusMessage = result.statusMessage" in page
    assert "if (!root._shape.isPlainObject(prefs)" in page
    assert "root._shape.validCriteria(prefs)) return" in page
    assert "hubRightPanel.keyStrokeMinValue = prefs.keyStrokeMin" in page
    assert "hubRightPanel.onFailActionValue = prefs.onFailAction" in page
    for fn in (
        "function loadCurrentSource(",
        "function loadSlicePrefs(",
        "function currentSourceLoading(",
        "function canLoad(",
        "function canContinue(",
    ):
        assert fn not in page, f"page still defines {fn}"
    # 超时信号接线执行原 onTriggered 体（守卫、busy 清除、报错、状态清空）。
    assert "onFederatedLoadTimedOut:" in page
    assert "if (root.federatedContentLoading) {" in page
    assert "root.federatedContentLoading = false" in page
    assert (
        'qsTr("载入超过 45 秒没回来，可能是网络慢或源没响应。已回到列表，你可以点组头「只刷新这个源」再试")'
        in page
    )
    # 启停接线走组件方法，定时器本体已迁出页面。
    assert "hubLoadDispatcher.restartFederatedTimeout()" in page
    assert page.count("hubLoadDispatcher.stopFederatedTimeout()") == 3
    assert "id: federatedLoadTimeoutTimer" not in page
    assert "interval: 45000" not in page
    # 分派与判定本体已迁出页面。
    for residual in (
        "SrcBehav.loadList(appBridge, currentSource)",
        "appBridge.getFederatedSourceStatuses()",
        "appBridge.loadSliceMetricsPrefs()",
        "SrcBehav.isLoading(currentSource, appBridge, root)",
        "key_stroke_min",
        "loadSliceMetricsPrefs",
    ):
        assert residual not in page, f"page still contains {residual}"
    # 页面 API 变化（Phase 4-part45）：右栏输入与刷新分发不再走
    # 页面转发函数名，改由绑定点 / 接线直调分派组件方法。
    # Phase 4-part42 起右栏输入改由主布局 panel* 输入供给，
    # 再由主布局原样转给右栏。
    assert "panelCurrentSourceLoading: hubLoadDispatcher.currentSourceLoading()" in page
    assert "panelCanContinue: hubLoadDispatcher.canContinue()" in page
    assert "panelReadyForLoad: root.readyForLoad" in page
    assert "hubLoadDispatcher.loadCurrentSource()" in page
    assert "root.loadCurrentSource()" not in page
    assert "root.canContinue()" not in page
    assert "root.currentSourceLoading()" not in page
