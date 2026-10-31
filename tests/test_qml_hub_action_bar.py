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
- 继续上次进度：visible 与 enabled 同取 canContinue；点击只发
  continueRequested，页面接线调 continueLastProgress；
- 联邦载文 Busy：running 与 visible 同取 federatedContentLoading；
- 载入跟打：highlighted 与 enabled 同取 readyForLoad 且
  !federatedContentLoading；点击只发 launchRequested，页面接线
  调 hubLaunchHandler.launch()。
- 组件内不得直引桥接、启动器、页面函数与来源能力表：能力位由
  页面查 SrcBehav 后以布尔值供给。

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
    assert 'property string errorMessage: ""' in code
    assert 'property string statusMessage: ""' in code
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
    assert (
        "text: root.errorMessage.length > 0 ? root.errorMessage : root.statusMessage"
        in code
    )
    assert "visible: text.length > 0" in code
    assert (
        "color: root.errorMessage.length > 0 ? Theme.currentTheme.colors.systemCriticalColor"
        in code
    )


def test_buttons_and_busy_logic():
    code = _code(_read(COMPONENT))
    # 刷新：repos 排除 + 加载中禁用 + 点击只发信号。
    assert 'text: qsTr("刷新")' in code
    assert 'visible: root.supportsRefresh && root.currentSource !== "repos"' in code
    assert "enabled: !root.currentSourceLoading" in code
    assert "onClicked: root.refreshRequested()" in code
    # 继续上次进度：visible 与 enabled 同取 canContinue。
    assert 'text: qsTr("继续上次进度")' in code
    assert "visible: root.supportsProgress && root.canContinue" in code
    assert "enabled: root.canContinue" in code
    assert "onClicked: root.continueRequested()" in code
    # 联邦载文 Busy：running 与 visible 同取 federatedContentLoading。
    assert "running: root.federatedContentLoading" in code
    assert "visible: running" in code
    # 载入跟打：高亮与启用同取 readyForLoad 且 !federatedContentLoading。
    assert 'text: qsTr("载入跟打")' in code
    assert "highlighted: root.readyForLoad && !root.federatedContentLoading" in code
    assert "enabled: root.readyForLoad && !root.federatedContentLoading" in code
    assert "onClicked: root.launchRequested()" in code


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
        "panelSupportsRefresh: SrcBehav.capabilities[root.currentSource].supportsRefresh"
        in page
    )
    assert (
        "panelSupportsProgress: SrcBehav.capabilities[root.currentSource].supportsProgress"
        in page
    )
    assert "panelCurrentSourceLoading: hubLoadDispatcher.currentSourceLoading()" in page
    assert "panelCanContinue: hubLoadDispatcher.canContinue()" in page
    assert "panelFederatedContentLoading: root.federatedContentLoading" in page
    assert "panelReadyForLoad: root.readyForLoad" in page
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
