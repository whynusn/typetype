import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI
import "../typing"
import "../hub"
import "../components"
import "../helpers/TextSourceBehaviors.js" as SrcBehav

/**
 * 统一载文中心。
 *
 * 将本地文库、开源文库、练单器、晴发文、AI 推荐、自定义 6 种来源收敛到单一页面。
 * 顶部为 RinUI Segmented 来源切换，左侧为对应列表/输入，右侧为统一的预览 + 切片设置 + 操作按钮。
 * 开源文库按订阅源分组展示联邦聚合条目（RepoEntriesPanel，组头可管理该源），
 * 不再有独立订阅管理子页面（源配置经组头弹窗 RepoConfigDialog 完成）。
 */
FluentPage {
    id: root
    title: qsTr("载文")
    horizontalPadding: 20
    wrapperWidth: 1200

    property bool active: false
    property string initialSource: ""
    property string currentSource: initialSource || "local"

    // ---- 主布局内对象转发（见 HubMainLayout.qml，Phase 4-part42）----
    // 顶部切换、左栏来源栈与右栏面板整体迁入主布局组件后，布局内
    // 对象的 id 不再对外可见；页面以同名别名承接，页面其余接线
    // （选择与展示、启动编排、偏好加载、就绪判定、联邦接线、
    // 恢复对话框）仍以原名直引，接线代码逐字不变。
    property alias hubSourceStack: hubMainLayout.hubSourceStack
    property alias hubRightPanel: hubMainLayout.hubRightPanel

    // ---- 来源定义（见 HubSourceSwitcher.qml，Phase 4-part30）----
    // 六来源键的唯一定义已随顶部切换整体迁入主布局组件；页面只以
    // hubMainLayout.sourceKeys 派生 currentSourceIndex（HubSourceStack
    // 的输入），不再重复持有来源定义。
    readonly property int currentSourceIndex: hubMainLayout.sourceKeys.indexOf(currentSource)
    // 有右侧预览/切片面板的来源；晴发文/AI 为全宽全出血布局
    readonly property bool isListSource: ["local", "repos", "trainer", "custom"].indexOf(currentSource) >= 0

    // ADR-725：直达面形状校验单点——var params 只认普通对象、
    // bool 只认真 bool、来源键白名单、authority 拒原型键、
    // 计数有限+区间；校验一律在写状态/派发 bridge 之前，
    // 失败不写状态。页面根不挂具名函数（Phase 4-part46 约定），
    // 守卫收在只读对象属性里。
    readonly property var _shape: ({
        isArrayValue: function(value) {
            // 桥接 list 进 QML 是 V4Sequence 不是 JS Array，
            // Array.isArray 单判会误杀合法回包，两者都认。
            return Array.isArray(value)
                || Object.prototype.toString.call(value)
                    === "[object V4Sequence]";
        },
        isPlainObject: function(value) {
            return typeof value === "object" && value !== null
                && !this.isArrayValue(value);
        },
        isSourceKey: function(key) {
            return ["local", "repos", "trainer", "custom", "wenlai", "ai"]
                .indexOf(key) >= 0;
        },
        isSafeAuthority: function(value) {
            return typeof value === "string" && value.length > 0
                && value !== "__proto__" && value !== "constructor"
                && value !== "prototype";
        },
        validCount: function(value, minValue, maxValue) {
            return typeof value === "number" && isFinite(value)
                && value >= minValue && value <= maxValue;
        },
        validCriteria: function(c) {
            return this.isPlainObject(c)
                && this.validCount(c.keyStrokeMin, 0, 999)
                && this.validCount(c.speedMin, 0, 999)
                && this.validCount(c.accuracyMin, 0, 100)
                && this.validCount(c.passCountMin, 1, 9999)
                && (c.onFailAction === "retype"
                    || c.onFailAction === "shuffle"
                    || c.onFailAction === "none")
                && typeof c.autoDecreaseEnabled === "boolean"
                && this.validCount(c.keyStrokeDecrease, 0, 100)
                && this.validCount(c.speedDecrease, 0, 999)
                && this.validCount(c.accuracyDecrease, 0, 100);
        }
    })

    // ---- 响应式断点 ----
    readonly property bool wideMode: width >= 760

    // ---- 列表数据 ----
    property var localItems: []
    property var trainerItems: []

    // ---- 当前选中项 ----
    property var selectedItem: null
    property string previewContent: ""
    property string statusMessage: ""
    property string errorMessage: ""
    property bool sliceModeChecked: true
    property bool hasProgress: false
    property var federatedEntries: []    // 联邦聚合的条目（所有 repo 的条目）
    property string reposEntriesError: ""  // 开源文库条目加载错误（喂给 RepoEntriesPanel.errorText）
    property string localListError: ""     // 本地文库列表加载错误（喂给 TextSourceListPanel.errorText）
    property string trainerListError: ""   // 练单器词库列表加载错误（同上）
    property var federatedSourceStatuses: ({})  // authority -> {state,message,checked_at}
    property bool federatedContentLoading: false  // 联邦条目载文请求进行中（载入跟打按钮 Busy）
    property bool repoManifestPreviewLoading: false

    // ---- 初始化 / 激活与导航（见 HubActivationHandler.qml，Phase 4-part29）----
    // 激活编排、成功通知与跟打页跳转整体迁入组件；页面只做实例化、
    // 输入供给与信号接线，不再持有激活与导航本体。HCI H2（ADR-426）
    // 起订阅成功通知分流也在此组件，信任动作经信号回页面开对话框。
    // 调用点直接调 hubActivation.notifySubscriptionAdded / navigateToTyping
    // （组件自身是 Item，Window.window 在组件作用域内解析）。
    HubActivationHandler {
        id: hubActivation
        active: root.active
        initialSource: root.initialSource
        currentSource: root.currentSource
        bridge: appBridge
        onConfirmTrustRequested: function(repoId, url) {
            if (typeof repoId !== "string" || typeof url !== "string") return
            hubRepoDialogs.openRepoConfig(repoId, url, true)
        }
        onViewSubscriptionsRequested: hubRepoDialogs.openSubscriptions()
        onApplyInitialSourceRequested: function(source) {
            // ADR-725：来源键白名单外不写 currentSource。
            if (!root._shape.isSourceKey(source)) return
            root.currentSource = source
            root.initialSource = ""
        }
        onSourceResetRequested: {
            root.selectedItem = null
            root.previewContent = ""
            root.errorMessage = ""
            root.statusMessage = ""
            root.reposEntriesError = ""
            root.localListError = ""
            root.trainerListError = ""
            root.hasProgress = false
        }
        onLoadCurrentRequested: {
            var result = hubLoadDispatcher.loadCurrentSource()
            // ADR-725：回包形状不对不写状态、不假成功同步。
            if (!root._shape.isPlainObject(result) || result.applied !== true) return
            if (result.isRepos === true
                    && root._shape.isPlainObject(result.federatedStatuses))
                root.federatedSourceStatuses = result.federatedStatuses
            if (typeof result.statusMessage === "string"
                    && result.statusMessage) statusMessage = result.statusMessage
        }
        onLoadSlicePrefsRequested: {
            var prefs = hubLoadDispatcher.loadSlicePrefs()
            // ADR-725：偏好整组验型后才写面板，毒值不进控件落盘。
            if (!root._shape.isPlainObject(prefs)
                    || typeof prefs.conditionOn !== "boolean"
                    || !root._shape.validCriteria(prefs)) return
            hubRightPanel.conditionChecked = prefs.conditionOn
            hubRightPanel.keyStrokeMinValue = prefs.keyStrokeMin
            hubRightPanel.speedMinValue = prefs.speedMin
            hubRightPanel.accuracyMinValue = prefs.accuracyMin
            hubRightPanel.passCountMinValue = prefs.passCountMin
            hubRightPanel.onFailActionValue = prefs.onFailAction
            hubRightPanel.autoDecreaseEnabled = prefs.autoDecreaseEnabled
            hubRightPanel.keyStrokeDecreaseValue = prefs.keyStrokeDecrease
            hubRightPanel.speedDecreaseValue = prefs.speedDecrease
            hubRightPanel.accuracyDecreaseValue = prefs.accuracyDecrease
        }
        // ADR-457（R4 第三遍，H7）：激活焦点锚点——递延一帧再把焦点交
        // 给顶部切换器的当前 tab 项（页面刚激活时切换器可能还没完成
        // 布局/启用，TypingActivationHandler 同款 callLater）。
        onFocusSwitcherRequested: Qt.callLater(function() { hubMainLayout.focusCurrentSourceItem() })
    }

    // ---- 加载分派与就绪判定（见 HubLoadDispatcher.qml，Phase 4-part28）----
    // 来源列表加载分派、切片偏好加载、当前来源加载状态、就绪判定与
    // 联邦超时定时器整体迁入组件；Phase 4-part45 起页面不再持有
    // loadCurrentSource / loadSlicePrefs 薄转发函数：激活接线与刷新
    // 接线直接调组件并按返回值执行赋值（分派、偏好），加载状态与
    // 就绪判定由各绑定点直调组件方法，超时信号接线执行原定时器
    // onTriggered 体。激活编排见 HubActivationHandler（Phase 4-part29）。
    HubLoadDispatcher {
        id: hubLoadDispatcher
        bridge: appBridge
        currentSource: root.currentSource
        selectedItem: root.selectedItem
        customTextLength: root.customTextLength
        hasProgress: root.hasProgress
        onFederatedLoadTimedOut: {
            if (root.federatedContentLoading) {
                root.federatedContentLoading = false
                root.errorMessage = qsTr("载入超过 45 秒没回来，可能是网络慢或源没响应。已回到列表，你可以点组头「只刷新这个源」再试")
                root.statusMessage = ""
            }
        }
    }

    // ---- 列表同步、选择、展示与进度（见 HubSelectionHandler.qml，Phase 4-part27）----
    // 同步 / 选择本体、信息卡展示、进度 key 与检查整体迁入组件；
    // Phase 4-part45 起页面不再持有任何薄转发函数：同步由桥接接线
    // 直调组件并按返回值赋值，展示与进度 key 由各绑定点直调组件
    // 方法，选择由调用点直调 hubSelection.applySelection() 并由
    // 下方信号接线执行赋值与预览分支，进度检查由各调用点直写
    // hasProgress = hubSelection.checkProgress()。去重守卫随选择
    // 本体迁入组件。
    // 自定义来源的字数。**必须是 QML 属性而不是 JS 回调**：就绪判定一旦
    // 经由 .pragma library 里的函数指针读字数，readyForLoad 的绑定就抓不到
    // 对 contentText 的依赖——粘贴完文本「载入跟打」仍是灰的，只有切走再切回来
    // （扰动 currentSource）才会刷新。回归场景：app-slice-progression。
    readonly property int customTextLength: hubSourceStack.customContentLength

    // 继续上次进度编排见 HubSelectionHandler.qml（Phase 4-part27）：
    // 调用点直调 hubSelection.continueLastProgress()，恢复打开 /
    // 启动 / 报错由下方组件信号接线执行，页面不再持有薄转发函数。

    // ---- 选择与展示（见 HubSelectionHandler.qml，Phase 4-part27）----
    // 列表同步、选择（含去重守卫）、信息卡展示、进度 key 与检查、
    // 继续上次进度编排整体迁入组件；页面只做实例化、输入供给
    // （选择与展示输入、自定义三件套均以绑定供给）与信号接线
    // （选择应用的赋值与预览分支、继续进度的报错写 errorMessage、
    // 恢复打开调 progressRestoreDialog.openRestore、启动调
    // hubLaunchHandler），不直写选择本体。实例在 HubLaunchHandler
    // 之前声明无妨：信号接线引用的对话框与启动编排实例均以后向
    // id 解析。
    HubSelectionHandler {
        id: hubSelection
        bridge: appBridge
        currentSource: root.currentSource
        selectedItem: root.selectedItem
        previewContent: root.previewContent
        localItems: root.localItems
        trainerItems: root.trainerItems
        customText: hubSourceStack.customContentText
        customSourceLabel: hubSourceStack.customSelectedSourceLabel
        customTextLength: hubSourceStack.customContentLength
        onSelectionApplied: function(source, selected, statusMessage, needsPreview, previewId) {
            // ADR-725：来源/选中项/状态形状不对不写页面状态。
            if (!root._shape.isSourceKey(source)
                    || (selected !== null && !root._shape.isPlainObject(selected))
                    || typeof statusMessage !== "string"
                    || typeof needsPreview !== "boolean"
                    || (typeof previewId !== "string"
                        && typeof previewId !== "number")) return
            // HCI H4 前置修复：接线在组件实例块内，裸名会命中组件同名属性（见 ADR-428），页面赋值一律写 root. 限定。
            root.selectedItem = selected
            root.previewContent = ""
            root.errorMessage = ""
            root.statusMessage = statusMessage
            root.hasProgress = false
            if (needsPreview) {
                if (previewId) {
                    SrcBehav.startPreview(appBridge, source, previewId)
                } else {
                    root.hasProgress = hubSelection.checkProgress()
                }
            } else {
                root.hasProgress = hubSelection.checkProgress()
            }
        }
        onSelectionCleared: root.selectedItem = null
        onContinueError: function(message) { root.errorMessage = typeof message === "string" ? message : root.errorMessage }
        onContinueLaunchRequested: hubLaunchHandler.launch()
        onContinueRestoreRequested: function(source, restoreId, restoreTitle, progressInfo) {
            if (typeof source !== "string" || typeof restoreId !== "string"
                    || typeof restoreTitle !== "string"
                    || !root._shape.isPlainObject(progressInfo)) return
            progressRestoreDialog.openRestore(source, restoreId, restoreTitle, progressInfo)
        }
    }

    // ---- 载文启动编排（见 HubLaunchHandler.qml，Phase 4-part16）----
    // 请求组装、分发、三路启动与切片参数判定整体迁入组件；页面只做
    // 实例化、输入供给（面板属性转发）与信号动作执行，不直写启动逻辑。
    // 信号发射顺序即原执行顺序（接线同步执行，载文调用仍在接线里
    // Qt.callLater，与原时序一致）；联邦超时定时器仍在页面（常驻
    // Connections 也要停它），故 busy 置位与定时器重启仍由接线执行。
    HubLaunchHandler {
        id: hubLaunchHandler
        bridge: appBridge
        currentSource: root.currentSource
        selectedItem: root.selectedItem
        itemTitle: hubSelection.cardTitle()
        sliceModeChecked: root.sliceModeChecked
        customText: hubSourceStack.customContentText
        customSourceKey: hubSourceStack.customSelectedSourceKey || "custom"
        customSourceLabel: hubSourceStack.customSelectedSourceLabel || qsTr("自定义文本")
        sliceSize: hubRightPanel.sliceSize
        startSlice: hubRightPanel.startSlice
        totalSlices: hubRightPanel.totalSlices
        conditionChecked: hubRightPanel.conditionChecked
        keyStrokeMin: hubRightPanel.keyStrokeMinValue
        speedMin: hubRightPanel.speedMinValue
        accuracyMin: hubRightPanel.accuracyMinValue
        passCountMin: hubRightPanel.passCountMinValue
        onFailAction: hubRightPanel.onFailActionValue
        autoDecreaseEnabled: hubRightPanel.autoDecreaseEnabled
        keyStrokeDecrease: hubRightPanel.keyStrokeDecreaseValue
        speedDecrease: hubRightPanel.speedDecreaseValue
        accuracyDecrease: hubRightPanel.accuracyDecreaseValue
        advanceMode: hubRightPanel.advanceModeValue
        fullShuffleChecked: hubRightPanel.fullShuffleChecked

        onLaunchError: function(message) { root.errorMessage = message }
        onClearPendingRestoreRequested: { if (appBridge) appBridge.clearPendingRestore() }
        onSliceCriteriaRequested: function(saveCriteria, setCriteria) {
            // ADR-725：两路 criteria 整组验型后才派发 bridge。
            if (!root._shape.validCriteria(saveCriteria)
                    || typeof saveCriteria.conditionOn !== "boolean"
                    || !root._shape.validCriteria(setCriteria)
                    || (setCriteria.advanceMode !== "sequential"
                        && setCriteria.advanceMode !== "random")
                    || typeof setCriteria.fullShuffle !== "boolean") return
            if (!appBridge) return
            appBridge.saveSliceMetricsPrefs(
                saveCriteria.keyStrokeMin, saveCriteria.speedMin,
                saveCriteria.accuracyMin, saveCriteria.passCountMin,
                saveCriteria.onFailAction, saveCriteria.autoDecreaseEnabled,
                saveCriteria.keyStrokeDecrease, saveCriteria.speedDecrease,
                saveCriteria.accuracyDecrease, saveCriteria.conditionOn)
            appBridge.setSliceCriteria(
                setCriteria.keyStrokeMin, setCriteria.speedMin,
                setCriteria.accuracyMin, setCriteria.passCountMin,
                setCriteria.onFailAction, setCriteria.advanceMode,
                setCriteria.fullShuffle, setCriteria.autoDecreaseEnabled,
                setCriteria.keyStrokeDecrease, setCriteria.speedDecrease,
                setCriteria.accuracyDecrease)
        }
        onNavigateRequested: hubActivation.navigateToTyping()
        onFederatedLoadingRequested: {
            root.federatedContentLoading = true
            hubLoadDispatcher.restartFederatedTimeout()
        }
        onSegmentedLaunchRequested: function(params) {
            // ADR-725：params 普通对象+字段验型后才派发 bridge。
            if (!root._shape.isPlainObject(params)
                    || !root._shape.isSourceKey(params.source)
                    || (typeof params.identifier !== "string"
                        && typeof params.identifier !== "number")
                    || !root._shape.validCount(params.segmentIndex, 1, 1000000)
                    || !root._shape.validCount(params.segmentSize, 1, 10000000)) return
            Qt.callLater(function() {
                if (appBridge) appBridge.queueTextSession({
                    source: params.source,
                    identifier: params.identifier,
                    segmentIndex: params.segmentIndex,
                    segmentSize: params.segmentSize
                })
            })
        }
        onFederatedSegmentedLaunchRequested: function(params) {
            if (!root._shape.isPlainObject(params)
                    || !root._shape.isSafeAuthority(params.authority)
                    || typeof params.entryId !== "string"
                    || params.entryId.length === 0
                    || typeof params.revisionId !== "string"
                    || params.revisionId.length === 0
                    || !root._shape.validCount(params.segmentSize, 1, 10000000)
                    || !root._shape.validCount(params.totalChars, 0, 100000000)
                    || !root._shape.validCount(params.sourceSegmentSize, 0, 10000000)
                    || typeof params.title !== "string") return
            Qt.callLater(function() {
                if (appBridge) appBridge.loadFederatedEntrySegment(
                    params.authority, params.entryId, params.revisionId, 1,
                    params.segmentSize, params.totalChars,
                    params.sourceSegmentSize, params.title)
            })
        }
        onFederatedInlineLaunchRequested: function(params) {
            if (!root._shape.isPlainObject(params)
                    || !root._shape.isSafeAuthority(params.authority)
                    || typeof params.entryId !== "string"
                    || params.entryId.length === 0
                    || typeof params.revisionId !== "string"
                    || params.revisionId.length === 0
                    || typeof params.title !== "string"
                    || !root._shape.isPlainObject(params.sliceOpts)
                    || (params.sliceOpts.slice_size !== undefined
                        && !root._shape.validCount(params.sliceOpts.slice_size, 1, 10000000))
                    || (params.sliceOpts.start_slice !== undefined
                        && !root._shape.validCount(params.sliceOpts.start_slice, 1, 1000000))
                    || (params.sliceOpts.restored_progress !== undefined
                        && typeof params.sliceOpts.restored_progress !== "string")) return
            Qt.callLater(function() {
                if (appBridge) appBridge.loadFederatedInlineEntry(
                    params.authority, params.entryId, params.revisionId,
                    params.title, params.sliceOpts)
            })
        }
        onMaterializedLaunchRequested: function(params) {
            // ADR-725：params 普通对象、fullText 只认真 bool
            // （'false' 不误走全文、也不误走分片），字段整组验型。
            if (!root._shape.isPlainObject(params)
                    || typeof params.fullText !== "boolean"
                    || typeof params.text !== "string"
                    || params.text.length === 0
                    || typeof params.sourceKey !== "string"
                    || typeof params.title !== "string"
                    || !root._shape.validCount(params.textId, 0, 1000000000)
                    || !root._shape.validCount(params.sliceSize, 1, 100000000)
                    || !root._shape.validCount(params.startSlice, 1, 1000000)
                    || !root._shape.validCriteria(params)
                    || typeof params.restoredJson !== "string") return
            Qt.callLater(function() {
                if (!appBridge) return
                if (params.fullText === true) appBridge.loadFullText(
                    params.text, params.sourceKey, params.title, params.textId)
                else appBridge.setupSliceMode(
                    params.text, params.sliceSize, params.startSlice,
                    params.keyStrokeMin, params.speedMin, params.accuracyMin,
                    params.passCountMin, params.onFailAction,
                    params.autoDecreaseEnabled, params.keyStrokeDecrease,
                    params.speedDecrease, params.accuracyDecrease,
                    params.restoredJson, params.title)
            })
        }
    }

    // 统一的「就绪」表达：当前来源已加载完成 + 已满足 canLoad 前置条件
    // 供「载入跟打」按钮的 enabled / highlighted 绑定，避免按钮颜色受无关来源 API 牵制
    // 判定本体见 HubLoadDispatcher.qml（Phase 4-part28）；Phase 4-part45 起
    // 页面不再持有 currentSourceLoading / canLoad / canContinue 薄转发函数，
    // 各绑定点直调 hubLoadDispatcher 方法。
    property bool readyForLoad: hubLoadDispatcher.canLoad() && !hubLoadDispatcher.currentSourceLoading() && !hubRightPanel.validationMessage

    // 联邦载文超时兜底见 HubLoadDispatcher.qml（Phase 4-part28）：
    // 单发 45s 定时器整体迁入组件，超时信号接线在上方
    // HubLoadDispatcher 实例处执行原 onTriggered 体；启停由各接线
    // 调 hubLoadDispatcher.restart/stopFederatedTimeout() 执行。

    // ===================================================================
    // UI
    // ===================================================================

    // 主布局（见 HubMainLayout.qml）：页面最后的内联
    // ColumnLayout 整体迁入组件，此后页面不再持有任何布局本体，
    // 只做实例化、输入供给与信号接线。输入均由页面现取后以
    // 属性传入，动作由信号接线执行原内联本体与守卫；分片开关
    // 只以 sliceModeCheckedMirrored 信号镜像回 root.sliceModeChecked，
    // 绝不写 sliceModeChecked 绑定（见 HubRightPanel 文件头陷阱说明）。
    HubMainLayout {
        id: hubMainLayout
        Layout.fillWidth: true
        bridge: appBridge
        currentSourceIndex: root.currentSourceIndex
        currentSource: root.currentSource
        localItems: root.localItems
        trainerItems: root.trainerItems
        federatedEntries: root.federatedEntries
        selectedItem: root.selectedItem
        federatedSourceStatuses: root.federatedSourceStatuses
        localListError: root.localListError
        trainerListError: root.trainerListError
        reposEntriesError: root.reposEntriesError
        pageHeight: root.height
        wideMode: root.wideMode
        isListSource: root.isListSource
        panelTitle: hubSelection.cardTitle()
        panelInfoTextId: hubSelection.cardId()
        panelInfoCharCount: hubSelection.cardCharCount()
        panelInfoContent: hubSelection.cardContent()
        panelInfoVisible: (SrcBehav.capabilities[root.currentSource] || {}).supportsPreview === true
                && (root.currentSource === "custom"
                    ? (hubSourceStack.customContentText.length > 0)
                    : root.selectedItem !== null)
        panelSupportsEdit: (SrcBehav.capabilities[root.currentSource] || {}).supportsEdit === true
        panelHasSelected: root.selectedItem !== null
        panelSelectedIsBundled: root.selectedItem ? !!root.selectedItem.isBundled : false
        panelErrorMessage: root.errorMessage
        panelStatusMessage: root.statusMessage
        panelSupportsRefresh: (SrcBehav.capabilities[root.currentSource] || {}).supportsRefresh === true
        panelSupportsProgress: (SrcBehav.capabilities[root.currentSource] || {}).supportsProgress === true
        panelCurrentSourceLoading: hubLoadDispatcher.currentSourceLoading()
        panelCanContinue: hubLoadDispatcher.canContinue()
        panelFederatedContentLoading: root.federatedContentLoading
        panelReadyForLoad: root.readyForLoad
        onSourceSelected: function(key) {
            // ADR-725：来源键白名单外不写 currentSource。
            if (root._shape.isSourceKey(key)) root.currentSource = key
        }
        onLocalItemClicked: function(originalIndex) { hubSelection.applySelection("local", originalIndex) }
        onLocalRefreshRequested: {
            root.localListError = ""
            if (appBridge) appBridge.loadLocalArticles()
        }
        onImportRequested: {
            if (Window.window && Window.window.navigationView)
                Window.window.navigationView.push(Qt.resolvedUrl("UploadTextPage.qml"))
        }
        onReposEntryClicked: function(entry) {
            // ADR-725：entry/content 校验在写 selectedItem 之前。
            if (!root._shape.isPlainObject(entry)
                    || (entry.content !== undefined
                        && typeof entry.content !== "string")
                    || (entry.preview !== undefined
                        && typeof entry.preview !== "string")) return
            root.selectedItem = entry
            root.previewContent = entry.content || entry.preview || ""
            root.hasProgress = hubSelection.checkProgress()
        }
        onReposEntryActivated: function(entry) {
            // ADR-725：entry/content 校验在写 selectedItem 之前。
            if (!root._shape.isPlainObject(entry)
                    || (entry.content !== undefined
                        && typeof entry.content !== "string")
                    || (entry.preview !== undefined
                        && typeof entry.preview !== "string")) return
            root.selectedItem = entry
            root.previewContent = entry.content || entry.preview || ""
            root.hasProgress = hubSelection.checkProgress()
            Qt.callLater(function() {
                if (root.readyForLoad && !root.federatedContentLoading)
                    hubLaunchHandler.launch()
            })
        }
        onReposRefreshRequested: { if (appBridge) appBridge.refreshFederatedAll() }
        onReposRefreshSourceRequested: function(authority) {
            if (appBridge && root._shape.isSafeAuthority(authority))
                appBridge.refreshFederatedSource(authority)
        }
        onReposAddRepoRequested: addRepoDialog.open()
        onReposSubscriptionsRequested: hubRepoDialogs.openSubscriptions()
        onReposDiscoveryRequested: registryDiscoveryDialog.open()
        onReposSourceInfoRequested: function(authority) {
            if (!root._shape.isSafeAuthority(authority)) return
            var entry = null
            var entries = root._shape.isArrayValue(root.federatedEntries)
                ? root.federatedEntries : []
            for (var i = 0; i < entries.length; i++) {
                if (!root._shape.isPlainObject(entries[i])) continue
                if ((entries[i]._authority || entries[i].authority || "") === authority) {
                    entry = entries[i]; break
                }
            }
            hubRepoDialogs.openSourceInfo(
                authority,
                entry ? (entry._source_label || entry.source_label || authority) : authority,
                entry ? (entry._source_type || "") : "",
                entry ? (entry._repo_id || "") : "",
                entry ? (entry._repo_url || "") : "",
                entry ? (entry._rights_license || "") : "",
                entry ? (entry._rights_provenance || "") : "",
                entry ? (entry._rights_status || "") : "",
                entry ? (entry._claimed_by || "") : "")
        }
        onReposManageRepoRequested: function(repoId, url) {
            if (typeof repoId !== "string" || typeof url !== "string") return
            hubRepoDialogs.openRepoConfig(repoId, url)
        }
        onTrainerItemClicked: function(originalIndex) { hubSelection.applySelection("trainer", originalIndex) }
        onTrainerRefreshRequested: {
            root.trainerListError = ""
            if (appBridge) appBridge.loadTrainers()
        }
        onWenlaiLoadRequested: {
            hubActivation.navigateToTyping()
            Qt.callLater(function() {
                if (appBridge) appBridge.loadRandomWenlaiText()
            })
        }
        onAiLoadRequested: {
            hubActivation.navigateToTyping()
            Qt.callLater(function() {
                if (appBridge) appBridge.requestAiText()
            })
        }
        onSliceModeCheckedMirrored: function(checked) { root.sliceModeChecked = checked }
        onRenameRequested: renameArticleDialog.open()
        onDeleteRequested: deleteArticleDialog.open()
        onRefreshRequested: {
            if (!appBridge) return
            // 在哪个层级刷新哪个层级的源：
            // repos 当前显示的列表即联邦聚合 → 全部源强制换新；
            // 其余来源沿用各自列表加载
            if (root.currentSource === "repos") appBridge.refreshFederatedAll()
            else {
                var refreshResult = hubLoadDispatcher.loadCurrentSource()
                if (refreshResult.applied) {
                    if (refreshResult.isRepos) root.federatedSourceStatuses = refreshResult.federatedStatuses
                    if (refreshResult.statusMessage) root.statusMessage = refreshResult.statusMessage
                }
            }
        }
        onContinueRequested: hubSelection.continueLastProgress()
        onLaunchRequested: hubLaunchHandler.launch()
        // HCI H11（ADR-435，H-21）：状态文案复制——右栏错误文案旁的
        // 「复制」按钮经信号链到此，调桥接复制到剪贴板（TextInfoCard 同款）。
        onCopyStatusRequested: function(text) {
            if (typeof text !== "string") return
            // ADR-639：成功保持静默（既有口径），失败不再静默——
            // 否则用户粘贴到旧内容还以为状态文案已复制。
            if (appBridge && !appBridge.copyToClipboard(text)
                    && Window.window && Window.window.appNotificationManager)
                Window.window.appNotificationManager.show(
                    Severity.Warning, "", qsTr("复制失败"), 1600)
        }
    }

    // ---- 对话框 ----
    // 订阅管理对话框组（见 HubRepoDialogs.qml，Phase 4-part24）：
    // 订阅源配置 / 源详情 / 我的订阅三对话框本体与两路管理接线
    // 整体迁入组件；页面只做实例化与信号接线（我的订阅「添加订阅」
    // 走信号打开添加订阅对话框），不再直写对话框 id 与字段。
    HubRepoDialogs {
        id: hubRepoDialogs
        onAddRepoRequested: addRepoDialog.open()
    }

    // 添加订阅（开源文库「添加订阅」入口，见 HubAddRepoDialog.qml，Phase 4-part19）
    // 对话框本体（含订阅 Connections）整体迁入组件；页面只做实例化、
    // 桥接供给与信号动作执行（成功状态消息与通知、预览加载标志）。
    HubAddRepoDialog {
        id: addRepoDialog
        bridge: appBridge
        // HCI H11（ADR-435，H-23）：添加订阅的成功 toast 与发现页同款——
        // 4 秒 + 去向文案「正在拉取文本，稍后在开源文库列表里出现」。
        // pending 订阅仍走 notifySubscriptionAdded 内的信任引导分流（H2），
        // 不走这句普通成功文案。失败没有 toast（H1 设计：行内红字 + 重试），
        // 故“失败 toast 同款”无处可改，见 ADR-435。
        onSubscriptionAddedRequested: function(url, name) {
            if (typeof url !== "string" || typeof name !== "string") return
            root.statusMessage = qsTr("订阅添加成功")
            hubActivation.notifySubscriptionAdded(
                url, name, qsTr("订阅添加成功，正在拉取文本，稍后在开源文库列表里出现"), 4000)
        }
        onPreviewStartedRequested: root.repoManifestPreviewLoading = true
        onPreviewFinishedRequested: root.repoManifestPreviewLoading = false
        onDiscoveryRequested: registryDiscoveryDialog.open()
    }

    // 发现 Hub（联邦注册表只读展示，见 HubRegistryDiscoveryDialog.qml，
    // D1-part2）：对话框本体（含索引 Connections）整体迁入组件；页面只做
    // 实例化、桥接供给与打开接线，不自动订阅。HCI H1（ADR-425）：订阅
    // 成功经 subscriptionAddedRequested 发 4 秒成功 toast（「已订阅 X，
    // 正在拉取文本，稍后在开源文库列表里出现」）；HCI H2（ADR-426）：
    // 新订阅 pending 时改发信任引导 toast（见 HubActivationHandler.notifySubscriptionAdded，HCI H2）。
    HubRegistryDiscoveryDialog {
        id: registryDiscoveryDialog
        bridge: appBridge
        onSubscriptionAddedRequested: function(url, name) {
            if (typeof url !== "string" || typeof name !== "string") return
            root.statusMessage = qsTr("已订阅%1").arg(name)
            hubActivation.notifySubscriptionAdded(
                url, name,
                qsTr("已订阅%1，正在拉取文本，稍后在开源文库列表里出现").arg(name),
                4000)
        }
    }

    // 本地文章管理对话框（见 HubDeleteArticleDialog.qml /
    // HubRenameArticleDialog.qml，Phase 4-part20）：删除确认与重命名
    // Dialog 本体整体迁入组件；页面只做实例化、桥接与选中项供给，
    // 打开入口沿用右栏按钮（id 已改为 deleteArticleDialog /
    // renameArticleDialog）；删除/重命名调用是对话框本职操作，走
    // bridge 属性，成功后的重载仍由 HubBridgeSync 接线执行。
    HubDeleteArticleDialog {
        id: deleteArticleDialog
        bridge: appBridge
        selectedItem: root.selectedItem
    }

    HubRenameArticleDialog {
        id: renameArticleDialog
        bridge: appBridge
        selectedItem: root.selectedItem
    }

    // 进度恢复对话框（见 HubProgressRestoreDialog.qml，Phase 4-part21）：
    // SliceProgressRestoreDialog 本体与两路恢复编排整体迁入组件；
    // 页面只做实例化、输入供给（桥接、自定义两件套、进度 key 类型）
    // 与信号接线（启动分发调 hubLaunchHandler），打开入口收敛为
    // continueLastProgress 里的 openRestore() 一次调用。恢复应用
    // 调用是对话框本职操作，走组件内 bridge 属性；启动分发走信号，
    // 与 HubLaunchHandler 的信号约定一致。
    HubProgressRestoreDialog {
        id: progressRestoreDialog
        bridge: appBridge
        customText: hubSourceStack.customContentText
        customSourceLabel: hubSourceStack.customSelectedSourceLabel || ""
        progressKeyType: hubSelection.progressKey()
        onLaunchCustomRequested: function(rp) { hubLaunchHandler.launchCustom(rp) }
        onStartFromRequestRequested: function(settings) { hubLaunchHandler.startTypingFromRequest(hubLaunchHandler.buildLaunchRequest(), settings) }
        onLaunchRequested: hubLaunchHandler.launch()
    }

    // ---- 桥接同步接线（见 HubBridgeSync.qml，Phase 4-part17）----
    // 本地/练单器同步接线（以 root.active 为开关的 12 个处理器）
    // 整体迁入组件：守卫与标题回退在组件内，页面只做信号动作执行
    // （列表整形、属性写入、checkProgress、删除/重命名成功后的重载），
    // 不直写 Connections 处理体。订阅对话框 Connections 已迁入
    // HubAddRepoDialog（Phase 4-part19），不属于本组接线；常驻联邦
    // Connections 见下方
    // HubFederatedSync（Phase 4-part18）。
    HubBridgeSync {
        id: hubBridgeSync
        bridge: appBridge
        active: root.active
        currentSource: root.currentSource
        selectedItem: root.selectedItem
        onLocalArticlesLoadedRequested: function(articles) {
            if (!root._shape.isArrayValue(articles)) return
            var localSync = hubSelection.syncToCurrentList(articles)
            if (!root._shape.isPlainObject(localSync)) return
            if (localSync.propName === "localItems"
                    || localSync.propName === "trainerItems") {
                root[localSync.propName] = localSync.items
                root.statusMessage = localSync.statusMessage
            }
            root.errorMessage = ""
            root.localListError = ""
        }
        onLocalArticlesFailedRequested: function(message) {
            if (typeof message !== "string") message = ""
            root.errorMessage = message
            root.statusMessage = ""
            root.localListError = message
        }
        onTrainersLoadedRequested: function(trainers) {
            if (!root._shape.isArrayValue(trainers)) return
            var trainerSync = hubSelection.syncToCurrentList(trainers)
            if (!root._shape.isPlainObject(trainerSync)) return
            if (trainerSync.propName === "localItems"
                    || trainerSync.propName === "trainerItems") {
                root[trainerSync.propName] = trainerSync.items
                root.statusMessage = trainerSync.statusMessage
            }
            root.trainerListError = ""
        }
        onTrainersFailedRequested: function(message) {
            if (typeof message !== "string") message = ""
            root.trainerItems = []
            root.trainerListError = message
        }
        onSegmentLoadedRequested: function(title) {
            if (typeof title !== "string") return
            root.statusMessage = qsTr("已载入：%1").arg(title)
            root.errorMessage = ""
        }
        onSegmentFailedRequested: function(message) {
            if (typeof message === "string") root.errorMessage = message
        }
        onPreviewLoadedRequested: function(content) {
            // ADR-725：content 只认 string，{} 不强转驻留预览。
            if (typeof content !== "string") return
            root.previewContent = content
            root.hasProgress = hubSelection.checkProgress()
        }
        onPreviewFailedRequested: function(message) {
            root.previewContent = ""
            if (typeof message === "string") root.errorMessage = message
        }
        onLocalArticleMutationRequested: function(success, message) {
            // ADR-725：success 只认真 bool，message 只认 string。
            success = success === true
            if (typeof message !== "string") message = ""
            if (success) {
                root.statusMessage = message
                root.errorMessage = ""
                appBridge.loadLocalArticles()
            } else {
                root.errorMessage = message
            }
        }
    }


    // ---- 联邦跨页面信号（不依赖 root.active，见 HubFederatedSync.qml，Phase 4-part18）----
    // 联邦条目载文后 hub 可能已被 push 到 TypingPage，root.active 为 false，
    // 若留在上方 enabled: root.active 的 Connections 中，textLoaded 落地信号会被
    // 守卫丢弃，载入跟打按钮的 busy 状态无法清除。此处组件无 enabled 开关，
    // 常驻处理；页面只做信号动作执行（超时定时器停止、面板 errorText、
    // 属性写入与列表整形），不直写 Connections 处理体。订阅对话框
    // Connections 已迁入 HubAddRepoDialog（Phase 4-part19），不属于本组接线。
    HubFederatedSync {
        id: hubFederatedSync
        bridge: appBridge
        onTextLoadedRequested: {
            /* 联邦条目载文完成（segmented/inline 均直发 textLoaded），清除载文 busy 状态 */
            hubLoadDispatcher.stopFederatedTimeout()
            root.federatedContentLoading = false
        }
        onTextLoadFailedRequested: function(message) {
            if (typeof message !== "string") message = "" 
            /* 联邦载文失败：清除 busy 状态 */
            if (root.federatedContentLoading) {
                hubLoadDispatcher.stopFederatedTimeout()
                root.federatedContentLoading = false
                root.errorMessage = message
                root.statusMessage = ""
            }
        }
        // 即时源失败回流：载文落在 TypingPage，失败原因要留存在来源面板上，
        // 用户回到 hub 时能看到（再次发起时由面板自行清空）。
        onWenlaiLoadFailedRequested: function(message) {
            if (typeof message !== "string") return
            hubSourceStack.setWenlaiError(message)
        }
        onAiTextFailedRequested: function(message) {
            if (typeof message !== "string") return
            hubSourceStack.setAiError(message)
        }
        onFederatedEntriesLoadFailedRequested: function(message) {
            if (typeof message !== "string") message = ""
            root.reposEntriesError = message
            root.statusMessage = ""
            hubLoadDispatcher.stopFederatedTimeout()
            root.federatedContentLoading = false
        }
        onFederatedSourceStatusChangedRequested: function(authority, status) {
            /* 源级刷新结果：只更新该源组健康状态，绝不写 reposEntriesError
               （否则单源失败会用错误页盖掉整个开源文库列表） */
            // ADR-725：authority 拒原型键，status 只认普通对象；
            // next 用无原型对象，拷贝时跳过危险键。
            if (!root._shape.isSafeAuthority(authority)
                    || !root._shape.isPlainObject(status)) return
            var next = Object.create(null)
            if (root._shape.isPlainObject(root.federatedSourceStatuses)) {
                for (var k in root.federatedSourceStatuses) {
                    if (k === "__proto__" || k === "constructor"
                            || k === "prototype") continue
                    next[k] = root.federatedSourceStatuses[k]
                }
            }
            next[authority] = status
            root.federatedSourceStatuses = next
            if (root.currentSource === "repos" && status && status.state === "failed") {
                root.statusMessage = qsTr("这次没刷到新内容，正在显示上次缓存的旧内容：%1").arg(authority)
            }
        }
        onFederatedEntriesLoadedRequested: function(entries) {
            /* 同步快照显示 + 后台 revalidate 完成都走这里。数据总是更新
               （保持最新存储），状态消息仅在当前处于开源文库时写入，
               避免后台刷新结果覆盖其他 tab 的状态消息 */
            // ADR-725：entries 对象数组整表校验后才写状态/清错误，
            // 'abc'/含 null 不驻留、不清既有错误。
            if (!root._shape.isArrayValue(entries)) return
            for (var v = 0; v < entries.length; v++) {
                if (!root._shape.isPlainObject(entries[v])) return
            }
            root.federatedEntries = entries || []
            root.reposEntriesError = ""
            if (root.currentSource === "repos") {
                var result = SrcBehav.syncItems("repos", root.federatedEntries)
                if (root._shape.isPlainObject(result)
                        && typeof result.statusMessage === "string")
                    root.statusMessage = result.statusMessage
            }
        }
    }
}
