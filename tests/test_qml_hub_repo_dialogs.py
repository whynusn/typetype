"""载文中心订阅管理对话框组组件化接口测试（Phase 4-part24）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 此前最后三块内联对话框
（订阅源配置 RepoConfigDialog、源详情 SourceInfoDialog、我的订阅
SubscriptionsDialog）必须整体位于 HubRepoDialogs 内，页面只做实例化
与信号接线，对话框区至此全部组件化。

关键语义（逐字保留原内联实现）：
- 两路管理接线（源详情「管理该源」、我的订阅每行「管理」）：
  先给订阅源配置对话框写 repoId 再写 repoUrl，最后 open()，
  两处接线体逐字相同，收敛为组件内 openRepoConfig 一次调用；
- 源详情打开：authority / sourceLabel / sourceType / repoId /
  repoUrl 五字段一次写齐再 open()，条目查找与回退仍在页面左栏
  处理器里（查条目本身不是对话框本职）；
- 我的订阅「添加订阅」不是本组本职：组件只发 addRepoRequested，
  页面接线打开 addRepoDialog；
- 组件内不直引页面函数、桥接方法与左栏面板：三个对话框本体
  仍按 components/ 既有惯例直接走全局 appBridge，那是本体行为，
  不在本组件的接线层新增 bridge 属性或调用。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubRepoDialogs.qml"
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
    assert COMPONENT.is_file(), "missing HubRepoDialogs.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubRepoDialogs 254\.0 HubRepoDialogs\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubRepoDialogs"


def test_component_root_open_methods_and_signal():
    code = _code(_read(COMPONENT))
    assert "Item {" in code
    assert "id: root" in code
    assert "signal addRepoRequested()" in code
    assert "function openRepoConfig(repoId, url, focusTrust, focusTakenDown) {" in code
    # ADR-725 回归：repoId 可为空（manifest 无 repo_id / 拉取失败），
    # 只拒非字符串与超长；url 才是订阅身份，必须非空。
    assert 'typeof repoId !== "string" || repoId.length > 4096' in code
    assert 'typeof url !== "string" || !url || url.length > 4096' in code
    # HCI H2：focusTrust 缺省为假，引导打开时才定位信任行。
    # HCI H10：focusTakenDown 缺省为假，徽章打开时才高亮已下架一节。
    assert "repoConfigDialog.focusTrust = focusTrust === true" in code
    # D6：源详情入口扩展为八字段（新增 rightsLicense / rightsProvenance /
    # rightsStatus），函数体跨两行声明。
    # ADR-465：认领中间态加第九字段 claimedBy（空串 = 未认领），透传给
    # SourceInfoDialog.claimedBy，详情弹窗据此出认领文案。
    assert (
        "function openSourceInfo(authority, sourceLabel, sourceType, repoId, repoUrl,"
        in code
    )
    assert "rightsLicense, rightsProvenance, rightsStatus, claimedBy) {" in code
    assert 'sourceInfoDialog.claimedBy = claimedBy || ""' in code
    assert "function openSubscriptions() {" in code


def test_component_holds_all_three_dialogs_and_internal_wiring():
    code = _code(_read(COMPONENT))
    assert "RepoConfigDialog {" in code
    assert "id: repoConfigDialog" in code
    assert "SourceInfoDialog {" in code
    assert "id: sourceInfoDialog" in code
    assert "SubscriptionsDialog {" in code
    assert "id: subscriptionsDialog" in code
    # 两路管理接线收敛为同一打开方法（字段赋值顺序与原接线一致）。
    assert "repoConfigDialog.repoId = repoId" in code
    assert "repoConfigDialog.repoUrl = url" in code
    # HCI H2：源详情「管理」不带引导标志（focusTrust 缺省），「我的订阅」
    # 每行「管理」/「去确认」透传 focusTrust。
    # HCI H10：manageRequested 加第四参 focusTakenDown，已下架徽章点进
    # 来时一路透传到配置弹窗的高亮节。
    assert "root.openRepoConfig(repoId, url)\n" in code
    assert (
        code.count("root.openRepoConfig(repoId, url, focusTrust, focusTakenDown)") == 1
    )
    assert "onManageRepoRequested: function(repoId, url) {" in code
    assert (
        "onManageRequested: function(repoId, url, focusTrust, focusTakenDown) {" in code
    )
    # 源详情八字段一次写齐再打开（D6 增加 rights 三字段）。
    assert "sourceInfoDialog.authority = authority" in code
    assert "sourceInfoDialog.sourceLabel = sourceLabel" in code
    assert "sourceInfoDialog.sourceType = sourceType" in code
    assert "sourceInfoDialog.repoId = repoId" in code
    assert "sourceInfoDialog.repoUrl = repoUrl" in code
    assert 'sourceInfoDialog.rightsLicense = rightsLicense || ""' in code
    assert 'sourceInfoDialog.rightsProvenance = rightsProvenance || ""' in code
    assert 'sourceInfoDialog.rightsStatus = rightsStatus || ""' in code
    assert "sourceInfoDialog.open()" in code
    assert "subscriptionsDialog.open()" in code
    # 我的订阅「添加订阅」只发信号，不直开添加订阅对话框。
    assert "onAddRequested: root.addRepoRequested()" in code
    assert "addRepoDialog" not in code


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    for forbidden in (
        "hubLaunchHandler",
        "selectListItem",
        "checkProgress",
        "selectedItem",
        "SrcBehav",
        "federatedEntries",
    ):
        assert forbidden not in code, f"component references {forbidden}"
    # 三个 open() 调用各只出现一次，且都在组件的打开方法体内。
    assert code.count("repoConfigDialog.open()") == 1
    assert code.count("sourceInfoDialog.open()") == 1
    assert code.count("subscriptionsDialog.open()") == 1


def test_page_only_instantiates_and_wires():
    page = _code(_read(PAGE))
    assert page.count("HubRepoDialogs {") == 1
    assert "id: hubRepoDialogs" in page
    assert "onAddRepoRequested: addRepoDialog.open()" in page
    # 左栏入口全部改走组件方法，不再直写对话框 id 与字段。
    # Phase 4-part25：左栏面板迁入 HubSourceStack 后，订阅入口经组件
    # 信号转发，页面接线名为 onReposSubscriptionsRequested。
    assert "onReposSubscriptionsRequested: hubRepoDialogs.openSubscriptions()" in page
    assert "hubRepoDialogs.openSourceInfo(" in page
    assert "hubRepoDialogs.openRepoConfig(repoId, url)" in page
    # 三对话框本体已迁出页面（不再有内联实例与直写字段）。
    assert "RepoConfigDialog {" not in page
    assert "SourceInfoDialog {" not in page
    assert "SubscriptionsDialog {" not in page
    assert "repoConfigDialog.repoId" not in page
    assert "sourceInfoDialog.authority" not in page
    assert "subscriptionsDialog.open()" not in page
