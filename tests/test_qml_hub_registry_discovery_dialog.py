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
    # 发现不是信任：页内不再靠长句说明（ADR-438 A1 删“注册表只做发现，
    # 不做信任”），改由布局表达——签名状态行置顶加视觉权重（见
    # test_qml_no_labels_pass1_inventory 的 A1/A2 断言），订阅仍走
    # manifest 验签 + TOFU + 显式确认；展示签名状态与推荐数。
    assert "只做发现" not in code
    assert "signed-valid" in code and "unsigned" in code
    assert "推荐" in code
    # D3-part2：推荐人明细与无效推荐提示（只读展示，不新增写操作）。
    assert "modelData.endorsed_by" in code
    assert "modelData.endorsements_invalid" in code
    assert "由 %1 推荐" in code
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
    # 点订阅不再静默关闭对话框。HCI H9（ADR-433）：root.close() 只允许出现
    # 在 Esc 处理器里（用户主动按键关窗），订阅路径仍不得关窗。
    assert code.count("root.close()") == 1
    assert code.index("root.close()") > code.index("Keys.onEscapePressed")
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
    # 目录行点击不再关闭对话框；订阅仍走既有 addRepo。HCI H9（ADR-433）：
    # root.close() 只允许出现在 Esc 处理器里（用户主动按键关窗）。
    assert code.count("root.close()") == 1
    assert code.index("root.close()") > code.index("Keys.onEscapePressed")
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


def test_discovery_findable_h5():
    """HCI H5（ADR-429）：发现页可找——搜索 + tag 筛选 + 推荐排序 +
    「已订阅」态，Repeater 换 ListView。

    过滤与排序只在展示层做（_visibleHubs 派生自 _hubs），不动后端
    list_hubs 口径；「已订阅」态取自 bridge.getRepos() 的 URL 集合
    （与 runtime_config.add_source_repo 的去重口径一致：同 URL 即
    已订阅），按钮变禁用态「已订阅 ✓」，不再静默重订。
    """
    code = _code(_read(COMPONENT))
    # 搜索：名字/标签/维护者 + 200ms 去抖 + 清除按钮。
    # ADR-438（R4 第二遍，A4）：搜索框 placeholder 删了，搜索框在
    # 筛选行首位、上下文自明；搜索功能与去抖不动。
    assert "discoverySearchField" in code
    assert "搜索名字、标签或维护者…" not in code
    assert "placeholderText" not in code
    assert "searchDebounce" in code and "interval: 200" in code
    assert "discoverySearchClearButton" in code
    # tag 筛选 + 排序 + 计数。
    assert "discoveryTagFilter" in code
    assert "全部标签" in code
    assert "discoverySortCombo" in code
    assert "推荐最多" in code
    assert "共 %1 个 Hub" in code
    assert "共 %1 个 Hub（全部 %2 个）" in code
    # 过滤/排序/已订阅态的函数与状态。
    for fragment in (
        "property string _searchText",
        "property string _tagFilter",
        "property string _sortMode",
        "property var _subscribedUrls",
        "property var _visibleHubs",
        "_computeVisibleHubs",
        "_matchesSearch",
        "_compareHubs",
        "_allTags",
        "_rebuildTagModel",
        "_refreshSubscribed",
        "_isSubscribed",
        "_clearFilters",
        "root.bridge.getRepos()",
    ):
        assert fragment in code, f"missing {fragment}"
    # 默认背书最多在前；字符串比较用码点序（不依赖 localeCompare）。
    assert '"endorsements"' in code
    assert "localeCompare" not in code
    # 无匹配态 + 清除筛选回头路。
    # ADR-438（R4 第二遍，A8）：解释句删了，「清除筛选」按钮本身就是
    # 回头路；无匹配态由列表为空 + 该按钮表达。
    assert "没有找到符合条件的 Hub" not in code
    assert "discoveryClearFiltersButton" in code
    assert "清除筛选" in code
    # Repeater 换 ListView（H-17）：只实例化可见行；模型走 _visibleHubs。
    assert "Repeater" not in code
    assert 'objectName: "discoveryHubList"' in code
    assert "model: root._visibleHubs" in code
    assert "width: ListView.view.width" in code
    # 已订阅态：按钮文案与禁用都以 _isSubscribed 为准（含本轮刚订成与
    # 打开前已订两种来源）；_subState 的 "subscribed" 分支不再单列。
    assert "root._isSubscribed(modelData.manifest_url)" in code
    assert '_subState(modelData.manifest_url) !== "subscribed"' not in code
    # 仍是只读展示：不调任何订阅写操作（除既有的 addRepo 订阅入口）；
    # 排序只在展示层，后端 list_hubs 不动（本文件不引用它）。
    for forbidden in (
        "removeRepo(",
        "setRepoEnabled(",
        "confirmRepoTrust(",
        "rejectRepoTrust(",
        "list_hubs",
    ):
        assert forbidden not in code, f"discovery dialog must not use {forbidden}"


def test_page_instantiates_dialog_and_wires_discovery_signal():
    code = _code(_read(PAGE))
    assert re.search(
        r"HubRegistryDiscoveryDialog \{\s+id: registryDiscoveryDialog\s+bridge: appBridge",
        code,
    )
    assert "onDiscoveryRequested: registryDiscoveryDialog.open()" in code
