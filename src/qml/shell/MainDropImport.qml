import QtQuick 2.15
import "../upload"

// MainDropImport.qml — 全窗口拖放导入（ADR-842，ADR-843 扩字体，
// ADR-844 字体批量，ADR-845 扩快照预览，ADR-846 扩纯文本，
// ADR-847 文本扩认 .md/.markdown，ADR-848 字体扩认 .ttc，
// ADR-852 分发抽 routeFiles 供粘贴导入共用，ADR-853 扩认
// 仓库订阅链接 routeRepo，ADR-854 命令行文本文件同路，
// ADR-856 多文本文件导入队列，ADR-857 混合类型分组分发）
// ADR-841 的拖放区只覆盖导入文本页：应用默认停在跟打页，
// 把 .txt 拖到窗口上仍毫无反应，用户得先自己找到导入页
// 才拖得进去。本组件把同一 UploadDropArea 提升到窗口级
// （Main 的 freeContainer 覆盖全窗，含导航栏）：任意页
// 拖入可认文件，覆盖层整窗描边 + 类型图标（无提示文字，
// R2）；松手按类型分发——文本先 push 导入文本页、再调
// 桥接 loadDroppedTextFile 走既有预览回流；字体先 push
// 设置页、再调 loadDroppedFontFiles 批量入库汇总回报。两条路
// 顺序都不可换：导入页 onActiveChanged 会清表单，先激活
// 清完、后回流填预览；fontAdded 的成败只由设置页外观区
// 承接（错误行 + 字体列表），先到设置页再添加，成功看
// 见新字体、失败看见错误行，不静默。已在目标页时 push
// 快照同字体先 push 设置页再调 loadDroppedSnapshotFile 干跑
// 预览（ADR-845，只预览不写盘，状态行承接结果、合并按钮
// 记住预览文件）；已在目标页时 push 是同页早退（不触发切换），
// 表单不被清、预览直接填。push 后核对 currentPage 真到
// 了目标页才调桥接——页面创建失败时回流信号无人接收，
// 不白读文件、不把 filePath 写进隐藏的缓存页。页级
// DropArea 已移除，窗口级是唯一拖放区，不存在双触发。
// 纯文本先 push 跟打页再调 loadDroppedText（ADR-846，与
// Ctrl+V 剪贴板载文同路）：载文结果由跟打页承接，先到
// 页再载，成功直接开打、失败通知不落空。已在跟打页时
// push 同页早退，直接载入（与 Ctrl+V 同口径，替换当前
// 文本）。DropArea 不吃点击，全窗覆盖不挡按钮/输入框。
UploadDropArea {
    id: root

    // Main 注入的 NavigationView（root.navigationView 别名）。
    property var navigationView: null

    // ADR-856 文本导入队列：多文件（拖放/粘贴/命令行/
    // 单实例转发）逐个进导入页预览确认，不再只取第一
    // 个、其余静默丢弃。_textQueue 是待预览的 file://
    // 地址，_textQueueActive 表示当前预览属于队列——
    // 导入成功/取消（跳过）/读失败自动载入下一个；
    // 导入失败留在当前预览重试不推进；离开导入页
    // （表单会被 onActiveChanged 清掉）整队作废，不留
    // 悬空队列堵住下一次导入。
    property var _textQueue: []
    property bool _textQueueActive: false

    // ADR-857 混合类型分组队列：一次拖放/粘贴收下的
    // 文本+字体+快照逐组分发，不再只进首类。组序固定
    // 字体→快照→文本：字体批量入库与快照干跑预览是
    // 自动阶段（结果留在设置页承接面），文本逐个预览
    // 确认是交互阶段殿后，用户确认完正好停在导入页。
    // _groupStage 是正在走的组（"" 表示空闲），
    // _pendingGroups 是排队等候的组；已有组在走时新
    // 分组并入排队（同类合并），不打断当前阶段。
    property var _pendingGroups: []
    property string _groupStage: ""
    property bool _awaitingSnapshot: false
    // ADR-860：本轮快照阶段走批量槽（等 batch 结果信号
    // 推进）；旧桥接无批量槽时回落单份槽、等单份信号。
    // 批量在飞时手动合并的单份失败信号不误推进本阶段。
    property bool _snapshotBatch: false
    property int _stageToken: 0

    anchors.fill: parent
    z: 9999

    onTextDropped: function(text) {
        if (!appBridge
                || typeof appBridge.loadDroppedText !== "function")
            return;
        var typingPage = Qt.resolvedUrl("../pages/TypingPage.qml");
        if (root.navigationView)
            root.navigationView.push(typingPage);
        if (root.navigationView
                && root.navigationView.currentPage !== typingPage.toString())
            return;
        appBridge.loadDroppedText(text);
    }

    onGroupsDropped: function(groups) {
        root.routeGroups(groups);
    }

    onRepoDropped: function(urls) {
        root.routeRepos(urls);
    }

    // 命令行/转发文本文件（ADR-854/856）：bootstrap
    // 加载主窗口后经桥接发 file:// 地址列表，按拖放
    // 文本同路进队列逐个预览。常驻 Connections（无
    // active 守卫，启动时信号不丢）；非列表/空不动作。
    Connections {
        target: appBridge
        function onOpenTextFilesRequested(urls) {
            if (!urls || typeof urls.length !== "number"
                    || urls.length === 0)
                return;
            root.routeFiles(urls, "text");
        }
        // 命令行/转发导入分组（ADR-859）：字体/快照/
        // 文件夹展开与文本同批到达，按拖放分组分发。
        function onOpenImportGroupsRequested(groups) {
            if (!groups || typeof groups.length !== "number"
                    || groups.length === 0)
                return;
            root.routeGroups(groups);
        }
        // 队列推进三路：导入成功、取消跳过、读失败
        // （空预览）。导入失败不推进，留在当前重试。
        function onUploadResult(success, message, textId) {
            if (success === true)
                root._advanceTextQueue();
        }
        function onImportPreviewCancelled() {
            root._advanceTextQueue();
        }
        function onTextFileLoaded(preview) {
            if (typeof preview !== "string" || preview === "")
                root._advanceTextQueue();
        }
        // ADR-857：快照组等干跑预览结果（成功/失败都
        // 算走完，结果已落设置页状态行）再推进下一组。
        // ADR-860：批量走 batch 信号；单份信号只推进
        // 回落单份槽的阶段（批量在飞时手动操作的单份
        // 结果不误推进）。
        function onCharStatsSyncBatchImported(data) {
            if (root._snapshotBatch)
                root._completeSnapshotStage();
        }
        function onCharStatsSyncImported(data) {
            if (!root._snapshotBatch)
                root._completeSnapshotStage();
        }
        function onCharStatsSyncImportFailed(message) {
            if (!root._snapshotBatch)
                root._completeSnapshotStage();
        }
    }

    // 快照预览信号万一丢失，超时推进不堵死后续组。
    Timer {
        id: snapshotStageTimer
        interval: 60000
        repeat: false
        onTriggered: root._completeSnapshotStage()
    }

    // 离开导入页整队作废（见 _textQueue 注释）；路由
    // 进导入页本身不触发（currentPage 正是导入页）。
    Connections {
        target: root.navigationView
        function onCurrentPageChanged() {
            if (!root._textQueueActive || !root.navigationView)
                return;
            var uploadPage = Qt.resolvedUrl("../pages/UploadTextPage.qml");
            if (root.navigationView.currentPage !== uploadPage.toString()) {
                root._textQueue = [];
                root._textQueueActive = false;
                // ADR-857：离开导入页同样作废排队分组，
                // 不在用户走开后又把页面拽回来。
                if (root._groupStage === "text") {
                    root._groupStage = "";
                    root._pendingGroups = [];
                }
            }
        }
    }

    function _advanceTextQueue() {
        if (!root._textQueueActive)
            return;
        if (root._textQueue.length === 0) {
            root._textQueueActive = false;
            if (root._groupStage === "text") {
                root._groupStage = "";
                root._runNextGroup();
            }
            return;
        }
        var next = root._textQueue[0];
        root._textQueue = root._textQueue.slice(1);
        root._loadTextPreview(next);
    }

    function _loadTextPreview(url) {
        var uploadPage = Qt.resolvedUrl("../pages/UploadTextPage.qml");
        if (root.navigationView)
            root.navigationView.push(uploadPage);
        if (root.navigationView
                && root.navigationView.currentPage !== uploadPage.toString()) {
            root._textQueue = [];
            root._textQueueActive = false;
            if (root._groupStage === "text") {
                root._groupStage = "";
                root._pendingGroups = [];
            }
            return;
        }
        appBridge.loadDroppedTextFile(url);
    }

    // 仓库订阅链接分发（拖放与粘贴共用，ADR-853；ADR-864
    // 多链接）：先 push 载文页（添加订阅对话框的承接页，
    // 对话框随页面创建、其 Connections 才在位）、核对
    // currentPage、再逐个请桥接发 openAddRepoRequested
    // 预填预览——对话框已打开时后续链接进其确认队列
    // （HubAddRepoDialog._urlQueue），逐个确认/取消跳过。
    // 顺序与 routeFiles 同理：信号先于页面创建发出会
    // 无人接收。不自动订阅——确认与信任门仍归用户。
    function routeRepos(urls) {
        if (!appBridge
                || typeof appBridge.requestOpenAddRepo !== "function"
                || !urls || typeof urls.length !== "number")
            return;
        var hubPage = Qt.resolvedUrl("../pages/TextLoadHubPage.qml");
        if (root.navigationView)
            root.navigationView.push(hubPage);
        if (root.navigationView
                && root.navigationView.currentPage !== hubPage.toString())
            return;
        for (var i = 0; i < urls.length && i < 20; i++)
            appBridge.requestOpenAddRepo(urls[i]);
    }

    function routeRepo(url) {
        root.routeRepos([url]);
    }

    // 分组规范化（ADR-857）：只认 text/font/snapshot，
    // 同类合并、空组丢弃，单组封顶与分类口径一致
    // （文本 40 队列总长、字体 100 单次入库、快照 20
    // 批量预览 ADR-860）；组序固定字体→快照→文本（自动
    // 阶段先行、交互阶段殿后，见 _pendingGroups）。
    function _normalizeGroups(groups) {
        var caps = { "font": 100, "snapshot": 20, "text": 40, "repo": 20 };
        var merged = {};
        if (!groups || typeof groups.length !== "number")
            return [];
        for (var i = 0; i < groups.length; i++) {
            var group = groups[i];
            if (!group || !(group.kind in caps)
                    || !group.urls
                    || typeof group.urls.length !== "number")
                continue;
            if (!merged[group.kind])
                merged[group.kind] = [];
            var bucket = merged[group.kind];
            for (var j = 0; j < group.urls.length; j++) {
                if (bucket.length >= caps[group.kind])
                    break;
                if (typeof group.urls[j] === "string"
                        && group.urls[j] !== "")
                    bucket.push(group.urls[j]);
            }
        }
        var ordered = [];
        // ADR-863：repo 组殿后——字体/快照自动阶段与文本
        // 逐个预览确认都走完，才打开添加订阅对话框预填
        // 预览（交互阶段最后，不自动订阅）。
        var priority = ["font", "snapshot", "text", "repo"];
        for (var k = 0; k < priority.length; k++) {
            var kind = priority[k];
            if (merged[kind] && merged[kind].length > 0)
                ordered.push({ kind: kind, urls: merged[kind] });
        }
        return ordered;
    }

    // 混合类型分组分发（拖放与粘贴共用，ADR-857）：
    // 逐组先 push 承接页、核对 currentPage、再调桥接，
    // 顺序与理由见文件头。已有组在走时新分组排队
    // （同类合并进排队组），当前阶段走完自动推进。
    function routeGroups(groups) {
        var incoming = root._normalizeGroups(groups);
        if (incoming.length === 0)
            return;
        if (root._groupStage !== "") {
            root._pendingGroups = root._normalizeGroups(
                root._pendingGroups.concat(incoming));
            return;
        }
        root._pendingGroups = incoming;
        root._runNextGroup();
    }

    // 单类型分发（ADR-852 旧入口）：命令行/转发文本与
    // 粘贴单类走同一分组队列，不另写一份路由。
    function routeFiles(urls, kind) {
        root.routeGroups([{ kind: kind, urls: urls }]);
    }

    function _runNextGroup() {
        while (root._groupStage === ""
                && root._pendingGroups.length > 0) {
            var group = root._pendingGroups[0];
            root._pendingGroups = root._pendingGroups.slice(1);
            if (group.kind === "font")
                root._stageFont(group.urls);
            else if (group.kind === "snapshot")
                root._stageSnapshot(group.urls);
            else if (group.kind === "repo")
                root.routeRepos(group.urls);
            else
                root._stageText(group.urls);
        }
    }

    function _pushSettingsPage() {
        var settingsPage = Qt.resolvedUrl("../pages/SettingsPage.qml");
        if (root.navigationView)
            root.navigationView.push(settingsPage);
        return !root.navigationView
            || root.navigationView.currentPage
                === settingsPage.toString();
    }

    // 字体组：批量入库同步完成（fontAdded 汇总已发），
    // 不占阶段等待；桥接缺失/页面没到只跳过本组，
    // 不连累排队的其他组。
    function _stageFont(urls) {
        if (!appBridge
                || typeof appBridge.loadDroppedFontFiles !== "function")
            return;
        if (!root._pushSettingsPage())
            return;
        appBridge.loadDroppedFontFiles(urls);
    }

    // 快照组：批量干跑预览异步（ADR-860，至多 20 份
    // 一次派发、逐份结果回齐），等 batch 结果信号（或
    // 超时）推进。派发被拒（已有导入在飞/文件不认）
    // 立即推进，不等一个永远不会来的信号。旧桥接无
    // 批量槽时回落单份槽只预览第一份（旧口径）。
    function _stageSnapshot(urls) {
        if (!appBridge
                || (typeof appBridge.loadDroppedSnapshotFiles !== "function"
                    && typeof appBridge.loadDroppedSnapshotFile !== "function"))
            return;
        if (!root._pushSettingsPage())
            return;
        root._groupStage = "snapshot";
        root._awaitingSnapshot = true;
        root._snapshotBatch =
            typeof appBridge.loadDroppedSnapshotFiles === "function";
        root._stageToken++;
        var token = root._stageToken;
        snapshotStageTimer.restart();
        var accepted = root._snapshotBatch
            ? appBridge.loadDroppedSnapshotFiles(urls)
            : appBridge.loadDroppedSnapshotFile(urls[0]);
        if (accepted !== true && root._awaitingSnapshot
                && root._stageToken === token) {
            root._awaitingSnapshot = false;
            root._snapshotBatch = false;
            root._groupStage = "";
            snapshotStageTimer.stop();
        }
    }

    function _completeSnapshotStage() {
        if (!root._awaitingSnapshot)
            return;
        root._awaitingSnapshot = false;
        root._snapshotBatch = false;
        snapshotStageTimer.stop();
        if (root._groupStage !== "snapshot")
            return;
        root._groupStage = "";
        // 预览期间用户已离开设置页：作废排队分组，
        // 不把页面拽回来（与离开导入页作废同口径）。
        var settingsPage = Qt.resolvedUrl("../pages/SettingsPage.qml");
        if (root.navigationView
                && root._pendingGroups.length > 0
                && root.navigationView.currentPage
                    !== settingsPage.toString()) {
            root._pendingGroups = [];
            return;
        }
        root._runNextGroup();
    }

    // 文本组：进 ADR-856 队列逐个预览，队列排空
    // （_advanceTextQueue）时推进下一组。
    function _stageText(urls) {
        if (!appBridge
                || typeof appBridge.loadDroppedTextFile !== "function")
            return;
        if (root._textQueueActive) {
            var room = 40 - root._textQueue.length;
            if (room > 0)
                root._textQueue = root._textQueue.concat(
                    urls.slice(0, room));
            return;
        }
        root._groupStage = "text";
        root._textQueueActive = true;
        root._textQueue = urls.slice(1, 40);
        root._loadTextPreview(urls[0]);
    }
}
