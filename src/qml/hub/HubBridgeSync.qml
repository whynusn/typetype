// HubBridgeSync.qml — 载文中心桥接同步接线子系统（Phase 4-part17）
// 从 TextLoadHubPage.qml 抽出：页面第一组 AppBridge Connections（以
// root.active 为开关的本地/练单器同步接线，12 个处理器）整体迁入，
// 行为逐字保留。组件不直接碰 appBridge / 页面属性 / 面板实例，
// 一律发信号，由 TextLoadHubPage 接信号后执行（与 HubLaunchHandler、
// TypingBridgeSync 不直引业务对象的惯例一致）。
//
// 调用方供给（页面以绑定供给，信号到达时现取，不提前缓存）：
//   bridge：页面 appBridge，只作 Connections target，不调其方法；
//     桥接调用（如删除/重命名成功后的 loadLocalArticles）一律在页面
//     信号接线里执行，组件内不调 bridge 方法。
//   active：页面 root.active，既是 Connections 的 enabled 开关，也
//     是各处理器内原 `if (root.active ...)` 守卫的等价条件（原块
//     本就双重守卫，逐字保留，不合并——enabled 为假时处理器根本不
//     分发，处理器内守卫是无害的第二道，与原语义一致）。
//   currentSource：页面 root.currentSource，列表/预览类处理器只在
//     对应来源时动作（本地与练单器各守各的来源，不可合并）。
//   selectedItem：页面 root.selectedItem，只用于段加载成功时标题回
//     退（段自带 title 时用段标题，否则取 SrcBehav 标题函数）。
//
// 信号与原内联实现一一对应（发射即原执行，页面接线同步执行；
// 两处原体逐字相同的处理器合并为一路信号，合并点已注明）：
//   localArticlesLoadedRequested(articles)：本地文章列表到达——接线
//     调 hubSelection.syncToCurrentList 并清 errorMessage 与 localListError。
//   localArticlesFailedRequested(message)：本地文章列表失败——接线
//     写 errorMessage 与 localListError、清 statusMessage。
//   trainersLoadedRequested(trainers)：练单器词库列表到达——接线调
//     hubSelection.syncToCurrentList 并清 trainerListError（必须走统一整形：
//     原样塞 bridge 原始数据时列表项没有 title/subtitle/raw 三件套，
//     ListModel.append 遇 undefined 成员会警告且不建 role，导致后续
//     itemClicked 取到的 raw 为空，词库点了没反应；整形仍在页面的
//     hubSelection.syncToCurrentList 里，组件只转发原始数据）。
//   trainersFailedRequested(message)：练单器词库列表失败——接线清
//     trainerItems 并写 trainerListError。
//   segmentLoadedRequested(title)：段加载成功（本地段与练单器段两
//     路原体除标题回退函数外逐字相同，合并为一路；标题已在组件内
//     解析：段自带 title 用段标题，否则本地段用 articleTitle、练单
//     器段用 trainerTitle）——接线写“已载入：标题”与清 errorMessage。
//   segmentFailedRequested(message)：段加载失败（本地段与练单器段
//     两路原体逐字相同，合并为一路）——接线写 errorMessage。
//   previewLoadedRequested(content)：内容预览到达（本地与练单器两
//     路原体除来源守卫外逐字相同，合并为一路；content 已在组件内
//     做 `|| ""` 归一化）——接线写 previewContent 并写 hasProgress = hubSelection.checkProgress()。
//   localArticleMutationRequested(success, message)：本地文章删除与
//     重命名成功/失败回流（两路原体逐字相同，合并为一路）——接线在
//     成功时写 statusMessage、清 errorMessage 并调 loadLocalArticles，
//     失败时写 errorMessage。
//
// 不做：常驻联邦 Connections（不依赖 root.active，含 federatedContentLoading
// 清理与跨页面失败回流）与 addRepoDialog 内的订阅 Connections 仍留在
// 页面，它们不是本组“active 开关的本地/练单器同步”接线，下一轮再评估。
import QtQuick 2.15
import "../helpers/TextSourceBehaviors.js" as SrcBehav

Item {
    id: root

    // 同步源：TextLoadHubPage 的 appBridge，由页面以 bridge: appBridge
    // 供给（id 作用域内前向引用，实例化顺序不影响绑定）；只作
    // Connections target，不调其方法。
    property var bridge: null

    // 开关：页面以 root.active 供给（见文件头 active 说明）。
    property bool active: false

    // 来源守卫：页面以 root.currentSource 供给。
    property string currentSource: ""

    // 段标题回退输入：页面以 root.selectedItem 供给。
    property var selectedItem: null

    // 列表到达 / 失败（调用方调 hubSelection.syncToCurrentList 与属性写入）。
    signal localArticlesLoadedRequested(var articles)
    signal localArticlesFailedRequested(string message)
    signal trainersLoadedRequested(var trainers)
    signal trainersFailedRequested(string message)

    // 段加载成功 / 失败（调用方写状态消息与 errorMessage）。
    signal segmentLoadedRequested(string title)
    signal segmentFailedRequested(string message)

    // 内容预览到达（调用方写 previewContent 并写 hasProgress = hubSelection.checkProgress()）。
    signal previewLoadedRequested(string content)
    signal previewFailedRequested(string message)  // ADR-634

    // 本地文章删除 / 重命名回流（调用方按 success 分支执行）。
    signal localArticleMutationRequested(bool success, string message)

    Connections {
        target: root.bridge
        enabled: root.active

        // ADR-725：畸形列表回包整路丢弃（不清旧列表），文案只认
        // 真字符串，success 只认 ===true（"false" 不冒充成功）。
        function onLocalArticlesLoaded(articles) {
            if (root.active && root.currentSource === "local"
                    && (Array.isArray(articles) || Object.prototype.toString.call(articles) === "[object V4Sequence]")) {
                root.localArticlesLoadedRequested(articles.slice(0, 20000));
            }
        }
        function onLocalArticlesLoadFailed(message) {
            if (root.active && root.currentSource === "local") {
                root.localArticlesFailedRequested(
                    typeof message === "string" ? message : "");
            }
        }
        function onTrainersLoaded(trainers) {
            if (root.active && root.currentSource === "trainer"
                    && (Array.isArray(trainers) || Object.prototype.toString.call(trainers) === "[object V4Sequence]")) {
                root.trainersLoadedRequested(trainers.slice(0, 20000));
            }
        }
        function onTrainersLoadFailed(message) {
            if (root.active && root.currentSource === "trainer") {
                root.trainersFailedRequested(
                    typeof message === "string" ? message : "");
            }
        }
        function onLocalArticleSegmentLoaded(segment) {
            if (root.active) {
                if (!segment || typeof segment.title !== "string") segment = null;
                var title = segment && segment.title ? segment.title : SrcBehav.articleTitle(root.selectedItem);
                root.segmentLoadedRequested(title);
            }
        }
        function onLocalArticleSegmentLoadFailed(message) {
            if (root.active) {
                if (typeof message !== "string") message = "";
                root.segmentFailedRequested(message);
            }
        }
        function onLocalArticlePreviewLoaded(content) {
            if (!root.active || root.currentSource !== "local") return;
            if (typeof content !== "string") content = "";
            root.previewLoadedRequested(content || "");
        }
        function onTrainerPreviewLoaded(content) {
            if (!root.active || root.currentSource !== "trainer") return;
            if (typeof content !== "string") content = "";
            root.previewLoadedRequested(content || "");
        }
        function onLocalArticlePreviewFailed(message) {
            if (!root.active || root.currentSource !== "local") return;
            root.previewFailedRequested(
                typeof message === "string" && message
                    ? message : qsTr("加载文章预览失败"));
        }
        function onTrainerPreviewFailed(message) {
            if (!root.active || root.currentSource !== "trainer") return;
            root.previewFailedRequested(
                typeof message === "string" && message
                    ? message : qsTr("加载词库预览失败"));
        }
        function onLocalArticleDeleted(success, message) {
            if (root.active) {
                success = success === true;
                if (typeof message !== "string") message = "";
                root.localArticleMutationRequested(success, message);
            }
        }
        function onLocalArticleRenamed(success, message) {
            if (root.active) {
                success = success === true;
                if (typeof message !== "string") message = "";
                root.localArticleMutationRequested(success, message);
            }
        }
        function onTrainerSegmentLoaded(segment) {
            if (root.active) {
                if (!segment || typeof segment.title !== "string") segment = null;
                var title = segment && segment.title ? segment.title : SrcBehav.trainerTitle(root.selectedItem);
                root.segmentLoadedRequested(title);
            }
        }
        function onTrainerSegmentLoadFailed(message) {
            if (root.active) {
                if (typeof message !== "string") message = "";
                root.segmentFailedRequested(message);
            }
        }
    }
}
