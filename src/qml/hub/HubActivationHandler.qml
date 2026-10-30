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
//     （原体 if (active) loadCurrentSource() 守卫逐字保留）。
//
// 通知与跳转（原页面 _notifySuccess / navigateToTyping，逐字搬运）：
//   本组件自身是 Item，函数体在组件作用域内解析 Window.window，
//     与 TypingNotifier / TypingHubNavigator 的惯例一致（Connections
//     不是 Item，附加属性无从解析，但 Item 作用域内可直接解析，
//     见 AGENTS.md 陷阱「QML 的 Connections 里不能引用
//     Window.window 等 Item 附加属性」）；页面各调用点直接调组件
//     函数，不再保留页面级同名函数。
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
    }

    // ---- 来源切换（原 onCurrentSourceChanged）----
    onCurrentSourceChanged: {
        root.sourceResetRequested()
        if (root.active) root.loadCurrentRequested()
    }

    // ---- 成功通知（原 _notifySuccess）----
    function notifySuccess(message, duration) {
        if (Window.window && Window.window.appNotificationManager)
            Window.window.appNotificationManager.show(
                Severity.Success, "", message, duration)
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
