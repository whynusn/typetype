// HubProgressRestoreDialog.qml — 载文中心进度恢复对话框子系统（Phase 4-part21）
// 从 TextLoadHubPage.qml 抽出：SliceProgressRestoreDialog 本体与两路恢复
// 编排（onRestoreAccepted / onStartFresh）整体迁入，行为逐字保留。
// 页面只留实例与信号接线，以及 hubSelection.continueLastProgress() 里的 openRestore
// 打开调用（原四行属性赋值 + open() 收敛为一次方法调用）。
//
// 输入（页面以绑定供给，恢复时刻现取，不提前缓存）：
//   bridge：页面 appBridge，恢复应用调用的接收方（本对话框的本职
//     操作，与 HubDeleteArticleDialog / HubAddRepoDialog 的桥接约定
//     一致：对话框自身的桥接调用走 bridge 属性，组件内不直引
//     appBridge、不写页面属性、不调页面函数）；
//   customText / customSourceLabel：自定义来源两件套（原接线体直接
//     读 textLoadPanel，页面绑定时做 || 回退：label 回退 ""）；
//   progressKeyType：非自定义来源的进度 key 类型（原接线体直接调
//     root.progressKeyType()，页面以 hubSelection.progressKey() 绑定供给，绑定随 currentSource /
//     selectedItem / 预览内容变化而更新，对话框打开期间选中项不变）。
//
// 打开（页面 hubSelection.continueLastProgress() 调用，取代原四行赋值 + open()）：
//   openRestore(source, restoreId, restoreTitle, progressInfo)：
//     把打开时才确定的 _source / _restoreId / _restoreTitle /
//     progressInfo 一次写好再 open()，与原两分支的赋值顺序一致
//     （progressInfo 与 _source 等均在 open() 之前写好）。
//
// 恢复编排与原内联接线体逐字一致（_source === "" 视为自定义，与原
// 守卫相同；custom 分支的 rp 原样透传，不做 JSON 解析——原
// launchCustom(rp) 即收字符串 rp，组件不擅自“修正”）：
//   接受恢复：custom → applySliceProgressRestore(key, true, label)
//     后发 launchCustomRequested(rp)；其余 →
//     prepareSliceProgressRestore(key, title) 后取
//     getRestoredSliceSettings() 解析并发 startFromRequestRequested；
//   重新开始：custom → applySliceProgressRestore(key, false, label)
//     后发 launchCustomRequested()（无参，与原 launchCustom() 一致）；
//     其余 → applySliceProgressRestore(key, false, title) 后发
//     launchRequested()。
// 启动分发一律发信号，由页面接线调 hubLaunchHandler（启动编排住在
// 页面实例上，组件不直引它，与 HubLaunchHandler 的信号约定一致）。
import QtQuick 2.15
import "../typing"

SliceProgressRestoreDialog {
    id: root

    // 桥接（页面以 bridge: appBridge 供给，只作恢复调用的接收方）。
    property var bridge: null
    // 自定义来源输入（页面从 textLoadPanel 转发，含 || 回退）。
    property string customText: ""
    property string customSourceLabel: ""
    // 非自定义来源的进度 key 类型（页面以 hubSelection.progressKey() 供给）。
    property string progressKeyType: ""

    // 打开时才确定的恢复上下文（页面经 openRestore 一次写好）。
    property string _source: ""
    property string _restoreId: ""
    property string _restoreTitle: ""

    // 启动分发（页面接线调 hubLaunchHandler，不在组件内直引）。
    signal launchCustomRequested(var rp)
    signal startFromRequestRequested(var settings)
    signal launchRequested()

    // 打开入口：取代原 continueLastProgress 两分支的四行赋值 + open()。
    function openRestore(source, restoreId, restoreTitle, progressInfo) {
        // ADR-725：校验在写状态/打开之前——身份只认真字符串整串，
        // progressInfo 只认对象，畸形入参不打开、不污染旧上下文。
        if (typeof source !== "string"
                || typeof restoreId !== "string" || !restoreId
                || restoreId.length > 1000000
                || typeof restoreTitle !== "string"
                || !progressInfo || typeof progressInfo !== "object"
                || (Array.isArray(progressInfo) || Object.prototype.toString.call(progressInfo) === "[object V4Sequence]")) return
        root._source = source
        root._restoreId = restoreId
        root._restoreTitle = restoreTitle.slice(0, 4096)
        root.progressInfo = progressInfo
        root.open()
    }

    onRestoreAccepted: {
        if (!root.bridge) return
        if (root._source === "" || root._source === "custom") {
            var rp = root.bridge.applySliceProgressRestore(
                root.bridge.getProgressKey("custom_text", root.customText),
                true, root.customSourceLabel)
            root.launchCustomRequested(rp)
            return
        }
        root.bridge.prepareSliceProgressRestore(
            root.bridge.getProgressKey(root.progressKeyType, root._restoreId),
            root._restoreTitle)
        var settings = {}
        try {
            var parsed = JSON.parse(root.bridge.getRestoredSliceSettings())
            if (parsed && typeof parsed === "object"
                    && !(Array.isArray(parsed) || Object.prototype.toString.call(parsed) === "[object V4Sequence]")) settings = parsed
        } catch (e) { settings = {} }
        root.startFromRequestRequested(settings)
    }

    onStartFresh: {
        if (!root.bridge) return
        if (root._source === "" || root._source === "custom") {
            root.bridge.applySliceProgressRestore(
                root.bridge.getProgressKey("custom_text", root.customText),
                false, root.customSourceLabel)
            root.launchCustomRequested()
            return
        }
        root.bridge.applySliceProgressRestore(
            root.bridge.getProgressKey(root.progressKeyType, root._restoreId),
            false, root._restoreTitle)
        root.launchRequested()
    }
}
