import QtQuick 2.15
import QtQuick.Window 2.15

// MainPasteImport.qml — 全窗口 Ctrl+V 粘贴导入（ADR-852 文件，
// ADR-853 仓库订阅链接，ADR-857 混合类型分组）
// 拖放线（ADR-841–848）与粘贴文本文件（ADR-849）之后剩的
// 对称缺口：在文件管理器复制字体/快照后 Ctrl+V，此前跟打页
// 只明说拒绝、其他页毫无反应，用户得改用拖放或文件对话框。
// 本组件与 MainDropImport 对称：任意页 Ctrl+V 粘贴可认文件
// 按拖放同路分发（routeFiles 先 push 承接页再调桥接）——
// 字体批量进设置页汇总回报、快照进设置页干跑预览（零写盘）、
// 文本文件在非跟打页进导入页预览；跟打页粘贴文本/纯文本
// 仍走 loadTextFromClipboard 直接载文（ADR-849 不变）。
// 焦点守卫：可编辑文本项（有 paste/cursorPosition 且非
// readOnly）聚焦时快捷键禁用，原生粘贴归输入框（探针实证
// TextField 粘贴不被劫持）；跟打输入区（objectName
// typingInput）同理不靠本快捷键——TextArea 的 Paste
// shortcut-override 先于 Shortcut，Ctrl+V 由 LowerPane
// 接 loadTextFromClipboard，桥接 peek 到字体/快照改发
// clipboardImportRequested 信号，本组件 Connections 承接
// 路由。剪贴板是纯文本/不可认文件且不在跟打页时不动作
// （按钮上 Ctrl+V 本就无事发生，不弹错误惊动用户）。
// ADR-853：整串是仓库订阅地址时任意页进添加订阅对话框
// 预填预览（跟打页经桥接 clipboardImportRequested 的
// "repo" 分流、非跟打页经 clipboardRepoUrl peek），与
// 拖入仓库链接同路，不自动订阅。
Item {
    id: root

    // Main 注入的 NavigationView 与拖放分发组件。
    property var navigationView: null
    property var dropImport: null

    function _editableFocus() {
        var win = Window.window;
        var item = win ? win.activeFocusItem : null;
        if (!item)
            return false;
        return typeof item.paste === "function"
            && typeof item.cursorPosition === "number"
            && item.readOnly !== true;
    }

    function _onTypingPage() {
        if (!root.navigationView)
            return false;
        var typingPage = Qt.resolvedUrl("../pages/TypingPage.qml");
        return root.navigationView.currentPage === typingPage.toString();
    }

    function _route(urls, kind) {
        if (!root.dropImport)
            return;
        if (kind === "repo") {
            // ADR-864：多链接整组进确认队列，不只取第一个。
            if (typeof root.dropImport.routeRepos === "function"
                    && urls && urls.length > 0)
                root.dropImport.routeRepos(urls);
            return;
        }
        // ADR-857：混合分组载荷是 [{kind, urls}]，
        // 整组交 routeGroups 逐组分发，不只进首类。
        if (kind === "mixed") {
            if (typeof root.dropImport.routeGroups === "function")
                root.dropImport.routeGroups(urls);
            return;
        }
        if (typeof root.dropImport.routeFiles === "function")
            root.dropImport.routeFiles(urls, kind);
    }

    // 非跟打输入区聚焦时的 Ctrl+V（窗口级 Shortcut）：
    // 先向桥接 peek 分类再决定路由。跟打页（焦点在按钮等
    // 非编辑项）与既有 Keys 冒泡口径一致走载文路，字体/
    // 快照由桥接信号转回本组件路由。
    function handlePaste() {
        if (!appBridge
                || typeof appBridge.clipboardImportFiles !== "function")
            return;
        var hit = appBridge.clipboardImportFiles();
        var groups = hit && hit.groups ? hit.groups : [];
        // ADR-857：可认文件全部分组收下。单个文本文件
        // 在跟打页仍直接载文（ADR-849）；混合类型/多个
        // 文本/字体/快照整组分发（字体批量、快照预览、
        // 文本逐个预览确认），不再只进首类/首个。
        var singleText = groups.length === 1
            && groups[0].kind === "text"
            && groups[0].urls && groups[0].urls.length === 1;
        if (groups.length > 0 && !singleText) {
            root._route(groups, "mixed");
            return;
        }
        if (root._onTypingPage()) {
            if (typeof appBridge.loadTextFromClipboard === "function")
                appBridge.loadTextFromClipboard();
            return;
        }
        if (singleText) {
            root._route(groups[0].urls, "text");
            return;
        }
        // ADR-853/864：非跟打页粘贴仓库订阅地址（多行
        // 多链接同理）进添加订阅对话框逐个确认；其余
        // 纯文本照旧不动作。旧桥接无多串槽时回落单串。
        if (typeof appBridge.clipboardRepoUrls === "function") {
            var repoUrls = appBridge.clipboardRepoUrls();
            if (repoUrls && typeof repoUrls.length === "number"
                    && repoUrls.length > 0)
                root._route(repoUrls, "repo");
        } else if (typeof appBridge.clipboardRepoUrl === "function") {
            var repoUrl = appBridge.clipboardRepoUrl();
            if (typeof repoUrl === "string" && repoUrl !== "")
                root._route([repoUrl], "repo");
        }
    }

    Shortcut {
        sequence: "Ctrl+V"
        context: Qt.WindowShortcut
        enabled: !root._editableFocus()
        onActivated: root.handlePaste()
    }

    Shortcut {
        sequence: "Meta+V"
        context: Qt.WindowShortcut
        enabled: !root._editableFocus()
        onActivated: root.handlePaste()
    }

    // 跟打输入区 Ctrl+V 桥接分流（ADR-852）：字体/快照不
    // 载文，信号到此按拖放同路进设置页。
    Connections {
        target: appBridge
        enabled: appBridge !== null
        function onClipboardImportRequested(kind, urls) {
            root._route(urls, kind);
        }
    }
}
