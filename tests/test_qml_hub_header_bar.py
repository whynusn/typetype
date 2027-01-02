"""载文中心右栏标题行组件化接口测试（Phase 4-part23）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 右栏顶部的标题行
（打开图标 + 标题文案 + 来源专属重命名 / 删除按钮行）必须整体
位于 HubHeaderBar 内，页面只做实例化、输入供给与信号接线，
信号接线体即原内联 onClicked 本体。

关键语义（逐字保留原内联实现）：
- 标题文案：Text 的 text 取页面供给的 title（即 itemDisplayTitle()），
  BodyStrong、ElideRight；
- 编辑按钮行：visible 只取 supportsEdit（ADR-457 H6：只禁用不消失，
  未选中态由置灰图标表达）；行在不支持编辑的来源下仍整体隐藏；
- 重命名 / 删除：enabled 为 hasSelected 且 !selectedIsBundled；
  点击只发 renameRequested / deleteRequested，页面接线分别打开
  renameArticleDialog / deleteArticleDialog；
- 组件内不得直引桥接、对话框、页面函数与来源能力表：能力位与
  选中状态由页面查 SrcBehav / selectedItem 后以布尔值供给。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubHeaderBar.qml"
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
    assert COMPONENT.is_file(), "missing HubHeaderBar.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubHeaderBar 254\.0 HubHeaderBar\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubHeaderBar"


def test_component_root_props_and_signals():
    code = _code(_read(COMPONENT))
    assert "RowLayout {" in code
    assert "id: root" in code
    assert 'property string title: ""' in code
    assert "property bool supportsEdit: false" in code
    assert "property bool hasSelected: false" in code
    assert "property bool selectedIsBundled: false" in code
    assert "signal renameRequested()" in code
    assert "signal deleteRequested()" in code


def test_title_and_edit_row_logic():
    code = _code(_read(COMPONENT))
    assert 'icon: "ic_fluent_open_20_regular"' in code
    assert "typography: Typography.BodyStrong" in code
    assert "text: root.title" in code
    assert "elide: Text.ElideRight" in code
    # ADR-457 H6：只禁用不消失——行 visible 只取 supportsEdit，未选中
    # 态由按钮置灰表达，不再随 hasSelected 消失。
    assert "visible: root.supportsEdit" in code
    assert "visible: root.supportsEdit && root.hasSelected" not in code
    assert 'icon.name: "ic_fluent_rename_20_regular"' in code
    assert 'icon.name: "ic_fluent_delete_20_regular"' in code
    assert code.count("enabled: root.hasSelected && !root.selectedIsBundled") == 2
    assert "onClicked: root.renameRequested()" in code
    assert "onClicked: root.deleteRequested()" in code
    assert 'text: qsTr("重命名")' in code
    assert 'text: qsTr("删除")' in code


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 分发与对话框打开一律走信号回页面，组件内不直引。
    assert "appBridge" not in code
    assert "renameArticleDialog" not in code
    assert "deleteArticleDialog" not in code
    assert "itemDisplayTitle" not in code
    assert "SrcBehav" not in code
    assert "selectedItem" not in code


def test_page_only_instantiates_and_wires():
    # Phase 4-part26 起标题行已随右栏整体迁入 HubRightPanel；
    # Phase 4-part42 起右栏已随主布局整体迁入 HubMainLayout：
    # 页面只实例化 HubMainLayout 并供给标题行输入、转发两路信号；
    # HubHeaderBar 的唯一实例在 HubRightPanel 内，HubRightPanel
    # 的唯一实例在 HubMainLayout 内。
    page = _code(_read(PAGE))
    panel = _code(_read(REPO_ROOT / "src/qml/hub/HubRightPanel.qml"))
    layout = _code(_read(REPO_ROOT / "src/qml/hub/HubMainLayout.qml"))
    assert page.count("HubMainLayout {") == 1
    assert "id: hubMainLayout" in page
    assert layout.count("HubRightPanel {") == 1
    assert "id: rightPanel" in layout
    assert "panelTitle: hubSelection.cardTitle()" in page
    assert (
        "panelSupportsEdit: (SrcBehav.capabilities[root.currentSource] || {}).supportsEdit === true"
        in page
    )
    assert "panelHasSelected: root.selectedItem !== null" in page
    assert (
        "panelSelectedIsBundled: root.selectedItem ? !!root.selectedItem.isBundled : false"
        in page
    )
    # 信号接线体即原内联 onClicked 本体。
    assert "onRenameRequested: renameArticleDialog.open()" in page
    assert "onDeleteRequested: deleteArticleDialog.open()" in page
    assert panel.count("HubHeaderBar {") == 1
    assert "onRenameRequested: root.renameRequested()" in panel
    assert "onDeleteRequested: root.deleteRequested()" in panel
    # 内联标题行已迁出页面（右栏不再有打开图标与重命名/删除内联按钮）。
    assert 'icon: "ic_fluent_open_20_regular"' not in page
    assert 'icon.name: "ic_fluent_rename_20_regular"' not in page
    assert 'icon.name: "ic_fluent_delete_20_regular"' not in page
