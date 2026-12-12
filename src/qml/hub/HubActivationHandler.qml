// HubActivationHandler.qml — 载文中心激活编排与导航子系统（Phase 4-part29）
// 从 TextLoadHubPage.qml 抽出：页面激活编排（onActiveChanged /
// onCurrentSourceChanged）、成功通知辅助（_notifySuccess）与跟打页
// 跳转（navigateToTyping）整体迁入，行为逐字保留。组件不直接碰
// appBridge 以外的页面对象（不直引左右栏面板、启动编排与对话框），
// 一律按以下约定与页面分工（与 HubLoadDispatcher 的信号约定、
// TypingNotifier / TypingHubNavigator 的 Item 作用域解析惯例一致，
// 见 ADR-072 至 099）：
//
// 调用方供给（页面以绑定供给，组件内不调页面函数）：
//   active / initialSource / currentSource：激活编排输入（页面属性
//     原样绑定；组件只读其值，页面属性的写回一律经信号回页面，
//     组件内不出现页面属性赋值，避免绑定被组件内写断）。
//   bridge：H2 订阅成功通知分流读 getRepos() 摘要用（页面绑定
//     appBridge；不直引对话框，信任动作经信号回页面）。
//
// 激活编排（原 TextLoadHubPage.onActiveChanged /
// onCurrentSourceChanged，逐字搬运，唯动作信号化；时序逐字保留）：
//   激活时（非激活不做任何事）：initialSource 与 currentSource
//     不同时发 applyInitialSourceRequested（页面接线先写
//     currentSource、再清 initialSource；currentSource 的写入会
//     同步触发本组件的 onCurrentSourceChanged，先复位、再发
//     loadCurrentRequested——与原体「赋值触发来源切换处理、再清
//     initialSource、再读切片偏好」的执行顺序一致）；来源未变时
//     直接发 loadCurrentRequested；两种情形最后都发
//     loadSlicePrefsRequested（原体激活末尾无条件读切片偏好）；
//   来源切换时：先发 sourceResetRequested（页面接线复位选中项 /
//     预览 / 错误 / 状态 / 三路列表错误 / hasProgress 八项，与原体
//     复位表一一对应），激活状态下再发 loadCurrentRequested
//     （原体 if (active) 分派守卫逐字保留，页面接线调分派组件）。
//
// 通知与跳转（原页面 _notifySuccess / navigateToTyping，逐字搬运）：
//   本组件自身是 Item，函数体在组件作用域内解析 Window.window，
//     与 TypingNotifier / TypingHubNavigator 的惯例一致（Connections
//     不是 Item，附加属性无从解析，但 Item 作用域内可直接解析，
//     见 AGENTS.md 陷阱「QML 的 Connections 里不能引用
//     Window.window 等 Item 附加属性」）；页面各调用点直接调组件
//     函数，不再保留页面级同名函数。HCI H2（ADR-426）起订阅成功
//     通知分流（pending 改发信任引导 toast）也在此组件：调用方供
//     bridge 读 getRepos() 摘要，信任动作经信号回页面开对话框。
import QtQuick 2.15
import RinUI

Item {
    id: root

    // 激活编排输入（页面绑定供给）。
    property bool active: false
    property string initialSource: ""
    property string currentSource: ""

    // 激活动作（页面接线执行原 onActiveChanged / onCurrentSourceChanged 体）。
    signal applyInitialSourceRequested(string source)
    signal sourceResetRequested()
    signal loadCurrentRequested()
    signal loadSlicePrefsRequested()

    // ADR-457（R4 第三遍，H7）：页面激活时的焦点锚点——激活末尾发，
    // 页面接线以 Qt.callLater 把焦点交给顶部切换器的当前 tab 项
    // （TypingActivationHandler.focusInputRequested 同款；键盘用户进页
    // 后 Tab 起点确定，不再从窗口根开始）。
    signal focusSwitcherRequested()

    // ---- 页面激活（原 onActiveChanged）----
    onActiveChanged: {
        if (!root.active) return
        var sourceChanged = root.initialSource && root.initialSource !== root.currentSource
        if (sourceChanged) {
            root.applyInitialSourceRequested(root.initialSource)
        } else {
            root.loadCurrentRequested()
        }
        root.loadSlicePrefsRequested()
        root.focusSwitcherRequested()
    }

    // ---- 来源切换（原 onCurrentSourceChanged）----
    onCurrentSourceChanged: {
        root.sourceResetRequested()
        if (root.active) root.loadCurrentRequested()
    }

    // ---- 成功通知（原 _notifySuccess）----
    function notifySuccess(message, duration) {
        if (typeof message !== "string") return
        var d = typeof duration === "number" && Number.isFinite(duration)
            ? Math.max(0, Math.min(60000, duration)) : 4000
        if (Window.window && Window.window.appNotificationManager)
            Window.window.appNotificationManager.show(
                Severity.Success, "", message.slice(0, 2000), d)
    }

    // ---- 带动作的通知（HCI H2，ADR-426）----
    // actions：[{id, label}]；onAction(id)：调用方回调（点动作后触发，
    // 通知随动作点击关闭）。severity 由调用方定（信任引导用 Warning）。
    function notifyWithActions(severity, message, duration, actions, onAction) {
        if (typeof message !== "string") return
        var cleanActions = []
        if ((Array.isArray(actions) || Object.prototype.toString.call(actions) === "[object V4Sequence]")) {
            for (var i = 0; i < actions.length && cleanActions.length < 10; i++) {
                var a = actions[i]
                if (a && typeof a === "object"
                        && typeof a.id === "string" && a.id
                        && typeof a.label === "string")
                    cleanActions.push({id: a.id.slice(0, 200),
                                       label: a.label.slice(0, 500)})
            }
        }
        var d = typeof duration === "number" && Number.isFinite(duration)
            ? Math.max(0, Math.min(60000, duration)) : 4000
        actions = cleanActions
        if (typeof onAction !== "function") onAction = null
        if (Window.window && Window.window.appNotificationManager)
            Window.window.appNotificationManager.show(
                severity, "", message.slice(0, 2000), d, {
                    actions: actions || [],
                    onAction: onAction
                })
    }

    // ---- 订阅成功通知分流（HCI H2，ADR-426；原页面根函数，Phase 4
    // 页面瘦身规则要求页面零根级具名函数且行数守预算，故迁入本组件；
    // 页面只做实例化、输入供给（bridge）与信号接线，见 ADR-426）----
    // 调用方供给：bridge（页面绑定 appBridge，供 _pendingTrustRepo 读摘要）。
    // 信任动作信号（页面接线开对话框，组件不直引对话框）：
    //   confirmTrustRequested(repoId, url)：打开该订阅的配置弹窗并定位信任行；
    //   viewSubscriptionsRequested()：打开「我的订阅」。
    property var bridge: null

    signal confirmTrustRequested(string repoId, string url)
    signal viewSubscriptionsRequested()

    // 新订阅 trust_state 为 pending 时改发信任引导 toast（Warning，4 秒，
    // 带「去确认信任」/「稍后在「我的订阅」里确认」两个动作）；其余情况
    // 走调用方给的普通成功通知。pending 判定读 getRepos() 摘要
    // （reposChanged 先于本信号到达，见 RegistryAdapter.refreshRepos：
    // 先写 _repos_cache 再发信号），查不到或非 pending 一律回落普通通知，
    // 不阻塞订阅成功反馈。
    function notifySubscriptionAdded(url, name, plainMessage, plainDuration) {
        var pending = root._pendingTrustRepo(url)
        if (!pending) {
            root.notifySuccess(plainMessage, plainDuration)
            return
        }
        var displayName = pending.name
            || (typeof name === "string" && name) || url
        root.notifyWithActions(
            Severity.Warning,
            qsTr("已订阅%1。").arg(displayName),
            4000,
            [{id: "confirm-trust", label: qsTr("去确认信任")},
             {id: "view-subscriptions", label: qsTr("稍后在「我的订阅」里确认")}],
            function(actionId) {
                if (actionId === "confirm-trust")
                    root.confirmTrustRequested(pending.repoId, url)
                else if (actionId === "view-subscriptions")
                    root.viewSubscriptionsRequested()
            })
    }

    // 新订阅 trust_state 查表（HCI H2）：getRepos() 摘要按 URL 匹配；
    // pending 才返回 {repoId, name}，其余返回 null。
    function _pendingTrustRepo(url) {
        if (!root.bridge || typeof url !== "string" || !url
                || typeof root.bridge.getRepos !== "function") return null
        var repos = null
        try { repos = root.bridge.getRepos() } catch (e) { return null }
        if (!(Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) return null
        var n = Math.min(repos.length, 10000)
        for (var i = 0; i < n; i++) {
            var r = repos[i]
            if (!r || typeof r !== "object") continue
            if ((repos[i].url || "") === url
                    && (repos[i].trust_state || "") === "pending")
                return {
                    repoId: typeof r.repo_id === "string" ? r.repo_id : "",
                    name: typeof r.name === "string" ? r.name : ""
                }
        }
        return null
    }

    // ---- 跟打页跳转（原 navigateToTyping；Qt.resolvedUrl 以本文件
    // 所在 hub/ 目录为基准，故用 ../pages/ 拼出与原页面内联调用
    // 相同的 pages/TypingPage.qml 绝对 URL，与 TypingHubNavigator
    // 的反向跳转惯例一致）----
    function navigateToTyping() {
        if (Window.window && Window.window.navigationView)
            Window.window.navigationView.push(Qt.resolvedUrl("../pages/TypingPage.qml"))
    }
}
