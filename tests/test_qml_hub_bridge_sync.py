"""载文中心桥接同步接线组件化接口测试（Phase 4-part17）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的第一组 AppBridge
Connections（以 root.active 为开关的本地/练单器同步接线，12 个
处理器）必须整体位于 HubBridgeSync 内，页面只做实例化、输入供给
与信号动作执行；组件不得直写页面属性 / 直调桥接方法（接口契约：
守卫与标题回退在组件内，动作由信号接线执行，见 ADR-072 至 087 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubBridgeSync.qml"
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
    assert COMPONENT.is_file(), "missing HubBridgeSync.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubBridgeSync 254\.0 HubBridgeSync\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_owns_all_twelve_handlers():
    code = _code(_read(COMPONENT))
    for fn in (
        "function onLocalArticlesLoaded(articles)",
        "function onLocalArticlesLoadFailed(message)",
        "function onTrainersLoaded(trainers)",
        "function onTrainersLoadFailed(message)",
        "function onLocalArticleSegmentLoaded(segment)",
        "function onLocalArticleSegmentLoadFailed(message)",
        "function onLocalArticlePreviewLoaded(content)",
        "function onTrainerPreviewLoaded(content)",
        "function onLocalArticleDeleted(success, message)",
        "function onLocalArticleRenamed(success, message)",
        "function onTrainerSegmentLoaded(segment)",
        "function onTrainerSegmentLoadFailed(message)",
    ):
        assert fn in code, f"missing {fn}"


def test_component_keeps_active_and_source_guards():
    code = _code(_read(COMPONENT))
    # Connections 以 active 为开关（与原块 enabled: root.active 等价）。
    assert "target: root.bridge" in code
    assert "enabled: root.active" in code
    # 列表/预览类处理器各守各的来源，不可合并。
    assert 'if (root.active && root.currentSource === "local")' in code
    assert 'if (root.active && root.currentSource === "trainer")' in code
    assert 'if (!root.active || root.currentSource !== "local") return;' in code
    assert 'if (!root.active || root.currentSource !== "trainer") return;' in code
    # 段/删除/重命名类处理器只守卫 active（原体无来源守卫）。
    assert (
        "function onLocalArticleSegmentLoaded(segment) {\n            if (root.active) {"
        in code
    )


def test_component_declares_eight_signals():
    code = _code(_read(COMPONENT))
    for signal in (
        "signal localArticlesLoadedRequested(var articles)",
        "signal localArticlesFailedRequested(string message)",
        "signal trainersLoadedRequested(var trainers)",
        "signal trainersFailedRequested(string message)",
        "signal segmentLoadedRequested(string title)",
        "signal segmentFailedRequested(string message)",
        "signal previewLoadedRequested(string content)",
        "signal localArticleMutationRequested(bool success, string message)",
    ):
        assert signal in code, f"missing {signal}"


def test_component_does_not_touch_page_or_bridge_methods():
    code = _code(_read(COMPONENT))
    # bridge 只作 Connections target，不调任何桥接方法。
    assert "root.bridge" in code
    for method in ("loadLocalArticles", "loadLocalArticle"):
        assert f"root.bridge.{method}" not in code
        assert f"bridge.{method}" not in code
    for forbidden in (
        "appBridge",
        "errorMessage",
        "statusMessage",
        "previewContent",
        "trainerItems",
        "localListError",
        "trainerListError",
        "_syncToCurrentList",
        "checkProgress",
        "wenlaiPanel",
        "aiPanel",
        "federatedLoadTimeoutTimer",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_component_resolves_titles_and_normalizes_preview():
    code = _code(_read(COMPONENT))
    # 段标题回退：本地段用 articleTitle，练单器段用 trainerTitle。
    assert "SrcBehav.articleTitle(root.selectedItem)" in code
    assert "SrcBehav.trainerTitle(root.selectedItem)" in code
    assert "segment && segment.title ? segment.title : " in code
    # 预览 content 在组件内做 || "" 归一化。
    assert 'root.previewLoadedRequested(content || "");' in code
    # 删除与重命名、本地段与练单器段的成功/失败各合并为一路信号。
    assert code.count("root.localArticleMutationRequested(success, message);") == 2
    assert code.count("root.segmentLoadedRequested(title);") == 2
    assert code.count("root.segmentFailedRequested(message);") == 2


def test_page_instances_and_wires_all_bridge_sync_signals():
    page = _read(PAGE)
    assert 'import "../hub"' in page
    assert "HubBridgeSync {" in page
    assert "id: hubBridgeSync" in page
    for binding in (
        "bridge: appBridge",
        "active: root.active",
        "currentSource: root.currentSource",
        "selectedItem: root.selectedItem",
    ):
        assert binding in page, f"missing binding {binding}"
    for handler in (
        "onLocalArticlesLoadedRequested:",
        "onLocalArticlesFailedRequested:",
        "onTrainersLoadedRequested:",
        "onTrainersFailedRequested:",
        "onSegmentLoadedRequested:",
        "onSegmentFailedRequested:",
        "onPreviewLoadedRequested:",
        "onLocalArticleMutationRequested:",
    ):
        assert handler in page, f"missing handler {handler}"
    # 接线执行原处理器体（页面仍是唯一写属性 / 调桥接的地方）。
    for action in (
        "hubSelection.syncToCurrentList(articles)",
        "hubSelection.syncToCurrentList(trainers)",
        "root.localListError = message",
        "root.trainerItems = []",
        'root.statusMessage = qsTr("已载入：%1").arg(title)',
        "root.previewContent = content",
        "root.hasProgress = hubSelection.checkProgress()",
        "appBridge.loadLocalArticles()",
    ):
        assert action in page, f"missing wired action {action}"
    # 第一组处理器已不在页面（常驻联邦 Connections 与订阅弹窗
    # Connections 不属于本组，其处理器名不在此列，不受影响）。
    for fn in (
        "function onLocalArticlesLoaded(",
        "function onLocalArticlesLoadFailed(",
        "function onTrainersLoaded(",
        "function onTrainersLoadFailed(",
        "function onLocalArticleSegmentLoaded(",
        "function onLocalArticleSegmentLoadFailed(",
        "function onLocalArticlePreviewLoaded(",
        "function onTrainerPreviewLoaded(",
        "function onLocalArticleDeleted(",
        "function onLocalArticleRenamed(",
        "function onTrainerSegmentLoaded(",
        "function onTrainerSegmentLoadFailed(",
    ):
        assert fn not in page, f"residual {fn} in page"
