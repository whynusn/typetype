"""载文中心右侧面板整体组件化接口测试（Phase 4-part26）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 右栏 Frame 整体
（标题行 + 信息卡 + 分片/达标设置 + 操作区）必须整体位于
HubRightPanel 内，页面只做实例化、输入供给与信号接线，信号
接线体即原内联 onClicked 本体。

关键语义（逐字保留原内联实现）：
- 根 Frame：radius 6、hoverable false、padding 12，内层
  ColumnLayout spacing 10；
- 标题行与信息卡同取页面供给的 title（即 itemDisplayTitle()）；
- 信息卡可见性由页面按原内联条件供给（supportsPreview 且
  custom 靠自定义字数、其余靠是否选中），组件内不算；
- 分片设置：contentLength 取 infoCharCount，sliceSize 100、
  startSlice 1 默认值不变；达标面板 visible 取组件自有
  sliceModeChecked；
- 分片开关不用别名：组件自有 sliceModeChecked，内层面板以
  原页面模式双向同步；页面侧只以 onSliceModeCheckedChanged
  镜像，绝不写 sliceModeChecked 绑定（见组件文件头陷阱说明）；
- 面板属性以别名转发：启动编排与偏好加载读 hubRightPanel.*，
  页面不再直引 sliceSettingsPanel / sliceCriteriaPanel；
- 组件内不得直引桥接、对话框、页面函数与来源能力表。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubRightPanel.qml"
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
    assert COMPONENT.is_file(), "missing HubRightPanel.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubRightPanel 254\.0 HubRightPanel\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubRightPanel"


def test_component_root_and_inner_blocks():
    code = _code(_read(COMPONENT))
    assert "Frame {" in code
    assert "id: root" in code
    assert "radius: 6" in code
    assert "hoverable: false" in code
    assert "padding: 12" in code
    assert "spacing: 10" in code
    assert code.count("HubHeaderBar {") == 1
    assert code.count("TextInfoCard {") == 1
    assert code.count("SliceSettingsPanel {") == 1
    assert code.count("SliceCriteriaPanel {") == 1
    assert code.count("HubActionBar {") == 1
    assert "color: Theme.currentTheme.colors.cardBorderColor" in code
    assert "Item { Layout.fillHeight: true }" in code


def test_component_inputs_and_signals():
    code = _code(_read(COMPONENT))
    for prop in (
        'property string title: ""',
        "property var infoTextId: null",
        "property int infoCharCount: 0",
        'property string infoContent: ""',
        "property bool infoVisible: false",
        "property bool supportsEdit: false",
        "property bool hasSelected: false",
        "property bool selectedIsBundled: false",
        'property string errorMessage: ""',
        'property string statusMessage: ""',
        'property string currentSource: ""',
        "property bool supportsRefresh: false",
        "property bool supportsProgress: false",
        "property bool currentSourceLoading: false",
        "property bool canContinue: false",
        "property bool federatedContentLoading: false",
        "property bool readyForLoad: false",
        "property bool sliceModeChecked: true",
    ):
        assert prop in code, f"missing {prop}"
    for signal in (
        "signal renameRequested()",
        "signal deleteRequested()",
        "signal refreshRequested()",
        "signal continueRequested()",
        "signal launchRequested()",
    ):
        assert signal in code, f"missing {signal}"


def test_component_panel_aliases_and_slice_mode_mirror():
    code = _code(_read(COMPONENT))
    # 分片设置与达标设置以别名转发（totalSlices / validationMessage 只读）。
    for alias in (
        "property alias sliceSize: sliceSettingsPanel.sliceSize",
        "property alias startSlice: sliceSettingsPanel.startSlice",
        "readonly property alias totalSlices: sliceSettingsPanel.totalSlices",
        "property alias fullShuffleChecked: sliceSettingsPanel.fullShuffleChecked",
        "property alias conditionChecked: sliceCriteriaPanel.conditionChecked",
        "property alias keyStrokeMinValue: sliceCriteriaPanel.keyStrokeMinValue",
        "property alias advanceModeValue: sliceCriteriaPanel.advanceModeValue",
        "readonly property alias validationMessage: sliceCriteriaPanel.validationMessage",
    ):
        assert alias in code, f"missing alias {alias}"
    # 分片开关是自有属性，不是别名；内层面板按原页面模式双向同步。
    assert "property alias sliceModeChecked" not in code
    assert "sliceModeChecked: root.sliceModeChecked" in code
    assert "onSliceModeCheckedChanged: root.sliceModeChecked = sliceModeChecked" in code
    assert "visible: root.sliceModeChecked" in code
    # 信息卡与分片设置取组件输入，不直读页面。
    assert "title: root.title" in code
    assert "textId: root.infoTextId" in code
    assert "charCount: root.infoCharCount" in code
    assert "content: root.infoContent" in code
    assert "visible: root.infoVisible" in code
    assert "contentLength: root.infoCharCount" in code
    assert "sliceSize: 100" in code
    assert "startSlice: 1" in code


def test_action_bar_receives_validation_message():
    # HCI H4（ADR-428）：分片达标校验文案经右栏别名原样转发给操作区，
    # 供 HubActionBar 派生「载入跟打」未就绪原因 loadHint；右栏本身
    # 不新增属性（validationMessage 别名早已存在，供页面 readyForLoad
    # 判定用），只在 HubActionBar 实例块里加一行供给。
    code = _code(_read(COMPONENT))
    assert code.count("HubActionBar {") == 1
    action_bar_block = code.split("HubActionBar {", 1)[1]
    assert "validationMessage: root.validationMessage" in action_bar_block
    assert "errorMessage: root.errorMessage" in action_bar_block
    assert "statusMessage: root.statusMessage" in action_bar_block


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 分发与桥接调用一律走信号回页面，组件内不直引。
    for forbidden in (
        "appBridge",
        "renameArticleDialog",
        "deleteArticleDialog",
        "hubLaunchHandler",
        "continueLastProgress",
        "loadCurrentSource",
        "refreshFederatedAll",
        "SrcBehav",
        "itemDisplayTitle",
        "selectedItem",
        "hubSourceStack",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_only_instantiates_and_wires():
    # Phase 4-part42 起右栏已随主布局整体迁入 HubMainLayout：
    # 页面只实例化 HubMainLayout 并供给右栏输入、转发信号；
    # HubRightPanel 的唯一实例在 HubMainLayout 内，页面以同名
    # 别名承接，启动编排与偏好加载仍以原名直引。
    page = _code(_read(PAGE))
    layout = _code(_read(REPO_ROOT / "src/qml/hub/HubMainLayout.qml"))
    assert page.count("HubMainLayout {") == 1
    assert "id: hubMainLayout" in page
    assert layout.count("HubRightPanel {") == 1
    assert "id: rightPanel" in layout
    assert "isListSource: root.isListSource" in page
    assert "visible: hubLayout.isListSource" in layout
    assert "panelTitle: hubSelection.cardTitle()" in page
    assert "panelInfoTextId: hubSelection.cardId()" in page
    assert "panelInfoCharCount: hubSelection.cardCharCount()" in page
    assert "panelInfoContent: hubSelection.cardContent()" in page
    assert (
        "panelSupportsEdit: (SrcBehav.capabilities[root.currentSource] || {}).supportsEdit === true"
        in page
    )
    assert "panelErrorMessage: root.errorMessage" in page
    assert "panelCurrentSourceLoading: hubLoadDispatcher.currentSourceLoading()" in page
    assert "panelCanContinue: hubLoadDispatcher.canContinue()" in page
    assert "panelReadyForLoad: root.readyForLoad" in page
    # 分片开关只镜像，不绑定供给：实例块内在镜像处理器之前
    # 不得出现 sliceModeChecked 绑定（HubLaunchHandler 处的同名
    # 绑定不在实例块内，不受此断言影响）。
    assert (
        "onSliceModeCheckedMirrored: function(checked) { root.sliceModeChecked = checked }"
        in page
    )
    panel_block = page.split("HubMainLayout {", 1)[1].split(
        "onSliceModeCheckedMirrored", 1
    )[0]
    assert "sliceModeChecked:" not in panel_block
    # 信号接线体即原内联 onClicked 本体。
    assert "onRenameRequested: renameArticleDialog.open()" in page
    assert "onDeleteRequested: deleteArticleDialog.open()" in page
    assert "onContinueRequested: hubSelection.continueLastProgress()" in page
    assert "onLaunchRequested: hubLaunchHandler.launch()" in page
    # 启动编排与偏好加载、就绪判定走 hubRightPanel 转发。
    assert "sliceSize: hubRightPanel.sliceSize" in page
    assert "conditionChecked: hubRightPanel.conditionChecked" in page
    assert "hubRightPanel.keyStrokeMinValue" in page
    assert "!hubRightPanel.validationMessage" in page
    # 右栏内联块已迁出页面。
    assert "id: rightPanel" not in page
    assert "SliceSettingsPanel {" not in page
    assert "SliceCriteriaPanel {" not in page
    assert "TextInfoCard {" not in page
    assert "sliceSettingsPanel" not in page
    assert "sliceCriteriaPanel" not in page
