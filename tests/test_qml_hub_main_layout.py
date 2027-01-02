"""载文中心主布局组件化接口测试（Phase 4-part42）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 最后的内联
ColumnLayout（顶部来源切换 + 主体 GridLayout：左栏来源栈 /
右栏面板）必须整体位于 HubMainLayout 内，页面只做实例化、
输入供给与信号接线，组件内不直引桥接、对话框、页面函数与
来源能力表。

关键语义（逐字保留原页面实现）：
- 根为 Item、内层 ColumnLayout 撑满父项（与 TypingMainLayout
  同构）：独立冒烟加载时不读 null 父项的 width；页面侧以
  Layout.fillWidth 承接 FluentPage 内容区宽度、隐式高度承接
  内容高度；
- 顺序与断点不变：切换在上、GridLayout 在下，columns 为
  wideMode ? 2 : 1，GridLayout 高度兜底为页面可视高度减 180，
  左栏 Layout.* 与原内联一致（窄屏 / 非列表源占满宽、宽屏
  列表源 38% 起 300、上限 480）；
- 六来源键定义只此一份：页面 currentSourceIndex 仍由组件
  转发的 sourceKeys 派生；
- 左栏 / 右栏对象以别名转发：页面其余接线仍以原名直引，
  接线代码逐字不变；
- 分片开关只镜像不绑定：内层复选框改值时组件以
  sliceModeCheckedMirrored 信号把新值送回页面，页面绝不写
  sliceModeChecked 绑定（见 HubRightPanel 文件头陷阱说明）。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubMainLayout.qml"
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
    assert COMPONENT.is_file(), "missing HubMainLayout.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubMainLayout 254\.0 HubMainLayout\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubMainLayout"


def test_component_root_is_item_with_column_and_grid():
    code = _code(_read(COMPONENT))
    assert "Item {" in code
    assert "id: hubLayout" in code
    assert "implicitHeight: mainColumn.implicitHeight" in code
    assert "ColumnLayout {" in code
    assert "id: mainColumn" in code
    assert "anchors.fill: parent" in code
    assert "spacing: 16" in code
    assert "GridLayout {" in code
    assert "columns: hubLayout.wideMode ? 2 : 1" in code
    assert (
        "Layout.preferredHeight: Math.max(implicitHeight, hubLayout.pageHeight - 180)"
        in code
    )
    assert "columnSpacing: 12" in code
    assert "rowSpacing: 12" in code


def test_component_contains_single_instances_and_forwards():
    code = _code(_read(COMPONENT))
    assert code.count("HubSourceSwitcher {") == 1
    assert "id: sourceSwitcher" in code
    assert "currentIndex: hubLayout.currentSourceIndex" in code
    assert "onSourceSelected: function(key) { hubLayout.sourceSelected(key) }" in code
    assert code.count("HubSourceStack {") == 1
    assert "id: sourceStack" in code
    assert "Layout.fillWidth: !hubLayout.wideMode || !hubLayout.isListSource" in code
    assert (
        "Layout.preferredWidth: hubLayout.wideMode ? Math.max(300, parent.width * 0.38) : parent.width"
        in code
    )
    assert (
        "Layout.maximumWidth: hubLayout.isListSource && hubLayout.wideMode ? 480 : parent.width"
        in code
    )
    assert "bridge: hubLayout.bridge" in code
    assert "currentSourceIndex: hubLayout.currentSourceIndex" in code
    assert "currentSource: hubLayout.currentSource" in code
    for forward in (
        "onLocalItemClicked: function(originalIndex) { hubLayout.localItemClicked(originalIndex) }",
        "onLocalRefreshRequested: hubLayout.localRefreshRequested()",
        "onImportRequested: hubLayout.importRequested()",
        "onReposEntryClicked: function(entry) { hubLayout.reposEntryClicked(entry) }",
        "onReposEntryActivated: function(entry) { hubLayout.reposEntryActivated(entry) }",
        "onReposRefreshRequested: hubLayout.reposRefreshRequested()",
        "onReposRefreshSourceRequested: function(authority) { hubLayout.reposRefreshSourceRequested(authority) }",
        "onReposAddRepoRequested: hubLayout.reposAddRepoRequested()",
        "onReposSubscriptionsRequested: hubLayout.reposSubscriptionsRequested()",
        "onReposDiscoveryRequested: hubLayout.reposDiscoveryRequested()",
        "onReposSourceInfoRequested: function(authority) { hubLayout.reposSourceInfoRequested(authority) }",
        "onReposManageRepoRequested: function(repoId, url) { hubLayout.reposManageRepoRequested(repoId, url) }",
        "onTrainerItemClicked: function(originalIndex) { hubLayout.trainerItemClicked(originalIndex) }",
        "onTrainerRefreshRequested: hubLayout.trainerRefreshRequested()",
        "onWenlaiLoadRequested: hubLayout.wenlaiLoadRequested()",
        "onAiLoadRequested: hubLayout.aiLoadRequested()",
    ):
        assert forward in code, f"missing stack forward {forward}"
    assert code.count("HubRightPanel {") == 1
    assert "id: rightPanel" in code
    assert "visible: hubLayout.isListSource" in code
    assert "title: hubLayout.panelTitle" in code
    assert "infoVisible: hubLayout.panelInfoVisible" in code
    assert "readyForLoad: hubLayout.panelReadyForLoad" in code
    assert (
        "onSliceModeCheckedChanged: hubLayout.sliceModeCheckedMirrored(rightPanel.sliceModeChecked)"
        in code
    )
    for forward in (
        "onRenameRequested: hubLayout.renameRequested()",
        "onDeleteRequested: hubLayout.deleteRequested()",
        "onRefreshRequested: hubLayout.refreshRequested()",
        "onContinueRequested: hubLayout.continueRequested()",
        "onLaunchRequested: hubLayout.launchRequested()",
    ):
        assert forward in code, f"missing panel forward {forward}"


def test_component_declares_inputs_aliases_signals():
    code = _code(_read(COMPONENT))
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
        "property real pageHeight: 0",
        "property bool wideMode: false",
        "property bool isListSource: false",
        'property string panelTitle: ""',
        "property var panelInfoTextId: null",
        "property int panelInfoCharCount: 0",
        'property string panelInfoContent: ""',
        "property bool panelInfoVisible: false",
        "property bool panelSupportsEdit: false",
        "property bool panelHasSelected: false",
        "property bool panelSelectedIsBundled: false",
        'property string panelErrorMessage: ""',
        'property string panelStatusMessage: ""',
        "property bool panelSupportsRefresh: false",
        "property bool panelSupportsProgress: false",
        "property bool panelCurrentSourceLoading: false",
        "property bool panelCanContinue: false",
        "property bool panelFederatedContentLoading: false",
        "property bool panelReadyForLoad: false",
    ):
        assert prop in code, f"missing input {prop}"
    assert "readonly property alias sourceKeys: sourceSwitcher.sourceKeys" in code
    assert "property alias hubSourceStack: sourceStack" in code
    assert "property alias hubRightPanel: rightPanel" in code
    for signal in (
        "signal sourceSelected(string key)",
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
        "signal sliceModeCheckedMirrored(bool checked)",
        "signal renameRequested()",
        "signal deleteRequested()",
        "signal refreshRequested()",
        "signal continueRequested()",
        "signal launchRequested()",
    ):
        assert signal in code, f"missing signal {signal}"


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 分发与桥接调用一律走信号回页面，组件内不直引。
    for forbidden in (
        "appBridge",
        "renameArticleDialog",
        "deleteArticleDialog",
        "hubLaunchHandler",
        "hubRepoDialogs",
        "addRepoDialog",
        "hubActivation",
        "SrcBehav",
        "itemDisplayTitle",
        "loadCurrentSource",
        "continueLastProgress",
        "refreshFederatedAll",
        "Window.window",
        "Qt.resolvedUrl",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_only_instantiates_and_wires():
    # Phase 4-part42 起主布局整体迁入 HubMainLayout：页面
    # 只实例化 HubMainLayout 并供给布局输入、转发全部信号；
    # 切换 / 左栏 / 右栏的唯一实例在 HubMainLayout 内。
    page = _code(_read(PAGE))
    assert page.count("HubMainLayout {") == 1
    assert "id: hubMainLayout" in page
    assert "Layout.fillWidth: true" in page
    assert "property alias hubSourceStack: hubMainLayout.hubSourceStack" in page
    assert "property alias hubRightPanel: hubMainLayout.hubRightPanel" in page
    assert (
        "readonly property int currentSourceIndex: "
        "hubMainLayout.sourceKeys.indexOf(currentSource)"
    ) in page
    for binding in (
        "bridge: appBridge",
        "currentSourceIndex: root.currentSourceIndex",
        "currentSource: root.currentSource",
        "localItems: root.localItems",
        "trainerItems: root.trainerItems",
        "federatedEntries: root.federatedEntries",
        "selectedItem: root.selectedItem",
        "federatedSourceStatuses: root.federatedSourceStatuses",
        "localListError: root.localListError",
        "trainerListError: root.trainerListError",
        "reposEntriesError: root.reposEntriesError",
        "pageHeight: root.height",
        "wideMode: root.wideMode",
        "isListSource: root.isListSource",
        "panelTitle: hubSelection.cardTitle()",
        "panelInfoTextId: hubSelection.cardId()",
        "panelInfoCharCount: hubSelection.cardCharCount()",
        "panelInfoContent: hubSelection.cardContent()",
        "panelSupportsEdit: (SrcBehav.capabilities[root.currentSource] || {}).supportsEdit === true",
        "panelHasSelected: root.selectedItem !== null",
        "panelSelectedIsBundled: root.selectedItem ? !!root.selectedItem.isBundled : false",
        "panelErrorMessage: root.errorMessage",
        "panelStatusMessage: root.statusMessage",
        "panelSupportsRefresh: (SrcBehav.capabilities[root.currentSource] || {}).supportsRefresh === true",
        "panelSupportsProgress: (SrcBehav.capabilities[root.currentSource] || {}).supportsProgress === true",
        "panelCurrentSourceLoading: hubLoadDispatcher.currentSourceLoading()",
        "panelCanContinue: hubLoadDispatcher.canContinue()",
        "panelFederatedContentLoading: root.federatedContentLoading",
        "panelReadyForLoad: root.readyForLoad",
    ):
        assert binding in page, f"missing layout input {binding}"
    # 信号接线体即原内联处理器体。
    for handler in (
        "if (root._shape.isSourceKey(key)) root.currentSource = key",  # ADR-725 来源键白名单守卫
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
        "onSliceModeCheckedMirrored: function(checked) { root.sliceModeChecked = checked }",
        "onRenameRequested: renameArticleDialog.open()",
        "onDeleteRequested: deleteArticleDialog.open()",
        "onContinueRequested: hubSelection.continueLastProgress()",
        "onLaunchRequested: hubLaunchHandler.launch()",
    ):
        assert handler in page, f"missing wiring {handler}"
    # 分片开关只镜像，不绑定供给：实例块内在镜像处理器之前
    # 不得出现 sliceModeChecked 绑定（HubLaunchHandler 处的同名
    # 绑定不在实例块内，不受此断言影响）。
    layout_block = page.split("HubMainLayout {", 1)[1].split(
        "onSliceModeCheckedMirrored", 1
    )[0]
    assert "sliceModeChecked:" not in layout_block
    # 内联布局本体已迁出页面。
    assert "HubSourceSwitcher {" not in page
    assert "HubSourceStack {" not in page
    assert "HubRightPanel {" not in page
    assert "id: container" not in page
    assert "id: hubSourceSwitcher" not in page
    assert "id: hubSourceStack" not in page
    assert "id: hubRightPanel" not in page
    assert "GridLayout {" not in page
    assert "Segmented {" not in page
