"""载文中心本地文章管理对话框组件化接口测试（Phase 4-part20）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的删除确认与重命名
Dialog 本体必须整体位于 HubDeleteArticleDialog / HubRenameArticleDialog
内，页面只做实例化、桥接与选中项供给；对话框自身的删除 / 重命名
调用走 bridge 属性（与 HubAddRepoDialog 的桥接约定一致），成功后
的重载仍由 HubBridgeSync 的本地文章变更接线执行，组件内不得直写
页面属性 / 直调页面函数。

关键语义（逐字保留原内联实现）：
- 删除：确认文本用 articleTitle(selectedItem)，确认时用
  articleId(selectedItem) 调 deleteLocalArticle，空桥接 / 空 id 守卫；
- 重命名：打开时用 articleTitle(selectedItem) 回填并全选聚焦，
  确认时空名称 / 空桥接 / 空 id 均不调用 renameLocalArticle。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
DELETE_COMPONENT = HUB_DIR / "HubDeleteArticleDialog.qml"
RENAME_COMPONENT = HUB_DIR / "HubRenameArticleDialog.qml"
QMLDIR = HUB_DIR / "qmldir"


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _code(source: str) -> str:
    """去掉 // 行注释与 /* */ 块注释后的代码体。"""
    source = re.sub(r"/\*.*?\*/", "", source, flags=re.DOTALL)
    return "\n".join(
        line for line in source.splitlines() if not line.strip().startswith("//")
    )


def test_components_and_qmldir_registration_exist():
    assert DELETE_COMPONENT.is_file(), "missing HubDeleteArticleDialog.qml"
    assert RENAME_COMPONENT.is_file(), "missing HubRenameArticleDialog.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    for name in ("HubDeleteArticleDialog", "HubRenameArticleDialog"):
        assert re.search(
            rf"^{name} 254\.0 {name}\.qml$",
            qmldir,
            re.MULTILINE,
        ), f"missing qmldir registration for {name}"


def test_delete_dialog_body_and_bridge_call():
    code = _code(_read(DELETE_COMPONENT))
    assert "Dialog {" in code
    assert "id: root" in code
    assert 'title: qsTr("确认删除")' in code
    assert "standardButtons: Dialog.Ok | Dialog.Cancel" in code
    assert "property var bridge: null" in code
    assert "property var selectedItem: null" in code
    assert "SrcBehav.articleTitle(root.selectedItem)" in code
    assert "SrcBehav.articleId(root.selectedItem)" in code
    assert "root.bridge.deleteLocalArticle(id)" in code
    assert "if (root.bridge && id)" in code
    # 对话框本职操作走 bridge 属性，不直引页面桥接、不写页面属性。
    assert "appBridge" not in code
    assert "statusMessage" not in code
    assert "errorMessage" not in code


def test_rename_dialog_body_and_bridge_call():
    code = _code(_read(RENAME_COMPONENT))
    assert "Dialog {" in code
    assert "id: root" in code
    assert 'title: qsTr("重命名")' in code
    assert "standardButtons: Dialog.Ok | Dialog.Cancel" in code
    assert "property var bridge: null" in code
    assert "property var selectedItem: null" in code
    assert "id: renameTextField" in code
    # 打开时回填标题并全选聚焦（原内联 onOpened 逐字保留）。
    opened_at = code.index("onOpened:")
    opened_body = code[opened_at : code.index("onAccepted:", opened_at)]
    assert (
        "renameTextField.text = SrcBehav.articleTitle(root.selectedItem)" in opened_body
    )
    assert "renameTextField.selectAll()" in opened_body
    assert "renameTextField.forceActiveFocus()" in opened_body
    # 确认时空名称 / 空桥接 / 空 id 均不调用。
    accepted_body = code[code.index("onAccepted:") :]
    assert "var newName = renameTextField.text.trim()" in accepted_body
    assert "SrcBehav.articleId(root.selectedItem)" in accepted_body
    assert (
        "if (newName && root.bridge && id) root.bridge.renameLocalArticle(id, newName)"
        in accepted_body
    )
    assert "appBridge" not in code
    assert "statusMessage" not in code
    assert "errorMessage" not in code


def test_page_only_instantiates_and_opens():
    page = _read(PAGE)
    assert "HubDeleteArticleDialog {" in page
    assert "id: deleteArticleDialog" in page
    assert "HubRenameArticleDialog {" in page
    assert "id: renameArticleDialog" in page
    # 两处实例均供给桥接与选中项；右栏按钮只做打开。
    # Phase 4-part23 起标题行已抽成 HubHeaderBar，打开动作由其
    # 两路信号接线执行（原内联 onClicked 本体），不再是内联 onClicked。
    for instance in ("deleteArticleDialog", "renameArticleDialog"):
        at = page.index(f"id: {instance}")
        body = page[at : page.index("\n    }", at)]
        assert "bridge: appBridge" in body
        assert "selectedItem: root.selectedItem" in body
    assert "onDeleteRequested: deleteArticleDialog.open()" in page
    assert "onRenameRequested: renameArticleDialog.open()" in page
    # 内联 Dialog 本体与旧 id 已不在页面；删除 / 重命名调用已随之迁出。
    assert "id: deleteConfirmDialog" not in page
    assert "id: renameDialog" not in page
    assert "deleteLocalArticle" not in page
    assert "renameLocalArticle" not in page
    assert "id: renameTextField" not in page
