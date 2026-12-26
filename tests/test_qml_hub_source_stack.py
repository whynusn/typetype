"""载文中心左栏来源栈组件化接口测试（Phase 4-part25）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 此前内联的左侧
StackLayout 六面板（本地文库 / 开源文库 / 练单器 / 晴发文 /
AI 推荐 / 自定义）必须整体位于 HubSourceStack 内，页面只做实例化、
输入供给与信号接线，不再持有任何左栏面板实例。

关键语义（逐字保留原内联实现）：
- 六面板顺序与 index 对应来源顺序 local / repos / trainer /
  wenlai / ai / custom（与 sourceKeys 一致，StackLayout
  currentIndex 由 currentSourceIndex 驱动）；
- 各面板 loading / 刷新动画状态仍经 bridge 只读读取，全部带
  null 守卫；刷新调用本身留在页面信号接线里，组件不调桥接方法；
- 自定义面板 id 不再对外可见：页面原先直读的 contentText /
  contentLength / selectedSourceKey / selectedSourceLabel 改走组件
  只读转发属性，绑定链仍为直接 QML 属性读取；
- 晴发文 / AI 面板 errorText 原先由两处直接赋值（本面板主操作清错、
  联邦接线写错）：清错仍在组件内（先清错再发信号），写错改走
  组件方法（直接赋值语义，不走绑定，避免清错冲掉绑定）；
- 其余处理器体（本地 / 练单器清错 + 桥接加载、开源文库选中 /
  载入、晴发文 / AI 导航 + 桥接载文、导入导航）全部留在页面接线里。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubSourceStack.qml"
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
    assert COMPONENT.is_file(), "missing HubSourceStack.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubSourceStack 254\.0 HubSourceStack\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubSourceStack"


def test_component_root_is_stack_layout_with_inputs():
    code = _code(_read(COMPONENT))
    assert "StackLayout {" in code
    assert "id: root" in code
    assert "currentIndex: root.currentSourceIndex" in code
    for prop in (
        "property var bridge: null",
        "property int currentSourceIndex: 0",
        'property string currentSource: "local"',
        "property var localItems: []",
        "property var trainerItems: []",
        "property var federatedEntries: []",
        "property var selectedItem: null",
        "property var federatedSourceStatuses: ({})",
        'property string localListError: ""',
        'property string trainerListError: ""',
        'property string reposEntriesError: ""',
    ):
        assert prop in code, f"missing input {prop}"


def test_component_holds_all_six_panels_and_forwards_signals():
    code = _code(_read(COMPONENT))
    assert code.count("TextSourceListPanel {") == 2
    assert "RepoEntriesPanel {" in code
    assert "WenlaiSourcePanel {" in code
    assert "AiSourcePanel {" in code
    assert "TextLoadPanel {" in code
    assert "id: textLoadPanel" in code
    # 六面板顺序即来源顺序：本地、开源、练单器、晴发文、AI、自定义。
    order = [
        code.index("TextSourceListPanel {"),
        code.index("RepoEntriesPanel {"),
        code.index("TextSourceListPanel {", code.index("RepoEntriesPanel {")),
        code.index("WenlaiSourcePanel {"),
        code.index("AiSourcePanel {"),
        code.index("TextLoadPanel {"),
    ]
    assert order == sorted(order), (
        "panel order is not local/repos/trainer/wenlai/ai/custom"
    )
    # 各面板信号全部转发为组件信号，不在组件内执行页面动作。
    for signal in (
        "signal localItemClicked(int originalIndex)",
        "signal localRefreshRequested()",
        "signal importRequested()",
        "signal reposEntryClicked(var entry)",
        "signal reposEntryActivated(var entry)",
        "signal reposRefreshRequested()",
        "signal reposRefreshSourceRequested(string authority)",
        "signal reposAddRepoRequested()",
        "signal reposSubscriptionsRequested()",
        "signal reposDiscoveryRequested()",
        "signal reposSourceInfoRequested(string authority)",
        "signal reposManageRepoRequested(string repoId, string url)",
        "signal trainerItemClicked(int originalIndex)",
        "signal trainerRefreshRequested()",
        "signal wenlaiLoadRequested()",
        "signal aiLoadRequested()",
    ):
        assert signal in code, f"missing signal {signal}"
    # loading / 刷新动画状态只读 bridge，带 null 守卫。
    assert "root.bridge ? root.bridge.localArticleLoading : false" in code
    assert "root.bridge ? root.bridge.federatedEntriesLoading : false" in code
    assert "root.bridge ? root.bridge.trainerLoading : false" in code
    assert "root.bridge ? root.bridge.refreshingFederatedSource : " in code
    assert "root.bridge ? root.bridge.refreshingFederatedSources : " in code


def test_component_forwards_custom_panel_and_instant_errors():
    code = _code(_read(COMPONENT))
    # 自定义面板只读转发（直接属性绑定，不经 JS 库）。
    assert (
        "readonly property string customContentText: textLoadPanel.contentText" in code
    )
    assert (
        "readonly property int customContentLength: textLoadPanel.contentLength" in code
    )
    assert (
        "readonly property string customSelectedSourceKey: textLoadPanel.selectedSourceKey"
        in code
    )
    assert (
        "readonly property string customSelectedSourceLabel: textLoadPanel.selectedSourceLabel"
        in code
    )
    # 即时源错误写入走方法（直接赋值，不走绑定）；主操作先清错再发信号。
    assert "function setWenlaiError(message) {" in code
    assert "wenlaiPanel.errorText = message" in code
    assert "function setAiError(message) {" in code
    assert "aiPanel.errorText = message" in code
    # 注意：wenlaiPanel 含 aiPanel 子串，故按整行缩进计数，避免误计。
    assert code.count('            wenlaiPanel.errorText = ""') == 1
    assert code.count('            aiPanel.errorText = ""') == 1
    assert "root.wenlaiLoadRequested()" in code
    assert "root.aiLoadRequested()" in code


def test_component_has_no_page_or_bridge_calls():
    code = _code(_read(COMPONENT))
    for forbidden in (
        "appBridge",
        "selectListItem",
        "checkProgress",
        "hubLaunchHandler",
        "addRepoDialog",
        "hubRepoDialogs",
        "navigateToTyping",
        "loadLocalArticles",
        "loadTrainers",
        "refreshFederatedAll",
        "loadRandomWenlaiText",
        "requestAiText",
        "SrcBehav",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_only_instantiates_and_wires():
    # Phase 4-part42 起左栏来源栈已随主布局整体迁入 HubMainLayout：
    # 页面只实例化 HubMainLayout 并供给左栏输入、转发十六路信号；
    # HubSourceStack 的唯一实例在 HubMainLayout 内，页面以同名别名
    # 承接，页面其余引用仍以原名直引。
    page = _code(_read(PAGE))
    layout = _code(_read(HUB_DIR / "HubMainLayout.qml"))
    assert page.count("HubMainLayout {") == 1
    assert "id: hubMainLayout" in page
    assert "property alias hubSourceStack: hubMainLayout.hubSourceStack" in page
    assert layout.count("HubSourceStack {") == 1
    assert "id: sourceStack" in layout
    assert "bridge: hubLayout.bridge" in layout
    assert "currentSourceIndex: hubLayout.currentSourceIndex" in layout
    assert "currentSource: hubLayout.currentSource" in layout
    assert "bridge: appBridge" in page
    assert "currentSourceIndex: root.currentSourceIndex" in page
    assert "currentSource: root.currentSource" in page
    assert "localItems: root.localItems" in page
    assert "trainerItems: root.trainerItems" in page
    assert "federatedEntries: root.federatedEntries" in page
    assert "selectedItem: root.selectedItem" in page
    assert "federatedSourceStatuses: root.federatedSourceStatuses" in page
    # 左栏面板实例全部迁出页面（不再有内联面板与左栏 id）。
    assert "id: leftStack" not in page
    assert "TextSourceListPanel {" not in page
    assert "RepoEntriesPanel {" not in page
    assert "WenlaiSourcePanel {" not in page
    assert "AiSourcePanel {" not in page
    assert "TextLoadPanel {" not in page
    assert "textLoadPanel" not in page
    assert "wenlaiPanel" not in page
    assert "aiPanel" not in page
    # 页面接线执行原内联处理器体。
    for handler in (
        "onLocalItemClicked: function(originalIndex) { hubSelection.applySelection(",
        "onLocalRefreshRequested:",
        "onImportRequested:",
        "onReposEntryClicked: function(entry) {",
        "onReposEntryActivated: function(entry) {",
        "onReposRefreshRequested: { if (appBridge) appBridge.refreshFederatedAll() }",
        "onReposSubscriptionsRequested: hubRepoDialogs.openSubscriptions()",
        "onReposDiscoveryRequested: registryDiscoveryDialog.open()",
        "onReposSourceInfoRequested: function(authority) {",
        "onReposManageRepoRequested: function(repoId, url) {",
        "onTrainerItemClicked: function(originalIndex) { hubSelection.applySelection(",
        "onTrainerRefreshRequested:",
        "onWenlaiLoadRequested: {",
        "onAiLoadRequested: {",
    ):
        assert handler in page, f"missing wiring {handler}"
    # 页面其余引用全部改走组件转发属性 / 方法。
    assert "hubSourceStack.customContentText" in page
    assert "hubSourceStack.customContentLength" in page
    assert "hubSourceStack.customSelectedSourceLabel" in page
    assert "hubSourceStack.setWenlaiError(message)" in page
    assert "hubSourceStack.setAiError(message)" in page
