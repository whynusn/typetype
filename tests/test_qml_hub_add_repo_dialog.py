"""载文中心添加订阅对话框组件化接口测试（Phase 4-part19）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的添加订阅 Dialog
本体（含订阅 Connections 三路）必须整体位于 HubAddRepoDialog 内，
页面只做实例化、桥接供给与信号动作执行；组件不得直写页面属性 /
直调页面函数（接口契约：对话框自身状态与桥接调用在组件内，页面级
副作用由信号接线执行，见 ADR-087 至 089 惯例）。

关键语义：目录直加不置 _awaitingAdd（URL 输入路径的守卫仍属输入框），
目录行自 HCI H1 起走自己的行内状态机（_dirSubStates）并经
subscriptionAddedRequested 发成功信号（见 ADR-425）；_awaitingAdd
守卫与失败重开（root.open()）仍在组件内；预览结果到达的信号先于
_error / _preview 回写发射，与原先置页面预览加载标志的顺序一致。
HCI H2（ADR-426）起成功信号带 (url, name)，页面据此查新订阅
trust_state，pending 时改发信任引导 toast；URL 输入路径的 name
为空，页面以 getRepos() 摘要的 name 回退。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubAddRepoDialog.qml"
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
    assert COMPONENT.is_file(), "missing HubAddRepoDialog.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubAddRepoDialog 254\.0 HubAddRepoDialog\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_is_dialog_with_own_state_and_bridge():
    code = _code(_read(COMPONENT))
    assert "Dialog {" in code
    assert "id: root" in code
    assert 'title: qsTr("添加订阅")' in code
    assert "standardButtons: Dialog.Ok | Dialog.Cancel" in code
    for prop in (
        'property string _error: ""',
        "property bool _awaitingAdd: false",
        'property string _awaitingUrl: ""',
        "property var _preview: null",
        "property var _directoryRepos: []",
        "property var bridge: null",
    ):
        assert prop in code, f"missing {prop}"
    assert "id: addRepoUrlField" in code
    # HCI H2：订阅 Connections 的 target 直接走 appBridge（离屏真机验证：
    # target: root.bridge 时预览/失败/变更信号均不到达对话框）。
    assert "target: appBridge" in code


def test_component_owns_all_three_subscription_handlers():
    code = _code(_read(COMPONENT))
    for fn in (
        "function onReposLoadFailed(message)",
        "function onReposChanged(repos)",
        "function onRepoManifestPreviewed(result)",
    ):
        assert fn in code, f"missing {fn}"
    # 失败重开是对话框自身行为，留在组件内；成功守卫仍在组件内。
    assert "root.open()" in code
    assert "if (!root._awaitingAdd) return" in code


def test_component_declares_three_signals_and_no_page_writes():
    code = _code(_read(COMPONENT))
    for signal in (
        "signal subscriptionAddedRequested(string url, string name)",
        "signal previewStartedRequested()",
        "signal previewFinishedRequested()",
    ):
        assert signal in code, f"missing {signal}"
    # 页面级副作用一律走信号：组件内不得出现页面属性与页面函数。
    assert "statusMessage" not in code
    assert "_notifySuccess" not in code
    assert "repoManifestPreviewLoading" not in code
    # 对话框本职的桥接调用走 bridge 属性（与 RepoConfigDialog 惯例一致）。
    assert "root.bridge.addRepo(" in code
    assert "root.bridge.previewRepoManifest(" in code
    # HCI H2：预览按钮给 objectName 验收锚点（离屏真机按文本点会误中
    # 主窗口同名「预览」节点，见 screenshots/h2/capture_h2.py）。
    assert 'objectName: "previewRepoButton"' in code


def test_component_preserves_directory_add_without_awaiting_flag():
    code = _code(_read(COMPONENT))
    # 目录 Repeater 直加（HCI H1，ADR-425）：走行内状态机
    # _subscribeDirRepo（转圈 → 已订阅 / 失败重试，不再静默关对话框），
    # 不置 _awaitingAdd（该守卫只属于 URL 输入路径）；成功经
    # _markDirSubscribed 发 subscriptionAddedRequested。
    repeater_at = code.index("model: root._directoryRepos")
    repeater_body = code[repeater_at:]
    assert "root._subscribeDirRepo(modelData.url)" in repeater_body
    assert "_awaitingAdd = true" not in repeater_body
    assert "root.close()" not in code
    # _awaitingAdd = true 全文件只出现一次（onAccepted 的 URL 输入路径）。
    assert code.count("_awaitingAdd = true") == 1
    assert "root._markDirSubscribed(" in code
    # 预览结果到达的信号先于 _error / _preview 回写（与原先置标志顺序一致）。
    previewed_at = code.index("function onRepoManifestPreviewed(result)")
    previewed_body = code[previewed_at:]
    assert previewed_body.index(
        "root.previewFinishedRequested()"
    ) < previewed_body.index("root._error = result.error")


def test_page_only_instantiates_and_wires_signals():
    page = _read(PAGE)
    assert "HubAddRepoDialog {" in page
    assert "id: addRepoDialog" in page
    assert "bridge: appBridge" in page
    for handler in (
        "onSubscriptionAddedRequested:",
        "onPreviewStartedRequested:",
        "onPreviewFinishedRequested:",
    ):
        assert handler in page, f"missing {handler}"
    # 成功接线写状态消息后走 H2 通知分流（pending 改发信任引导 toast，
    # 其余回落原 1.8 秒成功通知；分流本体在 HubActivationHandler，见
    # test_qml_hub_activation_handler.py）。
    sub_at = page.index("onSubscriptionAddedRequested:")
    sub_body = page[sub_at : page.index("\n        }", sub_at)]
    assert 'root.statusMessage = qsTr("订阅添加成功")' in sub_body
    assert "hubActivation.notifySubscriptionAdded(" in sub_body
    assert 'qsTr("订阅添加成功"), 1800' in sub_body
    assert "root.repoManifestPreviewLoading = true" in page
    assert "root.repoManifestPreviewLoading = false" in page
    # Dialog 本体与订阅处理器已不在页面；两处打开入口仍用原 id。
    # 独立 Dialog 块已不在页面（注意 HubAddRepoDialog 实例行本身以
    # "Dialog {" 结尾，故断言须带行首缩进，排除组件实例名干扰）。
    assert "    Dialog {\n        id: addRepoDialog" not in page
    for fn in (
        "function onReposLoadFailed(",
        "function onReposChanged(",
        "function onRepoManifestPreviewed(",
    ):
        assert fn not in page, f"residual {fn} in page"
    assert "onAddRepoRequested: addRepoDialog.open()" in page
    # Phase 4-part24：我的订阅 onAddRequested 接线已随三对话框迁入
    # HubRepoDialogs（组件内发 addRepoRequested，页面接线打开本对话框）。
    assert "onAddRequested: addRepoDialog.open()" not in page
    repo_dialogs = (REPO_ROOT / "src/qml/hub/HubRepoDialogs.qml").read_text(
        encoding="utf-8"
    )
    assert "onAddRequested: root.addRepoRequested()" in repo_dialogs


def test_success_signal_carries_url_and_name_h2():
    """HCI H2（ADR-426）：成功信号带 (url, name)，供页面查 trust_state。

    目录直加行经 _markDirSubscribed 发 (url, 目录 label)；URL 输入
    路径经 _awaitingUrl 发 (url, "")，name 由页面以摘要回退。
    """
    code = _code(_read(COMPONENT))
    assert "function _dirRepoName(url) {" in code
    assert "root.subscriptionAddedRequested(url, root._dirRepoName(url))" in code
    # URL 输入路径：onAccepted 记下地址，成功时带出，失败时清空。
    assert "root._awaitingUrl = u" in code
    assert "var u = root._awaitingUrl" in code
    assert 'root.subscriptionAddedRequested(u, "")' in code
    assert 'root._awaitingUrl = ""' in code
