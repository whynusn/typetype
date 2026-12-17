"""载文中心右栏操作区组件化接口测试（Phase 4-part22）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 右栏底部的状态文案 +
操作按钮行（刷新 / 继续上次进度 / 联邦载文 Busy / 载入跟打）必须
整体位于 HubActionBar 内，页面只做实例化、输入供给与信号接线，
信号接线体即原内联 onClicked 本体。

关键语义（逐字保留原内联实现）：
- 状态文案：有错误时显示错误，否则显示状态；文案为空时不显示；
  错误时用 systemCriticalColor，否则用 textSecondaryColor；
- 刷新：visible 为 supportsRefresh 且 currentSource 不是 repos
  （开源文库左栏自带刷新，右栏不再重复）；enabled 为
  !currentSourceLoading；点击只发 refreshRequested，刷新分发
  （repos 走 refreshFederatedAll、其余走 loadCurrentSource）由
  页面接线执行；
- 继续上次进度：visible 只取 supportsProgress、enabled 取 canContinue
  （ADR-457 H4：只禁用不消失，未继续态由置灰表达）；点击只发
  continueRequested，页面接线调 continueLastProgress；
- 联邦载文 Busy：running 与 visible 同取 federatedContentLoading；
- 载入跟打：highlighted 与 enabled 同取 readyForLoad 且
  !federatedContentLoading；点击只发 launchRequested，页面接线
  调 hubLaunchHandler.launch()。
- 组件内不得直引桥接、启动器、页面函数与来源能力表：能力位由
  页面查 SrcBehav 后以布尔值供给。
- HCI H4（ADR-428，ADR-456 精简后）：未就绪原因 loadHint（组件内由
  上述输入直接派生）只剩校验不通过一支——校验文案本身；加载态
  （联邦载入中 / 来源加载中）与未选中态不再写句子，改由布局表达
  （同行 Busy + 已等秒数 / 左栏列表头 Busy / 左栏未选中态 + 信息
  卡缺席 + 按钮置灰）。状态文案优先级为错误 > 原因 > 状态，原因与
  状态皆空时状态文案区收起；按钮灰掉时原因不再保证有一句人话。
  禁用态按钮收不到 hover，悬停说明由覆盖在按钮上的 MouseArea 提供
  （仅禁用时可见），文案即 loadHint；loadHint 为空时悬停提示隐藏，
  不留空 tooltip。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubActionBar.qml"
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
    assert COMPONENT.is_file(), "missing HubActionBar.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubActionBar 254\.0 HubActionBar\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubActionBar"


def test_component_root_props_and_signals():
    code = _code(_read(COMPONENT))
    assert "ColumnLayout {" in code
    assert "id: root" in code
    assert 'objectName: "hubActionBar"' in code
    assert 'property string errorMessage: ""' in code
    assert 'property string statusMessage: ""' in code
    assert 'property string validationMessage: ""' in code
    assert "readonly property string loadHint:" in code
    assert 'property string currentSource: ""' in code
    assert "property bool supportsRefresh: false" in code
    assert "property bool supportsProgress: false" in code
    assert "property bool currentSourceLoading: false" in code
    assert "property bool canContinue: false" in code
    assert "property bool federatedContentLoading: false" in code
    assert "property bool readyForLoad: false" in code
    assert "signal refreshRequested()" in code
    assert "signal continueRequested()" in code
    assert "signal launchRequested()" in code


def test_status_text_logic():
    code = _code(_read(COMPONENT))
    # HCI H4：错误 > 未就绪原因 > 状态。ADR-456 之后 loadHint 只剩
    # 校验文案一支，加载 / 未选中态下状态文案区留空（行整体隐藏）；
    # 成功状态另有 toast 承载。
    # HCI H11（ADR-435，H-21）：状态文案区改 RowLayout（文案 + 复制
    # 按钮），显隐改挂行上——文案本身不再自带 visible 绑定。
    assert 'objectName: "actionBarStatusText"' in code
    assert (
        "text: root.errorMessage.length > 0 ? root.errorMessage : root.loadHint.length > 0 ? root.loadHint : root.statusMessage"
        in code
    )
    assert "visible: statusText.text.length > 0" in code
    assert (
        "color: root.errorMessage.length > 0 ? Theme.currentTheme.colors.systemCriticalColor"
        in code
    )


def test_load_hint_logic():
    code = _code(_read(COMPONENT))
    # ADR-456（R2）：S-04 判定表只剩校验不通过一支——校验文案本身；
    # 联邦载入中 / 来源加载中 / 未选中三句人话已删，改由布局表达。
    # 就绪时为空；派生只读页面已供给的输入，不读页面函数与桥接。
    for gone in (
        'qsTr("正在载入文本，请稍候…")',
        'qsTr("正在加载条目，请稍候")',
        'qsTr("先在左侧输入框里输入或粘贴文本，再点「载入跟打」。")',
        'qsTr("先在左侧列表里点一条文本，再点「载入跟打」。")',
    ):
        assert gone not in code, f"ADR-456 已删文字仍在：{gone}"
    assert "root.validationMessage.length > 0" in code
    # 校验不通过时透传校验文案本身（SliceCriteriaPanel 的 plain 文案）。
    assert "? root.validationMessage" in code
    assert code.count("readonly property string loadHint:") == 1
    load_hint_block = code.split("readonly property string loadHint:", 1)[1].split(
        "property string currentSource", 1
    )[0]
    assert "appBridge" not in load_hint_block
    assert "hubLoadDispatcher" not in load_hint_block
    assert "hubRightPanel" not in load_hint_block
    assert "federatedContentLoading" not in load_hint_block
    assert "currentSourceLoading" not in load_hint_block
    assert "readyForLoad" not in load_hint_block


def test_buttons_and_busy_logic():
    code = _code(_read(COMPONENT))
    # 刷新：repos 排除 + 加载中禁用 + 点击只发信号（ADR-457 H4：点下
    # 即记焦点回落目标，加载结束焦点仍无家可归才回此按钮）。
    assert 'text: qsTr("刷新")' in code
    assert 'visible: root.supportsRefresh && root.currentSource !== "repos"' in code
    assert "enabled: !root.currentSourceLoading" in code
    assert 'root._focusReturnTarget = "refresh"' in code
    assert "root.refreshRequested()" in code
    # 继续上次进度：ADR-457 H4 只禁用不消失——visible 只取
    # supportsProgress，未继续态由置灰表达，不再随 canContinue 消失。
    assert 'text: qsTr("继续上次进度")' in code
    assert "visible: root.supportsProgress" in code
    assert "visible: root.supportsProgress && root.canContinue" not in code
    assert "enabled: root.canContinue" in code
    assert "onClicked: root.continueRequested()" in code
    # 联邦载文 Busy：running 与 visible 同取 federatedContentLoading。
    assert "running: root.federatedContentLoading" in code
    assert "visible: running" in code
    # 载入跟打：高亮与启用同取 readyForLoad 且 !federatedContentLoading；
    # ADR-457 H4：点下即记焦点回落目标，联邦载入结束焦点仍无家可归
    # 才回此按钮。
    assert 'objectName: "actionBarLoadButton"' in code
    assert 'text: qsTr("载入跟打")' in code
    assert "highlighted: root.readyForLoad && !root.federatedContentLoading" in code
    assert "enabled: root.readyForLoad && !root.federatedContentLoading" in code
    assert 'root._focusReturnTarget = "load"' in code
    assert "root.launchRequested()" in code
    # HCI H4：禁用态按钮收不到 hover，悬停说明由覆盖层 MouseArea 提供
    # （仅按钮禁用时可见，文案即 loadHint）；ADR-456：loadHint 为空时
    # 悬停提示隐藏，不留空 tooltip；按钮包在 Item 里定宽。
    assert "Layout.preferredWidth: loadButton.implicitWidth" in code
    assert 'objectName: "loadButtonHoverArea"' in code
    assert "visible: !loadButton.enabled" in code
    assert "hoverEnabled: true" in code
    assert 'objectName: "loadButtonToolTip"' in code
    assert "text: root.loadHint" in code
    assert (
        "visible: (parent.containsMouse || loadTip.hovered)"
        " && root.loadHint.length > 0" in code
    )


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 分发与桥接调用一律走信号回页面，组件内不直引。
    assert "appBridge" not in code
    assert "hubLaunchHandler" not in code
    assert "loadCurrentSource" not in code
    assert "continueLastProgress" not in code
    assert "refreshFederatedAll" not in code
    assert "SrcBehav" not in code
    assert "textLoadPanel" not in code
    assert "sliceSettingsPanel" not in code
    assert "sliceCriteriaPanel" not in code


def test_page_only_instantiates_and_wires():
    # Phase 4-part26 起操作区已随右栏整体迁入 HubRightPanel；
    # Phase 4-part42 起右栏已随主布局整体迁入 HubMainLayout：
    # 页面只实例化 HubMainLayout 并供给操作区输入、转发三路信号；
    # HubActionBar 的唯一实例在 HubRightPanel 内，HubRightPanel
    # 的唯一实例在 HubMainLayout 内。
    page = _code(_read(PAGE))
    panel = _code(_read(REPO_ROOT / "src/qml/hub/HubRightPanel.qml"))
    layout = _code(_read(REPO_ROOT / "src/qml/hub/HubMainLayout.qml"))
    assert page.count("HubMainLayout {") == 1
    assert "id: hubMainLayout" in page
    assert layout.count("HubRightPanel {") == 1
    assert "id: rightPanel" in layout
    assert panel.count("HubActionBar {") == 1
    assert "onRefreshRequested: root.refreshRequested()" in panel
    assert "onContinueRequested: root.continueRequested()" in panel
    assert "onLaunchRequested: root.launchRequested()" in panel
    assert "onRefreshRequested: hubLayout.refreshRequested()" in layout
    assert "onContinueRequested: hubLayout.continueRequested()" in layout
    assert "onLaunchRequested: hubLayout.launchRequested()" in layout
    assert "panelErrorMessage: root.errorMessage" in page
    assert "panelStatusMessage: root.statusMessage" in page
    assert "currentSource: root.currentSource" in page
    assert (
        "panelSupportsRefresh: (SrcBehav.capabilities[root.currentSource] || {}).supportsRefresh === true"
        in page
    )
    assert (
        "panelSupportsProgress: (SrcBehav.capabilities[root.currentSource] || {}).supportsProgress === true"
        in page
    )
    assert "panelCurrentSourceLoading: hubLoadDispatcher.currentSourceLoading()" in page
    assert "panelCanContinue: hubLoadDispatcher.canContinue()" in page
    assert "panelFederatedContentLoading: root.federatedContentLoading" in page
    assert "panelReadyForLoad: root.readyForLoad" in page
    # HCI H4：校验文案经 HubRightPanel 别名透传给操作区（页面以
    # hubRightPanel.validationMessage 供给 readyForLoad 判定，同一
    # 串再由右栏原样转发给 HubActionBar 派生 loadHint）。
    assert "validationMessage: root.validationMessage" in panel
    # 信号接线体即原内联 onClicked 本体。
    assert "onRefreshRequested:" in page
    assert 'if (root.currentSource === "repos") appBridge.refreshFederatedAll()' in page
    assert "hubLoadDispatcher.loadCurrentSource()" in page
    assert "onContinueRequested: hubSelection.continueLastProgress()" in page
    assert "onLaunchRequested: hubLaunchHandler.launch()" in page
    # 内联状态文案与按钮行已迁出页面。
    assert 'text: qsTr("刷新")' not in page
    assert 'text: qsTr("继续上次进度")' not in page
    assert 'text: qsTr("载入跟打")' not in page
