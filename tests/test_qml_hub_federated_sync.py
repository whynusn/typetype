"""载文中心常驻联邦接线组件化接口测试（Phase 4-part18）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的第二组 AppBridge
Connections（不依赖 root.active 的常驻联邦接线，7 个处理器；
ADR-456 删 H3 后联邦条目加载状态变化一路不再转发）必须
整体位于 HubFederatedSync 内，页面只做实例化、输入供给与信号动作
执行；组件不得直写页面属性 / 直调桥接方法 / 碰超时定时器与面板
（接口契约：转发在组件内，动作由信号接线执行，见 ADR-088 惯例）。

关键语义：本组绝不能有 enabled 开关——联邦条目载文后 hub 可能已
被 push 到 TypingPage，root.active 为 false，若加开关，textLoaded
落地信号会被守卫丢弃，载入跟打按钮的 busy 状态无法清除。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubFederatedSync.qml"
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
    assert COMPONENT.is_file(), "missing HubFederatedSync.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubFederatedSync 254\.0 HubFederatedSync\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_owns_all_seven_handlers_and_has_no_enabled_gate():
    code = _code(_read(COMPONENT))
    for fn in (
        "function onTextLoaded(text, textId, sourceLabel)",
        "function onTextLoadFailed(message)",
        "function onWenlaiLoadFailed(message)",
        "function onAiTextFailed(message)",
        "function onRegistryFederatedEntriesLoadFailed(message)",
        "function onFederatedSourceStatusChanged(authority, status)",
        "function onRegistryFederatedEntriesLoaded(entries)",
    ):
        assert fn in code, f"missing {fn}"
    # ADR-456（R2，H3）：联邦条目加载状态变化一路已整体移除（其唯一
    # 消费就是 H3 的状态写入），不得再出现。
    assert "onRegistryFederatedEntriesLoadingChanged" not in code
    assert "federatedEntriesLoadingChangedRequested" not in code
    # 常驻接线：Connections 不带 enabled 开关（与 HubBridgeSync 的
    # enabled: root.active 形成对照，绝不能把 active 守卫抄过来）。
    assert "target: root.bridge" in code
    assert "enabled:" not in code
    assert "root.active" not in code


def test_component_declares_seven_signals():
    code = _code(_read(COMPONENT))
    for signal in (
        "signal textLoadedRequested()",
        "signal textLoadFailedRequested(string message)",
        "signal wenlaiLoadFailedRequested(string message)",
        "signal aiTextFailedRequested(string message)",
        "signal federatedEntriesLoadFailedRequested(string message)",
        "signal federatedSourceStatusChangedRequested(string authority, var status)",
        "signal federatedEntriesLoadedRequested(var entries)",
    ):
        assert signal in code, f"missing {signal}"


def test_component_forwards_without_touching_page_or_bridge_methods():
    code = _code(_read(COMPONENT))
    # bridge 只作 Connections target，不调任何桥接方法。
    assert "root.bridge" in code
    for method in ("federatedEntriesLoading", "loadLocalArticles"):
        assert f"root.bridge.{method}" not in code
        assert f"bridge.{method}" not in code
    for forbidden in (
        "appBridge",
        "federatedLoadTimeoutTimer",
        "wenlaiPanel",
        "aiPanel",
        "errorMessage",
        "statusMessage",
        "root.federatedEntries =",
        "reposEntriesError",
        "federatedSourceStatuses",
        "federatedContentLoading",
        "_syncToCurrentList",
        "checkProgress",
    ):
        assert forbidden not in code, f"component references {forbidden}"
    # 每个处理器只转发一路信号，不做页面动作。
    assert code.count("root.textLoadedRequested();") == 1
    assert code.count("root.textLoadFailedRequested(message);") == 1
    assert code.count("root.wenlaiLoadFailedRequested(message);") == 1
    assert code.count("root.aiTextFailedRequested(message);") == 1
    assert code.count("root.federatedEntriesLoadFailedRequested(message);") == 1
    assert (
        code.count("root.federatedSourceStatusChangedRequested(authority, status);")
        == 1
    )
    assert code.count("root.federatedEntriesLoadedRequested(entries);") == 1


def test_page_instances_and_wires_all_federated_sync_signals():
    page = _read(PAGE)
    assert 'import "../hub"' in page
    assert "HubFederatedSync {" in page
    assert "id: hubFederatedSync" in page
    assert "bridge: appBridge" in page
    for handler in (
        "onTextLoadedRequested:",
        "onTextLoadFailedRequested:",
        "onWenlaiLoadFailedRequested:",
        "onAiTextFailedRequested:",
        "onFederatedEntriesLoadFailedRequested:",
        "onFederatedSourceStatusChangedRequested:",
        "onFederatedEntriesLoadedRequested:",
    ):
        assert handler in page, f"missing handler {handler}"
    # ADR-456（R2，H3）：联邦条目加载状态变化接线已随信号一路移除。
    assert "onFederatedEntriesLoadingChangedRequested:" not in page
    # 接线执行原处理器体（页面仍是唯一停定时器 / 经组件方法写即时源错误 /
    # 写属性的地方；左栏面板已迁入 HubSourceStack，面板 id 不再对外可见）。
    for action in (
        "hubLoadDispatcher.stopFederatedTimeout()",
        "root.federatedContentLoading = false",
        "hubSourceStack.setWenlaiError(message)",
        "hubSourceStack.setAiError(message)",
        "root.reposEntriesError = message",
        "root.federatedEntries = entries || []",
        'SrcBehav.syncItems("repos", root.federatedEntries)',
        'qsTr("这次没刷到新内容，正在显示上次缓存的旧内容：%1").arg(authority)',
    ):
        assert action in page, f"missing wired action {action}"
    # 第二组处理器已不在页面（addRepoDialog 内的订阅 Connections
    # 不属于本组，其处理器名不在此列，不受影响）。
    for fn in (
        "function onTextLoaded(",
        "function onTextLoadFailed(",
        "function onRegistryFederatedEntriesLoadingChanged(",
        "function onWenlaiLoadFailed(",
        "function onAiTextFailed(",
        "function onRegistryFederatedEntriesLoadFailed(",
        "function onFederatedSourceStatusChanged(",
        "function onRegistryFederatedEntriesLoaded(",
    ):
        assert fn not in page, f"residual {fn} in page"
