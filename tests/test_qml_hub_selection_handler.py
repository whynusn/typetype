"""载文中心选择与展示子系统组件化接口测试（Phase 4-part27）。

无需 Qt 的静态接口交叉检查：TextLoadHubPage 的列表同步、
选择（含去重守卫）、信息卡展示、进度 key / 检查与继续上次进度
编排必须整体位于 HubSelectionHandler 内，页面只做信号接线
（Phase 4-part45 起无薄转发函数），组件不直写页面属性、
不直引对话框与启动编排。

关键语义（逐字保留原页面实现）：
- 选择查表只映射本地 / 练单器列表（其余来源不走本函数）；
- 越界置 selectedItem = null 并清零去重守卫，重复点击同一项
  直接返回不做任何赋值；
- 状态消息按 root.currentSource、新选中项与空预览内容算标题；
- 预览分支三条件（能力位、选中项、桥接）齐备才走预览，否则
  走进度检查；有 previewId 才发起预览，否则同样走进度检查；
- 展示与进度 key 直接调 TextSourceBehaviors 分派，cardId 恒
  返回 null；进度检查的桥接 / 选中项空守卫与 identifier 为空
  时 false 逐字保留；
- 继续上次进度：custom 文本为空时直接返回不发信号，未选中时
  报错，恢复信息缺失时走启动、有恢复信息时走恢复打开，动作
  一律经信号由页面接线执行。

注意：这只是接口契约测试，不能替代冒烟 / 真机验收；QML 真实加载
由 tests/ui_probe 冒烟覆盖。
"""

import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
HUB_DIR = REPO_ROOT / "src/qml/hub"
PAGE = REPO_ROOT / "src/qml/pages/TextLoadHubPage.qml"
COMPONENT = HUB_DIR / "HubSelectionHandler.qml"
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
    assert COMPONENT.is_file(), "missing HubSelectionHandler.qml"
    qmldir = _read(QMLDIR)
    assert "module hub" in qmldir
    assert re.search(
        r"^HubSelectionHandler 254\.0 HubSelectionHandler\.qml$",
        qmldir,
        re.MULTILINE,
    ), "missing qmldir registration for HubSelectionHandler"


def test_component_inputs_signals_and_dedup_guard():
    code = _code(_read(COMPONENT))
    for prop in (
        "property var bridge: null",
        'property string currentSource: ""',
        "property var selectedItem: null",
        'property string previewContent: ""',
        "property var localItems: []",
        "property var trainerItems: []",
        'property string customText: ""',
        'property string customSourceLabel: ""',
        "property int customTextLength: 0",
        "property var _lastSelectedRaw: null",
    ):
        assert prop in code, f"missing {prop}"
    for signal in (
        "signal continueError(string message)",
        "signal continueLaunchRequested()",
        "signal continueRestoreRequested(string source, string restoreId, string restoreTitle, var progressInfo)",
    ):
        assert signal in code, f"missing {signal}"


def test_component_selection_body():
    code = _code(_read(COMPONENT))
    assert "function selectListItem(source, originalIndex) {" in code
    assert 'if (propName === "localItems") items = root.localItems' in code
    assert 'else if (propName === "trainerItems") items = root.trainerItems' in code
    assert "if (originalIndex < 0 || originalIndex >= items.length) {" in code
    assert "return { applied: false, clearSelected: true }" in code
    assert "if (raw === root._lastSelectedRaw && source === root.currentSource)" in code
    assert "return { applied: false, dedup: true }" in code
    assert "root._lastSelectedRaw = raw" in code
    assert (
        'SrcBehav.cardTitle(root.currentSource, raw, "", root.customSourceLabel)'
        in code
    )
    assert (
        "SrcBehav.capabilities[source].needsContentPrefetch && raw && root.bridge"
        in code
    )
    assert "var pid = SrcBehav.previewId(source, raw)" in code
    assert "needsPreview: true, previewId: pid" in code
    assert 'needsPreview: false, previewId: ""' in code


def test_component_display_progress_and_continue_body():
    code = _code(_read(COMPONENT))
    assert "function syncToCurrentList(rawData) {" in code
    assert "SrcBehav.itemsListPropertyName(root.currentSource)" in code
    assert "SrcBehav.syncItems(root.currentSource, rawData)" in code
    assert "function cardTitle() {" in code
    assert "SrcBehav.cardTitle(root.currentSource, root.selectedItem," in code
    assert "function cardId() {" in code
    assert "return null" in code
    assert "SrcBehav.cardCharCount(root.currentSource, root.selectedItem," in code
    assert "SrcBehav.cardContent(root.currentSource, root.selectedItem," in code
    assert "function progressKey() {" in code
    assert "function progressIdentifier() {" in code
    assert "SrcBehav.progressKeyAndId(root.currentSource, root.selectedItem," in code
    assert "function checkProgress() {" in code
    assert "if (!root.bridge || !root.selectedItem) return false" in code
    assert "root.bridge.hasSliceProgress(" in code
    assert "root.bridge.getProgressKey(progressKey(), id)" in code
    assert "function continueLastProgress() {" in code
    assert 'root.bridge.getProgressKey("custom_text", text)' in code
    assert "root.bridge.getSliceProgressInfo(" in code
    assert 'root.continueError(qsTr("请先选择一个项目"))' in code
    assert "root.continueLaunchRequested()" in code
    assert "root.continueRestoreRequested(" in code


def test_component_has_no_page_refs():
    code = _code(_read(COMPONENT))
    # 选择与进度动作一律经返回值 / 信号回页面，组件内不直引。
    for forbidden in (
        "appBridge",
        "hubSourceStack",
        "hubLaunchHandler",
        "hubRightPanel",
        "progressRestoreDialog",
        "deleteArticleDialog",
        "renameArticleDialog",
        "addRepoDialog",
        "hubRepoDialogs",
        "navigateToTyping",
        "loadCurrentSource",
        "selectedItem =",
        "previewContent =",
        "errorMessage =",
        "hasProgress =",
    ):
        assert forbidden not in code, f"component references {forbidden}"


def test_page_only_instantiates_delegates_and_wires():
    page = _code(_read(PAGE))
    assert page.count("HubSelectionHandler {") == 1
    assert "id: hubSelection" in page
    for binding in (
        "bridge: appBridge",
        "currentSource: root.currentSource",
        "selectedItem: root.selectedItem",
        "previewContent: root.previewContent",
        "localItems: root.localItems",
        "trainerItems: root.trainerItems",
        "customText: hubSourceStack.customContentText",
        "customSourceLabel: hubSourceStack.customSelectedSourceLabel",
        "customTextLength: hubSourceStack.customContentLength",
    ):
        assert binding in page, f"missing binding {binding}"
    assert (
        'onContinueError: function(message) { root.errorMessage = typeof message === "string" ? message : root.errorMessage }'
        in page
    )
    assert "onContinueLaunchRequested: hubLaunchHandler.launch()" in page
    # ADR-725：校验先于打开（真字符串 + 普通对象）。
    assert (
        "onContinueRestoreRequested: function(source, restoreId, restoreTitle, progressInfo) {"
        in page
    )
    assert "root._shape.isPlainObject(progressInfo)) return" in page
    assert (
        "progressRestoreDialog.openRestore(source, restoreId, restoreTitle, progressInfo)"
        in page
    )
    # Phase 4-part45 起页面不再持有薄转发函数：选择走信号入口，
    # 展示与进度 key 由绑定点直调组件方法，同步与进度检查由接线
    # 直调组件方法并赋值。
    assert "hubSelection.applySelection(" in page
    assert "onSelectionApplied:" in page
    assert "root.statusMessage = statusMessage" in page
    assert "SrcBehav.startPreview(appBridge, source, previewId)" in page
    # HCI H4 前置修复（ADR-428）：onSelectionApplied 写在
    # HubSelectionHandler 实例块内，裸名 selectedItem / previewContent
    # 会命中组件自身的同名属性——赋值只改组件属性并打断其绑定，
    # 页面的 selectedItem 永远是 null，本地/练单器点选后「载入跟打」
    # 永灰（Phase 4-part45 引入，2026-10-31）。页面赋值一律写
    # root. 限定；裸名赋值按行断言不得出现（子串断言会误伤
    # root.selectedItem，故按整行比对）。
    assert "onSelectionCleared: root.selectedItem = null" in page
    assert "root.selectedItem = selected" in page
    assert 'root.previewContent = ""' in page
    page_lines = [line.strip() for line in page.splitlines()]
    assert "selectedItem = selected" not in page_lines
    assert 'previewContent = ""' not in page_lines
    assert "selectedItem = null" not in page_lines
    for delegation in (
        "hubSelection.syncToCurrentList(",
        "hubSelection.cardTitle()",
        "hubSelection.cardId()",
        "hubSelection.cardCharCount()",
        "hubSelection.cardContent()",
        "hubSelection.progressKey()",
        "hasProgress = hubSelection.checkProgress()",
        "hubSelection.continueLastProgress()",
    ):
        assert delegation in page, f"missing delegation {delegation}"
    # 页面具名函数清零：不再有 selectListItem / checkProgress /
    # itemDisplay* / progressKeyType / continueLastProgress 转发函数。
    for fn in (
        "function selectListItem(",
        "function checkProgress(",
        "function itemDisplayTitle(",
        "function itemDisplayId(",
        "function itemDisplayCharCount(",
        "function itemDisplayContent(",
        "function progressKeyType(",
        "function progressIdentifier(",
        "function continueLastProgress(",
        "function _syncToCurrentList(",
    ):
        assert fn not in page, f"page still defines {fn}"
    # 选择本体已迁出页面：去重守卫、标题 / 进度分派、预览发起的
    # 原体调用与继续进度的报错文案均不在页面代码体中。
    for residual in (
        "_lastSelectedRaw",
        "SrcBehav.cardTitle(currentSource, selectedItem",
        "SrcBehav.progressKeyAndId",
        "SrcBehav.previewId",
        'qsTr("请先选择一个项目")',
    ):
        assert residual not in page, f"page still contains {residual}"


def test_component_apply_selection_signals():
    """Phase 4-part45：applySelection 信号入口契约。

    selectListItem 返回值契约不变；applySelection 包住它改以信号
    回页面：选中发 selectionApplied（透传点击来源 source，供页面
    预览分支原样调 SrcBehav.startPreview），越界发 selectionCleared，
    去重不发信号。组件内不写页面属性。
    """
    code = _code(_read(COMPONENT))
    assert (
        "signal selectionApplied(string source, var selected, string statusMessage, bool needsPreview, string previewId)"
        in code
    )
    assert "signal selectionCleared()" in code
    assert "function applySelection(source, originalIndex) {" in code
    assert "var result = selectListItem(source, originalIndex)" in code
    assert "if (result.clearSelected) { root.selectionCleared(); return }" in code
    assert "if (!result.applied) return" in code
    assert (
        "root.selectionApplied(source, result.selected, result.statusMessage," in code
    )
    assert "result.needsPreview, result.previewId)" in code
    # 信号入口不直接写页面属性、不调页面函数。
    body = code[code.index("function applySelection(source, originalIndex) {") :]
    body = body[: body.index("function cardTitle()")]
    for forbidden in (
        "selectedItem =",
        "previewContent =",
        "statusMessage =",
        "hasProgress =",
    ):
        assert forbidden not in body, f"applySelection writes {forbidden}"
