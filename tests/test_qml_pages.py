"""QML page Bridge API introspection tests."""

import re
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BRIDGE_PATH = PROJECT_ROOT / "src/backend/presentation/bridge.py"
QML_DIR = PROJECT_ROOT / "src/qml"

ALLOWLIST = {"objectName", "destroyed", "parent"}


def _parse_bridge_api():
    source = BRIDGE_PATH.read_text(encoding="utf-8")
    signals = set()
    slots = set()
    properties = set()
    lines = source.split("\n")
    for m in re.finditer(r"^\s+(\w+)\s*=\s*Signal\(", source, re.MULTILINE):
        signals.add(m.group(1))
    for i, line in enumerate(lines):
        if line.strip().startswith("@Slot"):
            for j in range(i + 1, min(i + 3, len(lines))):
                m = re.match(r"\s+def\s+(\w+)", lines[j])
                if m:
                    slots.add(m.group(1))
                    break
    for i, line in enumerate(lines):
        if line.strip().startswith("@Property"):
            for j in range(i + 1, min(i + 3, len(lines))):
                m = re.match(r"\s+def\s+(\w+)", lines[j])
                if m:
                    properties.add(m.group(1))
                    break
    return slots, properties, signals


BRIDGE_SLOTS, BRIDGE_PROPERTIES, BRIDGE_SIGNALS = _parse_bridge_api()


def _get_qml_refs(source):
    refs = set()
    # 兼容 QML 的 appBridge.xxx 与 JS 分派模块的 bridge.xxx 两种写法
    for m in re.finditer(r"(?:appBridge|bridge)\.(\w+)", source):
        refs.add(m.group(1))
    return refs


def test_main_window_includes_unified_text_load_hub():
    # Phase 4-part39：导航定义迁入 shell/MainNavigation，主壳只做
    # navigationItems: mainNavigation.items 绑定；载文入口断言随组件迁移。
    nav_qml = QML_DIR / "shell/MainNavigation.qml"
    source = nav_qml.read_text(encoding="utf-8")
    assert 'title: qsTr("载文")' in source
    assert 'page: Qt.resolvedUrl("../pages/TextLoadHubPage.qml")' in source
    main_qml = QML_DIR / "Main.qml"
    main_source = main_qml.read_text(encoding="utf-8")
    assert "navigationItems: mainNavigation.items" in main_source


def test_text_load_panel_does_not_read_local_preview_synchronously():
    """TextLoadPanel 已收敛为自定义 tab 的纯文本输入面板（hubMode 死分支删除）。

    本地文库预览由 hub「本地文库」tab 承担；面板不再触碰任何本地内容
    加载 API——既不同步读（getLocalTextContent），也不走异步请求
    （requestLocalTextContents）。
    """
    source = (QML_DIR / "typing/TextLoadPanel.qml").read_text(encoding="utf-8")
    assert "getLocalTextContent" not in source
    assert "requestLocalTextContents" not in source


def test_text_load_hub_uses_expected_bridge_contract():
    page_qml = QML_DIR / "pages/TextLoadHubPage.qml"
    qml_source = page_qml.read_text(encoding="utf-8")
    bridge_source = BRIDGE_PATH.read_text(encoding="utf-8")
    # 载文 trait 行为已下沉到 JS 分派模块，bridge 引用分布在 QML + JS 里
    js_behaviors = PROJECT_ROOT / "src/qml/helpers/TextSourceBehaviors.js"
    js_source = (
        js_behaviors.read_text(encoding="utf-8") if js_behaviors.exists() else ""
    )
    # Phase 4-part25：左栏面板迁入 HubSourceStack 后，列表 loading 与
    # 源级刷新动画状态经组件内 root.bridge 读取，桥接契约引用分布在
    # 页面 + JS + 该组件三处，refs 需一并计入组件源码。
    # Phase 4-part28：加载分派迁入 HubLoadDispatcher 后，来源健康状态
    # 同步经组件内 root.bridge 读取，refs 需一并计入该组件源码。
    hub_source_stack = QML_DIR / "hub/HubSourceStack.qml"
    hub_load_dispatcher = QML_DIR / "hub/HubLoadDispatcher.qml"
    source = (
        qml_source
        + js_source
        + hub_source_stack.read_text(encoding="utf-8")
        + hub_load_dispatcher.read_text(encoding="utf-8")
    )
    refs = _get_qml_refs(source)
    assert "property bool active: false" in qml_source
    # textListLoading/loadTextList/loadCatalog 已随 typetype-server 耦合移除
    # （ADR-013）；目录功能由联邦 loadFederatedEntries 承担
    assert "localArticleLoading" in refs and "localArticleLoading" in BRIDGE_PROPERTIES
    assert "trainerLoading" in refs and "trainerLoading" in BRIDGE_PROPERTIES
    assert "loadLocalArticles" in refs and "loadLocalArticles" in BRIDGE_SLOTS
    assert "loadTrainers" in refs and "loadTrainers" in BRIDGE_SLOTS
    # 分片入口由 queueTextSession 统一表达；旧的具体 slot 保留为兼容 API，
    # 但页面不再携带来源分支并直接调用它们。
    assert "queueTextSession" in refs and "queueTextSession" in BRIDGE_SLOTS
    assert "loadLocalArticleSegment" in BRIDGE_SLOTS
    assert "loadTrainerSegment" in BRIDGE_SLOTS
    # OTT 源仓库联邦聚合 Slot（hub 直接浏览/载入联邦条目）
    assert "loadFederatedEntries" in refs and "loadFederatedEntries" in BRIDGE_SLOTS
    assert (
        "loadFederatedEntrySegment" in refs
        and "loadFederatedEntrySegment" in BRIDGE_SLOTS
    )
    assert (
        "loadFederatedInlineEntry" in refs
        and "loadFederatedInlineEntry" in BRIDGE_SLOTS
    )
    assert '@Slot(str, str, str, str, "QVariantMap")' in bridge_source
    assert "sliceOptions" in bridge_source
    assert "sliceOpts" in qml_source
    # 总刷新（全部源强制换新）与源级刷新（该 authority 换新）都接在 hub；
    # 订阅源（repo）级刷新已随分组语义收敛到源级（refreshFederatedSource）
    assert "refreshFederatedAll" in refs and "refreshFederatedAll" in BRIDGE_SLOTS
    assert "refreshFederatedSource" in refs and "refreshFederatedSource" in BRIDGE_SLOTS
    assert "refreshingFederatedSource" in refs
    assert "refreshingFederatedSource" in BRIDGE_PROPERTIES
    assert "refreshingFederatedSources" in refs
    assert "refreshingFederatedSources" in BRIDGE_PROPERTIES
    assert "getFederatedSourceStatuses" in refs
    assert "getFederatedSourceStatuses" in BRIDGE_SLOTS
    assert "onFederatedSourceStatusChanged" in qml_source
    info_qml = QML_DIR / "components/SourceInfoDialog.qml"
    assert info_qml.exists()
    info_refs = _get_qml_refs(info_qml.read_text(encoding="utf-8"))
    assert "getFederatedSourceStatuses" in info_refs
    assert "getSourceRefreshOverrides" in info_refs
    assert "setSourceRefreshOverride" in info_refs
    # 晴发文 / AI 即时拉取入口纳入载文中心
    assert "loadRandomWenlaiText" in refs and "loadRandomWenlaiText" in BRIDGE_SLOTS
    assert "requestAiText" in refs and "requestAiText" in BRIDGE_SLOTS
    # 订阅管理收敛到源组头弹窗（RepoConfigDialog，独立管理页已取消）：
    # 添加订阅入口在 hub，启用/信任/删除在弹窗
    # Phase 4-part19：添加订阅 Dialog 本体已抽成 HubAddRepoDialog，
    # addRepo / previewRepoManifest 引用随之移到组件内，页面只留实例。
    assert "HubAddRepoDialog" in qml_source
    # Phase 4-part20：删除确认与重命名 Dialog 本体已抽成
    # HubDeleteArticleDialog / HubRenameArticleDialog，删除 / 重命名
    # 调用随之移到组件内，页面只留实例与打开入口。
    assert "HubDeleteArticleDialog" in qml_source
    assert "HubRenameArticleDialog" in qml_source
    delete_qml = QML_DIR / "hub/HubDeleteArticleDialog.qml"
    delete_refs = _get_qml_refs(delete_qml.read_text(encoding="utf-8"))
    assert "deleteLocalArticle" in delete_refs
    assert "deleteLocalArticle" in BRIDGE_SLOTS
    rename_qml = QML_DIR / "hub/HubRenameArticleDialog.qml"
    rename_refs = _get_qml_refs(rename_qml.read_text(encoding="utf-8"))
    assert "renameLocalArticle" in rename_refs
    assert "renameLocalArticle" in BRIDGE_SLOTS
    # Phase 4-part21：进度恢复对话框本体与恢复编排已抽成
    # HubProgressRestoreDialog，恢复调用随之移到组件内，页面只留
    # 实例、输入供给、信号接线与 openRestore 打开调用。
    assert "HubProgressRestoreDialog" in qml_source
    restore_qml = QML_DIR / "hub/HubProgressRestoreDialog.qml"
    restore_refs = _get_qml_refs(restore_qml.read_text(encoding="utf-8"))
    assert "applySliceProgressRestore" in restore_refs
    assert "applySliceProgressRestore" in BRIDGE_SLOTS
    assert "prepareSliceProgressRestore" in restore_refs
    assert "prepareSliceProgressRestore" in BRIDGE_SLOTS
    assert "getRestoredSliceSettings" in restore_refs
    assert "getRestoredSliceSettings" in BRIDGE_SLOTS
    dialog_qml = QML_DIR / "hub/HubAddRepoDialog.qml"
    dialog_refs = _get_qml_refs(dialog_qml.read_text(encoding="utf-8"))
    assert "addRepo" in dialog_refs and "addRepo" in BRIDGE_SLOTS
    assert "previewRepoManifest" in dialog_refs
    assert "previewRepoManifest" in BRIDGE_SLOTS
    config_qml = QML_DIR / "components/RepoConfigDialog.qml"
    config_refs = _get_qml_refs(config_qml.read_text(encoding="utf-8"))
    assert "removeRepo" in config_refs and "removeRepo" in BRIDGE_SLOTS
    assert "setRepoEnabled" in config_refs and "setRepoEnabled" in BRIDGE_SLOTS
    assert "confirmRepoTrust" in config_refs and "confirmRepoTrust" in BRIDGE_SLOTS
    assert "rejectRepoTrust" in config_refs and "rejectRepoTrust" in BRIDGE_SLOTS
    assert "getRepos" in config_refs and "getRepos" in BRIDGE_SLOTS
    # 「我的订阅」订阅级列表：无条目组的订阅（禁用/待信任/失败/空源）也可管理
    subs_qml = QML_DIR / "components/SubscriptionsDialog.qml"
    subs_refs = _get_qml_refs(subs_qml.read_text(encoding="utf-8"))
    assert "getRepos" in subs_refs and "refreshRepos" in subs_refs
    assert "setRepoEnabled" in subs_refs
    # Phase 4-part24：订阅管理三对话框已抽成 HubRepoDialogs，页面
    # 只留实例与信号接线，SubscriptionsDialog 本体位于组件内。
    assert "HubRepoDialogs" in qml_source
    repo_dialogs_qml = QML_DIR / "hub/HubRepoDialogs.qml"
    repo_dialogs_source = repo_dialogs_qml.read_text(encoding="utf-8")
    assert "SubscriptionsDialog" in repo_dialogs_source
    assert "SourceInfoDialog" in repo_dialogs_source
    assert "RepoConfigDialog" in repo_dialogs_source
    # Phase 4-part26：右栏整体已抽成 HubRightPanel，分片达标面板与
    # 信息卡本体位于组件内；
    # Phase 4-part42：右栏已随主布局整体迁入 HubMainLayout，页面
    # 只留主布局实例与信号接线，右栏本体位于主布局内。
    assert "HubMainLayout" in qml_source
    main_layout_qml = QML_DIR / "hub/HubMainLayout.qml"
    main_layout_source = main_layout_qml.read_text(encoding="utf-8")
    assert "HubRightPanel" in main_layout_source
    right_panel_qml = QML_DIR / "hub/HubRightPanel.qml"
    right_panel_source = right_panel_qml.read_text(encoding="utf-8")
    assert "SliceCriteriaPanel" in right_panel_source
    assert "TextInfoCard" in right_panel_source
    # Phase 4-part29：跟打页跳转已抽成 HubActivationHandler，页面
    # 只调组件函数，跳转本体位于组件内（以 hub/ 目录为基准拼 URL）。
    assert "hubActivation.navigateToTyping()" in qml_source
    activation_qml = QML_DIR / "hub/HubActivationHandler.qml"
    activation_source = activation_qml.read_text(encoding="utf-8")
    assert (
        'Window.window.navigationView.push(Qt.resolvedUrl("../pages/TypingPage.qml"))'
        in activation_source
    )
    assert (
        "Qt.callLater(function() {" in source or "Qt.callLater(function () {" in source
    )


def test_text_load_hub_routes_text_sources_through_slice_launcher():
    page_qml = QML_DIR / "pages/TextLoadHubPage.qml"
    source = page_qml.read_text(encoding="utf-8")
    js_behaviors = QML_DIR / "helpers/TextSourceBehaviors.js"
    js_source = js_behaviors.read_text(encoding="utf-8")
    component = QML_DIR / "hub/HubLaunchHandler.qml"
    component_source = component.read_text(encoding="utf-8")

    assert 'launchKind: "segmented_source"' in js_source
    assert 'launchKind: "materialized_text"' in js_source

    # Phase 4-part16：启动编排整体位于 HubLaunchHandler，页面只做
    # 实例化与信号接线，不再持有启动函数。
    assert "function buildLaunchRequest()" in component_source
    assert "function startTypingFromRequest(request, rp)" in component_source
    assert "function startMaterializedText(request, rp)" in component_source
    assert "function startSegmentedSource(request, rp)" in component_source
    assert "function startTypingFromRequest(buildLaunchRequest()" not in source
    assert "hubLaunchHandler.launch()" in source
    # ADR-725：分片开关只认真 bool，非 true 即全文。
    assert "var fullText = root.sliceModeChecked !== true" in component_source

    # 组件不直读面板的分片属性（输入由页面以属性供给）。
    assert "textLoadPanel.sliceModeChecked" not in component_source
    assert "textLoadPanel.sliceSize" not in component_source
    assert "textLoadPanel.startSlice" not in component_source


def test_typing_page_handles_local_article_segment_load_failure():
    page_qml = QML_DIR / "pages/TypingPage.qml"
    source = page_qml.read_text(encoding="utf-8")
    refs = _get_qml_refs(source)
    assert "localArticleSegmentLoadFailed" in BRIDGE_SIGNALS
    assert "textReadOnly" in refs and "textReadOnly" in BRIDGE_PROPERTIES
    assert "setLowerPaneFocused" in refs and "setLowerPaneFocused" in BRIDGE_SLOTS
    assert "handleTextLoadFailed" in refs and "handleTextLoadFailed" in BRIDGE_SLOTS
    assert "loadErrorMessage" in source
    assert "upperPane.text = message" not in source


def test_typing_page_locks_ai_stream_and_exposes_pause_state():
    source = (QML_DIR / "pages/TypingPage.qml").read_text(encoding="utf-8")
    assert "appBridge.aiTextLoading" in source
    # Phase 4-part41 起下 pane 启用改由主布局输入供给：页面以
    # lowerPaneEnabled 传入，布局内再以 enabled 转给 LowerPane。
    assert "lowerPaneEnabled: !(appBridge && appBridge.aiTextLoading)" in source
    assert "appBridge.typingPaused" in source


def test_typing_page_renders_ziti_hint_from_bridge():
    page_qml = QML_DIR / "pages/TypingPage.qml"
    source = page_qml.read_text(encoding="utf-8")
    refs = _get_qml_refs(source)
    assert "zitiEnabled" in refs and "zitiEnabled" in BRIDGE_PROPERTIES
    assert "getZitiHint" in refs and "getZitiHint" in BRIDGE_SLOTS
    # Phase 4-part2：字帖提示条已抽成 ZitiHintBar 组件（ADR-073），
    # 页面不再持有 zitiHintText 内部 id；改为断言组件实例绑定与组件内渲染。
    # Phase 4-part41 起字帖条迁入主布局：页面以布局输入供给，布局内
    # 再以原属性名转给 ZitiHintBar。
    assert "TypingMainLayout {" in source
    assert "zitiHintText: typingZitiHint.currentHint" in source
    assert "zitiSchemeText: appBridge ? appBridge.zitiCurrentScheme" in source
    layout = (QML_DIR / "typing/TypingMainLayout.qml").read_text(encoding="utf-8")
    assert "ZitiHintBar {" in layout
    assert "hintText: root.zitiHintText" in layout
    assert "schemeText: root.zitiSchemeText" in layout
    component = (QML_DIR / "typing/ZitiHintBar.qml").read_text(encoding="utf-8")
    assert "text: root.hintText" in component
    assert "text: root.schemeText" in component


def test_text_load_hub_clears_federated_busy_on_load_failure():
    """联邦载文失败时 federatedContentLoading（载入跟打 Busy）必须清零。

    2026-08-14 链路改造：联邦条目载文改为后端同步直发 textLoaded
    （镜像本地文库链路），不再经 textContentLoaded/_pendingFederatedContent
    间接回传；失败/成功统一在常驻联邦 Connections 里清 busy，避免
    规则源「一直显示加载动画」。
    Phase 4-part18：常驻联邦 Connections 已抽成 HubFederatedSync，
    处理器在组件内，接线（清 busy）在页面内；断言分两处查。
    """
    page_qml = QML_DIR / "pages/TextLoadHubPage.qml"
    source = page_qml.read_text(encoding="utf-8")
    component = (QML_DIR / "hub/HubFederatedSync.qml").read_text(encoding="utf-8")
    assert "textLoadFailed" in BRIDGE_SIGNALS
    assert "function onTextLoadFailed" in component
    assert "textLoaded" in BRIDGE_SIGNALS
    assert "function onTextLoaded" in component
    # 失败接线清除 busy（组件外需 root. 前缀）
    failed_at = source.index("onTextLoadFailedRequested:")
    failed_body = source[failed_at : source.index("\n        }", failed_at)]
    assert "root.federatedContentLoading = false" in failed_body
    # 成功接线（textLoaded 落地）同样清除 busy
    loaded_at = source.index("onTextLoadedRequested:")
    loaded_body = source[loaded_at : source.index("\n        }", loaded_at)]
    assert "root.federatedContentLoading = false" in loaded_body
    # 常驻联邦 Connections 不依赖 root.active（页面已被 push 到 TypingPage）
    assert "// ---- 联邦跨页面信号（不依赖 root.active" in source
    assert "enabled:" not in component


def test_settings_page_exposes_ziti_controls():
    # Phase 4-part34：字提示控件已迁入 settings/ZitiSection，
    # 页面只做实例化；桥接引用改由组件面断言（页面面由
    # test_qml_settings_ziti_section 覆盖实例化与无残留）。
    page_qml = QML_DIR / "pages/SettingsPage.qml"
    page_source = page_qml.read_text(encoding="utf-8")
    assert "ZitiSection {" in page_source
    component = QML_DIR / "settings/ZitiSection.qml"
    source = component.read_text(encoding="utf-8")
    refs = _get_qml_refs(source)
    assert "loadZitiSchemes" in refs and "loadZitiSchemes" in BRIDGE_SLOTS
    assert "loadZitiScheme" in refs and "loadZitiScheme" in BRIDGE_SLOTS
    assert "setZitiEnabled" in refs and "setZitiEnabled" in BRIDGE_SLOTS
    assert "zitiSchemesLoaded" in BRIDGE_SIGNALS


def test_all_appbridge_refs_are_valid_api():
    for qml_file in sorted(QML_DIR.rglob("*.qml")):
        source = qml_file.read_text(encoding="utf-8")
        refs = _get_qml_refs(source)
        if not refs:
            continue
        unknown = refs - BRIDGE_SLOTS - BRIDGE_PROPERTIES - ALLOWLIST
        assert not unknown, (
            f"{qml_file.relative_to(PROJECT_ROOT)}: "
            f"unknown appBridge references: {sorted(unknown)}"
        )
