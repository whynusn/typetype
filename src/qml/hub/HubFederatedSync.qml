// HubFederatedSync.qml — 载文中心常驻联邦接线子系统（Phase 4-part18）
// 从 TextLoadHubPage.qml 抽出：页面第二组 AppBridge Connections（不依赖
// root.active 的常驻联邦接线，7 个处理器；ADR-456 删 H3 后联邦条目加载
// 状态变化一路不再转发，见下）整体迁入，行为逐字保留。
// 与 HubBridgeSync 的区别：本组没有 enabled 开关——联邦条目载文后 hub
// 可能已被 push 到 TypingPage，root.active 为 false，若加开关，
// textLoaded 落地信号会被守卫丢弃，载入跟打按钮的 busy 状态无法清除。
// 组件不直接碰 appBridge / 页面属性 / 面板实例 / 超时定时器，
// 一律发信号，由 TextLoadHubPage 接信号后执行（与 HubLaunchHandler、
// HubBridgeSync 不直引业务对象的惯例一致）。
//
// 调用方供给（页面以绑定供给）：
//   bridge：页面 appBridge，只作 Connections target，不调其方法；
//     超时定时器停止、面板 errorText 写入、属性写入与列表整形一律在
//     页面信号接线里执行，组件内不碰它们。
//
// 信号与原内联实现一一对应（发射即原执行，页面接线同步执行；
// 处理器体逐字搬运到页面接线，组件只做转发，不合并、不改守卫）：
//   textLoadedRequested()：联邦条目载文完成（segmented/inline 均直发
//     textLoaded）——接线停超时定时器并清 federatedContentLoading。
//   textLoadFailedRequested(message)：联邦载文失败——接线在
//     federatedContentLoading 为真时停超时定时器、清 busy、写
//     errorMessage 并清 statusMessage（busy 为假时原体不动作）。
//   federatedEntriesLoadingChangedRequested()：联邦条目加载状态变化
//     ——ADR-456（R2）删 H3：接线不再写“正在加载条目…”状态，加载态由
//     左栏 RepoEntriesPanel 的 BusyIndicator 表达；该信号唯一的消费
//     就是 H3 的状态写入，故信号与转发一路整体移除（不是留空接线），
//     处理器由 8 个减为 7 个。
//   wenlaiLoadFailedRequested(message)：晴发文即时源失败回流——接线
//     经 HubSourceStack.setWenlaiError 写面板 errorText（Phase 4-part25
//     起左栏面板迁入该组件，面板 id 不再对外可见；载文落在 TypingPage，
//     失败原因要留存在来源面板上，用户回到 hub 时能看到）。
//   aiTextFailedRequested(message)：AI 即时源失败回流——接线经
//     HubSourceStack.setAiError 写面板 errorText（同上）。
//   federatedEntriesLoadFailedRequested(message)：联邦条目加载失败——
//     接线写 reposEntriesError、清 statusMessage、停超时定时器并清
//     federatedContentLoading。
//   federatedSourceStatusChangedRequested(authority, status)：源级刷新
//     结果——接线只更新该源组健康状态，绝不写 reposEntriesError
//     （否则单源失败会用错误页盖掉整个开源文库列表）；当前处于开源
//     文库且该源失败时写“源刷新失败，正在显示缓存快照”状态消息。
//   federatedEntriesLoadedRequested(entries)：联邦条目到达（同步快照
//     显示 + 后台 revalidate 完成都走这里）——接线总是更新数据并清
//     reposEntriesError，状态消息仅在当前处于开源文库时写入，避免
//     后台刷新结果覆盖其他 tab 的状态消息。
//
// 不做：addRepoDialog 内的订阅 Connections 仍留在页面，它们不是本组
// 常驻联邦接线，下一轮再评估；不改守卫与时序（无 enabled 开关、
// 失败处理器内的 federatedContentLoading 守卫、条目加载状态的桥接
// 属性守卫、源级失败不盖全局错误页的语义均不变）。
import QtQuick 2.15

Item {
    id: root

    // 同步源：TextLoadHubPage 的 appBridge，由页面以 bridge: appBridge
    // 供给（id 作用域内前向引用，实例化顺序不影响绑定）；只作
    // Connections target，不调其方法。
    property var bridge: null

    // 联邦条目载文完成 / 失败（调用方停超时定时器并清 busy）。
    signal textLoadedRequested()
    signal textLoadFailedRequested(string message)

    // 即时源失败回流（调用方写对应面板的 errorText）。
    signal wenlaiLoadFailedRequested(string message)
    signal aiTextFailedRequested(string message)

    // 联邦条目加载失败（调用方写 reposEntriesError 并清 busy）。
    signal federatedEntriesLoadFailedRequested(string message)

    // 源级刷新结果（调用方只更新该源组健康状态）。
    signal federatedSourceStatusChangedRequested(string authority, var status)

    // 联邦条目到达（调用方更新数据，repos 时才写状态消息）。
    signal federatedEntriesLoadedRequested(var entries)

    Connections {
        target: root.bridge

        function onTextLoaded(text, textId, sourceLabel) {
            /* 联邦条目载文完成（segmented/inline 均直发 textLoaded），清除载文 busy 状态 */
            root.textLoadedRequested();
        }
        function onTextLoadFailed(message) {
            /* 联邦载文失败：清除 busy 状态 */
            if (typeof message !== "string") message = "";
            root.textLoadFailedRequested(message);
        }
        // 即时源失败回流：载文落在 TypingPage，失败原因要留存在来源面板上，
        // 用户回到 hub 时能看到（再次发起时由面板自行清空）。
        function onWenlaiLoadFailed(message) {
            if (typeof message !== "string") message = "";
            root.wenlaiLoadFailedRequested(message);
        }
        function onAiTextFailed(message) {
            if (typeof message !== "string") message = "";
            root.aiTextFailedRequested(message);
        }
        function onRegistryFederatedEntriesLoadFailed(message) {
            if (typeof message !== "string") message = "";
            root.federatedEntriesLoadFailedRequested(message);
        }
        function onFederatedSourceStatusChanged(authority, status) {
            if (typeof authority !== "string" || !authority) return
            if (!status || typeof status !== "object"
                    || (Array.isArray(status) || Object.prototype.toString.call(status) === "[object V4Sequence]")) status = {}
            /* 源级刷新结果：只更新该源组健康状态，绝不写 reposEntriesError
               （否则单源失败会用错误页盖掉整个开源文库列表） */
            root.federatedSourceStatusChangedRequested(authority, status);
        }
        function onRegistryFederatedEntriesLoaded(entries) {
            // ADR-725：畸形条目回包整路丢弃，不清旧列表。
            if (!(Array.isArray(entries) || Object.prototype.toString.call(entries) === "[object V4Sequence]")) return
            entries = entries.slice(0, 20000)
            /* 同步快照显示 + 后台 revalidate 完成都走这里。数据总是更新
               （保持最新存储），状态消息仅在当前处于开源文库时写入，
               避免后台刷新结果覆盖其他 tab 的状态消息 */
            root.federatedEntriesLoadedRequested(entries);
        }
    }
}
