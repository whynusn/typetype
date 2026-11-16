"""联邦注册表发现页对话框组件化接口测试（D1-part2）。

无需 Qt 的静态接口交叉检查：HubRegistryDiscoveryDialog 必须是只读
展示组件——打开时经 bridge 拉取注册表索引、按 hub 列出名称/状态/
描述/标签/背书数/背书人/无效背书提示，订阅只把 manifest_url 交给既有 bridge.addRepo
（仍走 manifest 验签 + TOFU + 显式确认），不自动订阅、不调任何
写操作（removeRepo / setRepoEnabled / confirmRepoTrust）；入口为
HubAddRepoDialog 的「浏览注册表」按钮信号，页面只做实例化与接线。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
ADD_REPO_DIALOG = HUB_DIR / "HubAddRepoDialog.qml"
COMPONENT = HUB_DIR / "HubRegistryDiscoveryDialog.qml"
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
    assert COMPONENT.is_file(), "missing HubRegistryDiscoveryDialog.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubRegistryDiscoveryDialog 254\.0 HubRegistryDiscoveryDialog\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_is_read_only_dialog_with_own_state_and_bridge():
    code = _code(_read(COMPONENT))
    assert re.search(r"^Dialog \{", code, re.MULTILINE)
    for prop in (
        "property var _hubs",
        "property string _signatureStatus",
        "property bool _loading",
        "property string _error",
        "property var bridge",
    ):
        assert prop in code, f"missing {prop}"
    # 打开即拉取索引（缓存优先），失败/成功两路回写自身状态。
    assert "refreshRegistryIndex(false)" in code
    assert "onRegistryIndexLoaded" in code
    assert "onRegistryIndexFailed" in code
    # 只读：不得调用任何订阅写操作；订阅只交 URL 给既有 addRepo 流程。
    for forbidden in (
        "removeRepo(",
        "setRepoEnabled(",
        "confirmRepoTrust(",
        "rejectRepoTrust(",
    ):
        assert forbidden not in code, f"discovery dialog must not call {forbidden}"
    assert "root.bridge.addRepo(url)" in code
    assert "root._subscribeHub(modelData.manifest_url)" in code
    # 发现不是信任：页内必须明示，且展示签名状态与背书数。
    assert "只做发现" in code
    assert "signed-valid" in code and "unsigned" in code
    assert "背书" in code
    # D3-part2：背书人明细与无效背书提示（只读展示，不新增写操作）。
    assert "modelData.endorsed_by" in code
    assert "modelData.endorsements_invalid" in code
    assert "由 %1 背书" in code
    assert "未通过验证，已忽略" in code


def test_add_repo_dialog_offers_discovery_entry():
    code = _code(_read(ADD_REPO_DIALOG))
    assert "signal discoveryRequested()" in code
    assert "浏览注册表" in code
    assert "root.discoveryRequested()" in code


def test_discovery_subscribe_feedback_loop_h1():
    """HCI H1（ADR-425）：发现页订阅反馈闭环。

    点「订阅」后不静默关对话框：行内转圈（正在订阅… + BusyIndicator，
    按钮禁用防重复点）→ 成功变「已订阅 ✓」并经 subscriptionAddedRequested
    请页面发成功 toast；失败行内恢复按钮 + 行下红字 + 「重试」。
    """
    code = _code(_read(COMPONENT))
    # 成功信号（页面接线发 4 秒 toast）与每行状态机。
    assert "signal subscriptionAddedRequested(string url, string name)" in code
    assert "property var _subStates" in code
    assert "property var _subErrors" in code
    # 点订阅不再静默关闭对话框。
    assert "root.close()" not in code
    assert "root.bridge.addRepo(url)" in code
    assert "root._subscribeHub(modelData.manifest_url)" in code
    # 三态按钮文案与转圈。
    assert "正在订阅…" in code
    assert "已订阅 ✓" in code
    assert "重试" in code
    assert "BusyIndicator" in code
    # 成功/失败归属：reposChanged 含 URL → 已订阅；物化失败带 URL → 行内失败；
    # 订阅确认失败 → 正在订阅的行转失败；物化成功（条目 _repo_url）→ 补位已订阅。
    assert "onReposChanged" in code
    assert "onReposLoadFailed" in code
    assert "onRepoMaterializeFailed" in code
    assert "onRegistryFederatedEntriesLoaded" in code
    assert "_repo_url" in code
    assert "订阅失败：未能拉取到该源的文本" in code
    # 仍是只读展示：不调任何订阅写操作（除既有的 addRepo 订阅入口）。
    for forbidden in (
        "removeRepo(",
        "setRepoEnabled(",
        "confirmRepoTrust(",
        "rejectRepoTrust(",
    ):
        assert forbidden not in code, f"discovery dialog must not call {forbidden}"


def test_directory_direct_add_feedback_loop_h1():
    """HCI H1（ADR-425）：目录直加同款反馈闭环。

    目录行点后不再静默关对话框：行内转圈 → 成功变「已订阅」并经
    subscriptionAddedRequested 请页面发成功通知；失败行内恢复按钮 +
    行下红字 + 「重试」。
    """
    code = _code(_read(ADD_REPO_DIALOG))
    assert "property var _dirSubStates" in code
    assert "property var _dirSubErrors" in code
    assert "onRepoMaterializeFailed" in code
    assert "onRegistryFederatedEntriesLoaded" in code
    assert "（正在订阅…）" in code
    assert "（已订阅）" in code
    assert "重试" in code
    assert "BusyIndicator" in code
    # 目录行点击不再关闭对话框；订阅仍走既有 addRepo。
    assert "root.close()" not in code
    assert "root._subscribeDirRepo(modelData.url)" in code
    # URL 输入路径的原有语义保留：_awaitingAdd 守卫与失败重开。
    assert "root._awaitingAdd" in code
    assert "root.open()" in code


def test_page_wires_discovery_success_toast_h1():
    """HCI H1（ADR-425）：页面把发现页订阅成功接成 4 秒成功 toast。

    HCI H2（ADR-426）起该 toast 只在新订阅非 pending 时发；pending
    时改发信任引导 toast，分流见 _notifySubscriptionAdded（下则）。
    """
    code = _code(_read(PAGE))
    assert re.search(
        r"HubRegistryDiscoveryDialog \{\s+id: registryDiscoveryDialog\s+bridge: appBridge",
        code,
    )
    assert "onSubscriptionAddedRequested: function(url, name)" in code
    assert "正在拉取文本，稍后在开源文库列表里出现" in code
    assert "4000" in code


def test_page_wires_discovery_success_trust_toast_h2():
    """HCI H2（ADR-426）：发现页订阅成功经组件分流函数发通知。

    分流本体（pending 改发信任引导 toast）在 HubActivationHandler
    （见 test_qml_hub_activation_handler.py）；页面只做实例化与
    信号接线：两条订阅路径（发现页 / 目录直加）都调
    hubActivation.notifySubscriptionAdded。初版分流函数曾落在页面根，
    被页面瘦身门禁（根级具名函数清零 + 行数预算 650）抓出后迁入组件。
    """
    code = _code(_read(PAGE))
    assert re.search(
        r"HubRegistryDiscoveryDialog \{\s+id: registryDiscoveryDialog\s+bridge: appBridge",
        code,
    )
    assert 'root.statusMessage = qsTr("已订阅%1").arg(name)' in code
    assert "hubActivation.notifySubscriptionAdded(" in code
    assert 'qsTr("已订阅%1，正在拉取文本，稍后在开源文库列表里出现").arg(name)' in code
    assert "4000" in code


def test_page_instantiates_dialog_and_wires_discovery_signal():
    code = _code(_read(PAGE))
    assert re.search(
        r"HubRegistryDiscoveryDialog \{\s+id: registryDiscoveryDialog\s+bridge: appBridge",
        code,
    )
    assert "onDiscoveryRequested: registryDiscoveryDialog.open()" in code
