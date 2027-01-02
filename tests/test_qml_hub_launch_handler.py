"""载文中心启动编排组件化接口测试（Phase 4-part16）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的载文启动编排
（请求组装 / 分发 / 三路启动 / 切片参数判定）必须整体位于
HubLaunchHandler 内，页面只做实例化、输入供给与信号动作执行；
组件不得直引 appBridge / 面板实例 / Window（接口契约：启动输入
由调用方以属性供给，桥接调用由信号接线执行，见 ADR-072 至 086 惯例）。

注意：这只是接口契约测试，不能替代冒烟/真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubLaunchHandler.qml"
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
    assert COMPONENT.is_file(), "missing HubLaunchHandler.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubLaunchHandler 254\.0 HubLaunchHandler\.qml$",
        qmldir,
        re.MULTILINE,
    )


def test_component_owns_launch_functions():
    code = _code(_read(COMPONENT))
    for fn in (
        "function buildLaunchRequest()",
        "function startTypingFromRequest(request, rp)",
        "function startSegmentedSource(request, rp)",
        "function startFederatedEntry(request, rp)",
        "function startMaterializedText(request, rp)",
        "function _criteriaFor(rp)",
        "function launch(rp)",
        "function launchCustom(rp)",
    ):
        assert fn in code, f"missing {fn}"


def test_component_build_branches_and_errors():
    code = _code(_read(COMPONENT))
    # 来源与 launchKind 分发走 TextSourceBehaviors 能力矩阵。
    assert "SrcBehav.capabilities[root.currentSource]" in code
    assert "capability.launchKind" in code
    # 自定义 / 本地 / 练单 / 联邦四路请求字段。
    assert 'source: "custom"' in code
    assert "SrcBehav.articleId(root.selectedItem)" in code
    assert "SrcBehav.articleCharCount(root.selectedItem)" in code
    assert "SrcBehav.trainerId(root.selectedItem)" in code
    assert "SrcBehav.trainerEntryCount(root.selectedItem)" in code
    assert "entry.segment_size_hint || 1000" in code
    assert 'entry.content_mode || "inline"' in code
    # 失败分支一律发 launchError，不直接写页面 errorMessage。
    for message in (
        "请输入文本",
        "请选择一个项目",
        "文章缺少 ID",
        "词库缺少 ID",
        "条目缺少 authority 或 entry_id",
        "不支持的载文方式",
    ):
        assert f'root.launchError(qsTr("{message}"))' in code
    assert "errorMessage" not in code


def test_component_criteria_split_keeps_save_set_difference():
    code = _code(_read(COMPONENT))
    # ADR-696：取值走 pickDefined（0 不被吞）；save 原样保留
    # 值 + 开关（关达标不清零），set 受 criteriaOn 门控清零。
    assert "onFailAction: pick(s.on_fail_action, root.onFailAction)," in code
    assert "onFailAction: values.onFailAction," in code
    assert 'onFailAction: criteriaOn ? values.onFailAction : "none",' in code
    assert "conditionOn: criteriaOn," in code
    # set 独有 advanceMode / fullShuffle，save 没有。
    assert "advanceMode: pick(s.advance_mode, root.advanceMode)," in code
    assert "fullShuffle: pick(s.full_shuffle, root.fullShuffleChecked)," in code
    # rp 为空时才清待恢复进度（原 startTypingFromRequest 首步）。
    assert "if (!rp) root.clearPendingRestoreRequested()" in code


def test_component_launch_branches_keep_original_semantics():
    code = _code(_read(COMPONENT))
    # 分片源：历史恢复优先（见 test_segmented_source_restores_history_segment_size），
    # 钳制用重算后的总段数，全文覆盖不变。
    assert "index = Math.max(1, Math.min(index, totalSlices))" in code
    assert "if (fullText) { size = request.fullSize; index = 1 }" in code
    # 联邦分片：segmentSize 分片取 sliceSize、全文取 totalChars。
    assert (
        "segmentSize: root.sliceModeChecked ? root.sliceSize : request.totalChars,"
        in code
    )
    # 联邦 inline：sliceOpts 只在分片时构造，含恢复进度 JSON。
    assert "slice_size: root.sliceSize," in code
    assert (
        "start_slice: s.current_slice > 0 ? s.current_slice : root.startSlice," in code
    )
    assert 'restored_progress: rp ? JSON.stringify(rp) : ""' in code
    # 物化文本：全文取文本长度且 startSlice = 1；达标参数取
    # _criteriaFor 的 set 生效值（ADR-696：恢复值优先、关达标
    # 清零，不再直取面板值写进进度 metrics）。
    assert "if (fullText) { sliceSize = request.text.length; startSlice = 1 }" in code
    assert "onFailAction: criteria.set.onFailAction," in code
    assert "keyStrokeMin: criteria.set.keyStrokeMin," in code
    assert 'restoredJson: rp ? JSON.stringify(rp) : ""' in code
    # 发射顺序：切片参数 → 导航 → 启动信号（分片源与物化文本）。
    seg = code.index("function startSegmentedSource")
    assert (
        code.index("_emitSliceCriteria(rp)", seg)
        < code.index("root.navigateRequested()", seg)
        < code.index("root.segmentedLaunchRequested", seg)
    )


def test_segmented_source_restores_history_segment_size():
    """分片源恢复：rp 的 slice_size / current_slice 优先于面板值，
    总段数按恢复后的段大小重算（fork wllwwa 37d5d56 在 HubLaunchHandler 的重实现）。"""
    code = _code(_read(COMPONENT))
    start = code.index("function startSegmentedSource(request, rp)")
    end = code.index("function startFederatedEntry", start)
    body = code[start:end]
    assert "var s = rp || {}" in body
    assert "var size = s.slice_size > 0 ? s.slice_size : root.sliceSize" in body
    assert "var index = s.current_slice > 0 ? s.current_slice : root.startSlice" in body
    assert "Math.ceil(request.fullSize / size)" in body
    assert "Math.min(index, totalSlices)" in body


def test_component_does_not_touch_business_objects():
    code = _code(_read(COMPONENT))
    # bridge 只作空守卫，不调任何桥接方法。
    assert "root.bridge" in code
    for method in (
        "saveSliceMetricsPrefs",
        "setSliceCriteria",
        "queueTextSession",
        "loadFederatedEntrySegment",
        "loadFederatedInlineEntry",
        "loadFullText",
        "setupSliceMode",
        "clearPendingRestore",
    ):
        assert f"root.bridge.{method}" not in code
        assert f"bridge.{method}" not in code
    for forbidden in (
        "appBridge",
        "sliceSettingsPanel",
        "sliceCriteriaPanel",
        "textLoadPanel",
        "Window.window",
        "navigateToTyping",
        "federatedLoadTimeoutTimer",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_instances_and_wires_all_launch_signals():
    page = _read(PAGE)
    assert 'import "../hub"' in page
    assert "HubLaunchHandler {" in page
    assert "id: hubLaunchHandler" in page
    for binding in (
        "bridge: appBridge",
        "currentSource: root.currentSource",
        "selectedItem: root.selectedItem",
        "itemTitle: hubSelection.cardTitle()",
        "sliceModeChecked: root.sliceModeChecked",
        "customText: hubSourceStack.customContentText",
        "sliceSize: hubRightPanel.sliceSize",
        "startSlice: hubRightPanel.startSlice",
        "totalSlices: hubRightPanel.totalSlices",
        "conditionChecked: hubRightPanel.conditionChecked",
        "keyStrokeMin: hubRightPanel.keyStrokeMinValue",
        "fullShuffleChecked: hubRightPanel.fullShuffleChecked",
    ):
        assert binding in page, f"missing binding {binding}"
    for handler in (
        "onLaunchError:",
        "onClearPendingRestoreRequested:",
        "onSliceCriteriaRequested:",
        "onNavigateRequested:",
        "onFederatedLoadingRequested:",
        "onSegmentedLaunchRequested:",
        "onFederatedSegmentedLaunchRequested:",
        "onFederatedInlineLaunchRequested:",
        "onMaterializedLaunchRequested:",
    ):
        assert handler in page, f"missing handler {handler}"
    # 接线执行原桥接调用（页面仍是唯一调 bridge 的地方）。
    for call in (
        "appBridge.clearPendingRestore()",
        "appBridge.saveSliceMetricsPrefs(",
        "appBridge.setSliceCriteria(",
        "hubActivation.navigateToTyping()",
        "hubLoadDispatcher.restartFederatedTimeout()",
        "appBridge.queueTextSession({",
        "appBridge.loadFederatedEntrySegment(",
        "appBridge.loadFederatedInlineEntry(",
        "appBridge.loadFullText(",
        "appBridge.setupSliceMode(",
    ):
        assert call in page, f"missing wired call {call}"
    # 旧启动函数已不在页面，调用点全部走组件入口。
    for fn in (
        "function setupSliceCriteria",
        "function buildLaunchRequest",
        "function startTypingFromRequest",
        "function startSegmentedSource",
        "function startFederatedEntry",
        "function startMaterializedText",
        "function startCustomTyping",
        "function loadSelectedItem",
    ):
        assert fn not in page, f"residual {fn} in page"
    assert "hubLaunchHandler.launch()" in page
    assert "hubLaunchHandler.launchCustom(rp)" in page
    assert (
        "hubLaunchHandler.startTypingFromRequest(hubLaunchHandler.buildLaunchRequest(), settings)"
        in page
    )
