import QtQuick 2.15
import "../upload"

// MainDropImport.qml — 全窗口拖放导入（ADR-842，ADR-843 扩字体，
// ADR-844 字体批量，ADR-845 扩快照预览，ADR-846 扩纯文本，
// ADR-847 文本扩认 .md/.markdown，ADR-848 字体扩认 .ttc，
// ADR-852 分发抽 routeFiles 供粘贴导入共用，ADR-853 扩认
// 仓库订阅链接 routeRepo，ADR-854 命令行文本文件同路）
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

    onFilesDropped: function(urls, kind) {
        root.routeFiles(urls, kind);
    }

    onRepoDropped: function(url) {
        root.routeRepo(url);
    }

    // 命令行文本文件（ADR-854）：bootstrap 加载主窗口
    // 后经桥接发 file:// 地址，按拖放文本同路 push
    // 导入页填预览。常驻 Connections（无 active 守卫，
    // 启动时信号不丢）；地址非串/空不动作。
    Connections {
        target: appBridge
        function onOpenTextFileRequested(url) {
            if (typeof url !== "string" || url === "")
                return;
            root.routeFiles([url], "text");
        }
    }

    // 仓库订阅链接分发（拖放与粘贴共用，ADR-853）：先
    // push 载文页（添加订阅对话框的承接页，对话框随页面
    // 创建、其 Connections 才在位）、核对 currentPage、
    // 再请桥接发 openAddRepoRequested 预填预览。顺序与
    // routeFiles 同理：信号先于页面创建发出会无人接收。
    // 不自动订阅——对话框里确认与信任门仍归用户。
    function routeRepo(url) {
        if (!appBridge
                || typeof appBridge.requestOpenAddRepo !== "function")
            return;
        var hubPage = Qt.resolvedUrl("../pages/TextLoadHubPage.qml");
        if (root.navigationView)
            root.navigationView.push(hubPage);
        if (root.navigationView
                && root.navigationView.currentPage !== hubPage.toString())
            return;
        appBridge.requestOpenAddRepo(url);
    }

    // 按类型分发导入（拖放与粘贴共用，ADR-852）：先 push
    // 承接页、核对 currentPage、再调桥接，顺序与理由见
    // 文件头。MainPasteImport 的 Ctrl+V 文件导入走同一路，
    // 不另写一份路由。
    function routeFiles(urls, kind) {
        if (kind === "snapshot") {
            if (!appBridge
                    || typeof appBridge.loadDroppedSnapshotFile !== "function")
                return;
            var snapshotSettingsPage = Qt.resolvedUrl("../pages/SettingsPage.qml");
            if (root.navigationView)
                root.navigationView.push(snapshotSettingsPage);
            if (root.navigationView
                    && root.navigationView.currentPage !== snapshotSettingsPage.toString())
                return;
            appBridge.loadDroppedSnapshotFile(urls[0]);
            return;
        }
        if (kind === "font") {
            if (!appBridge
                    || typeof appBridge.loadDroppedFontFiles !== "function")
                return;
            var settingsPage = Qt.resolvedUrl("../pages/SettingsPage.qml");
            if (root.navigationView)
                root.navigationView.push(settingsPage);
            if (root.navigationView
                    && root.navigationView.currentPage !== settingsPage.toString())
                return;
            appBridge.loadDroppedFontFiles(urls);
            return;
        }
        if (!appBridge
                || typeof appBridge.loadDroppedTextFile !== "function")
            return;
        var uploadPage = Qt.resolvedUrl("../pages/UploadTextPage.qml");
        if (root.navigationView)
            root.navigationView.push(uploadPage);
        if (root.navigationView
                && root.navigationView.currentPage !== uploadPage.toString())
            return;
        appBridge.loadDroppedTextFile(urls[0]);
    }
}
