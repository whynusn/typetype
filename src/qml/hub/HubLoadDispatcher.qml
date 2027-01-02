// HubLoadDispatcher.qml — 载文中心加载分派与就绪判定子系统（Phase 4-part28）
// 从 TextLoadHubPage.qml 抽出：来源列表加载分派（loadCurrentSource）、
// 切片偏好加载（loadSlicePrefs）、当前来源加载状态（currentSourceLoading）、
// 就绪判定（canLoad / canContinue）与联邦载文超时兜底定时器整体迁入，
// 行为逐字保留。组件不直接碰 appBridge 以外的页面对象（不直引
// 左右栏面板、启动编排、对话框与 Window），一律按以下约定与页面分工
// （与 HubSelectionHandler 的返回值化约定、HubLaunchHandler 的信号
// 约定一致，见 ADR-072 至 098）：
//
// 调用方供给（页面以绑定供给，调用时刻现取，不提前缓存）：
//   bridge：页面 appBridge，只作空守卫与本子系统本职的桥接调用
//     （来源健康状态同步、列表加载分派、切片偏好读取、加载状态
//     读取；与 HubSelectionHandler 的桥接约定同类，不直引 appBridge 标识）；
//   currentSource / selectedItem：加载分派与就绪判定输入；
//   customTextLength：自定义来源字数（页面从 hubSourceStack 原样
//     转发；必须是 QML 属性绑定，不得经 .pragma library 函数指针
//     间接读取，否则 readyForLoad 的绑定抓不到依赖——见 AGENTS.md
//     陷阱「QML 绑定的依赖不能经由 .pragma library 的函数指针读取」）；
//   hasProgress：继续上次进度输入（页面 hasProgress 原样供给）。
//
// 加载分派（原 TextLoadHubPage.loadCurrentSource，逐字搬运，唯返回值化）：
//   桥接为空时返回 { applied: false }，页面不做任何赋值；
//   repos 来源先同步 per-source 健康状态（零网络），再走注册表分派
//     列表加载——顺序与原体一致（状态同步在 loadList 之前）；
//   返回 { applied, isRepos, federatedStatuses, statusMessage }，
//     页面按 isRepos 写 federatedSourceStatuses、有 statusMessage 才
//     写 statusMessage（loadList 对 custom 等无列表来源返回 null，
//     原体 if (msg) 守卫逐字保留）。
//
// 切片偏好（原 TextLoadHubPage.loadSlicePrefs，逐字搬运，唯返回值化）：
//   桥接为空、偏好为空或 key_stroke_min 未定义时返回 null，页面
//     不写面板；否则返回归一化偏好对象（speed / accuracy /
//     passCount 默认值与 onFailAction 三路映射逐字保留），页面按
//     字段写回 hubRightPanel 各面板属性（面板写入仍在页面，组件
//     不直引右栏面板）。
//
// 就绪判定（原 currentSourceLoading / canLoad / canContinue，逐字搬运）：
//   currentSourceLoading 直接调 SrcBehav.isLoading：该函数实现只读
//     桥接各来源 loading 标志与 sourceKey，hub 入参未被使用，故
//     组件内传 null（不把页面根传进组件，避免组件直引页面）；
//   canLoad：桥接为空 false；custom 来源只看 customTextLength > 0；
//     其余来源只看 selectedItem 非空（repos 不依赖预览内容，与原体
//     注释一致）；canContinue = hasProgress && canLoad()；
//   页面 readyForLoad 属性仍为 canLoad() && !currentSourceLoading()
//     && !hubRightPanel.validationMessage 的绑定（绑定链上的每一环
//     均为 QML 属性直接读取，见上文 customTextLength 说明）。
//
// 联邦超时兜底（原页面 federatedLoadTimeoutTimer，整体迁入）：
//   单发 45s 定时器（与后端 RegistryAdapter._ENTRIES_REFRESH_TIMEOUT_S
//     = 45 对齐）；超时只发 federatedLoadTimedOut 信号，页面接线
//     执行原 onTriggered 体（federatedContentLoading 守卫、busy 清除、
//     超时报错、状态消息清空）；启停由 restartFederatedTimeout /
//     stopFederatedTimeout 方法供给页面各接线调用（原
//     HubLaunchHandler 接线的 restart 与 HubFederatedSync 三处接线
//     的 stop 一一对应）。
import QtQuick 2.15
import "../helpers/TextSourceBehaviors.js" as SrcBehav
import "../helpers/SliceCriteria.js" as SliceCriteria

Item {
    id: root

    // 桥接（页面以 bridge: appBridge 供给，只作空守卫与本子系统
    // 本职的桥接调用，不直引 appBridge 标识）。
    property var bridge: null

    // 加载分派与就绪判定输入（页面绑定供给）。
    property string currentSource: ""
    property var selectedItem: null
    property int customTextLength: 0
    property bool hasProgress: false

    // 联邦载文超时（页面接线执行原 onTriggered 体）。
    signal federatedLoadTimedOut()

    // ---- 来源列表加载分派（原 loadCurrentSource，返回值化）----
    function loadCurrentSource() {
        if (!root.bridge) return { applied: false, isRepos: false, federatedStatuses: {}, statusMessage: null }
        var isRepos = root.currentSource === "repos"
        var statuses = {}
        if (isRepos
                && typeof root.bridge.getFederatedSourceStatuses
                    === "function") {
            try {
                var rawStatuses = root.bridge.getFederatedSourceStatuses() || {}
                if (rawStatuses && typeof rawStatuses === "object"
                        && !(Array.isArray(rawStatuses) || Object.prototype.toString.call(rawStatuses) === "[object V4Sequence]"))
                    statuses = rawStatuses
            } catch (e) { statuses = {} }
        }
        var msg = SrcBehav.loadList(root.bridge, root.currentSource)
        return { applied: true, isRepos: isRepos, federatedStatuses: statuses, statusMessage: msg }
    }

    // ---- 切片偏好加载（原 loadSlicePrefs，返回值化）----
    function loadSlicePrefs() {
        if (!root.bridge) return null
        if (typeof root.bridge.loadSliceMetricsPrefs !== "function")
            return null
        var prefs = null
        try { prefs = root.bridge.loadSliceMetricsPrefs() }
        catch (e) { return null }
        if (!prefs || typeof prefs !== "object"
                || (Array.isArray(prefs) || Object.prototype.toString.call(prefs) === "[object V4Sequence]")) return null
        if (!prefs || prefs.key_stroke_min === undefined) return null
        var rawPrefs = prefs
        // ADR-725：偏好毒化字段（condition_on="false" 误启用、阈值
        // NaN/字符串/负数/超界）整字段剔除，pickDefined 回退默认；
        // key_stroke_min 本身毒化则整包不写面板（失败不清旧值）。
        if (typeof rawPrefs.key_stroke_min !== "number"
                || !Number.isFinite(rawPrefs.key_stroke_min)) return null
        prefs = {}
        var boolKeys = ["condition_on", "auto_decrease_enabled"]
        for (var bi = 0; bi < boolKeys.length; bi++)
            if (typeof rawPrefs[boolKeys[bi]] === "boolean")
                prefs[boolKeys[bi]] = rawPrefs[boolKeys[bi]]
        var numRanges = {
            key_stroke_min: [0, 99.99], speed_min: [0, 10000],
            accuracy_min: [0, 100], pass_count_min: [1, 9999],
            key_stroke_decrease: [0, 99.99], speed_decrease: [0, 999],
            accuracy_decrease: [0, 100]
        }
        var numKeys = Object.keys(numRanges)
        for (var ni = 0; ni < numKeys.length; ni++) {
            var v = rawPrefs[numKeys[ni]]
            if (typeof v === "number" && Number.isFinite(v))
                prefs[numKeys[ni]] = Math.max(numRanges[numKeys[ni]][0],
                    Math.min(numRanges[numKeys[ni]][1], v))
        }
        prefs.on_fail_action = rawPrefs.on_fail_action
        var onFailAction = "none"
        if (prefs.on_fail_action === "shuffle") onFailAction = "shuffle"
        else if (prefs.on_fail_action === "retype") onFailAction = "retype"
        // ADR-696：0 是合法阈值（关掉某项），取值走
        // pickDefined 只对缺键回退，不再用 || 吞 0；
        // conditionOn 随偏好落盘回读（旧文件由后端推断补齐）。
        return {
            conditionOn: SliceCriteria.pickDefined(prefs.condition_on, false),
            keyStrokeMin: SliceCriteria.pickDefined(prefs.key_stroke_min, 6.0),
            speedMin: SliceCriteria.pickDefined(prefs.speed_min, 100),
            accuracyMin: SliceCriteria.pickDefined(prefs.accuracy_min, 95),
            passCountMin: SliceCriteria.pickDefined(prefs.pass_count_min, 1),
            onFailAction: onFailAction,
            autoDecreaseEnabled: SliceCriteria.pickDefined(prefs.auto_decrease_enabled, false),
            keyStrokeDecrease: SliceCriteria.pickDefined(prefs.key_stroke_decrease, 0.0),
            speedDecrease: SliceCriteria.pickDefined(prefs.speed_decrease, 0),
            accuracyDecrease: SliceCriteria.pickDefined(prefs.accuracy_decrease, 0)
        }
    }

    // ---- 当前来源加载状态（原 currentSourceLoading）----
    function currentSourceLoading() {
        return SrcBehav.isLoading(root.currentSource, root.bridge, null)
    }

    // ---- 就绪判定（原 canLoad / canContinue）----
    function canLoad() {
        if (!root.bridge) return false
        if (root.currentSource === "custom") return root.customTextLength > 0
        // selectedItem 是桥接 dict（QVariantMap），toString 不是
        // "[object Object]"，只判对象且非数组（V4Sequence 双认）。
        return root.selectedItem !== null
            && "object" === typeof root.selectedItem
            && !(Array.isArray(root.selectedItem)
                || Object.prototype.toString.call(root.selectedItem)
                    === "[object V4Sequence]")
    }

    function canContinue() {
        return root.hasProgress && canLoad()
    }

    // ---- 联邦载文超时兜底（原页面 federatedLoadTimeoutTimer）----
    function restartFederatedTimeout() {
        federatedLoadTimeoutTimer.restart()
    }

    function stopFederatedTimeout() {
        federatedLoadTimeoutTimer.stop()
    }

    Timer {
        id: federatedLoadTimeoutTimer
        interval: 45000
        repeat: false
        onTriggered: root.federatedLoadTimedOut()
    }
}
