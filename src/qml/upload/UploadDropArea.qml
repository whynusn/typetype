import QtQuick 2.15
import RinUI

// UploadDropArea.qml — 文件拖放区（ADR-841，ADR-842 提升窗口级，
// ADR-843 扩认字体，ADR-844 字体批量，ADR-845 扩认快照，
// ADR-846 扩认纯文本，ADR-847 扩认 .md/.markdown，
// ADR-848 字体扩认 .ttc，ADR-853 扩认仓库订阅链接）
// 此前导入本地文本只有「从文件导入」按钮一条路：把 .txt 从文件
// 管理器拖到窗口上毫无反应（全仓无 DropArea）。本组件由
// shell/MainDropImport 覆盖整个窗口：拖入可认文件时整窗描边 +
// 半透明填充 + 居中图标（布局自己会说话，不加提示文字，R2；
// 图标随文件类型切换——.txt 文档图标、.ttf/.otf/.ttc 字体图标，
// 拖进来的是什么一眼看清）；松手只发 filesDropped 信号
// （urls + kind），MainDropImport 按类型分发：文本跳导入页调
// appBridge.loadDroppedTextFile 走预览回流，字体跳设置页调
// loadDroppedFontFiles 走批量入库汇总回报；快照（.json）
// 跳设置页调 loadDroppedSnapshotFile 只做干跑预览、不写盘
// （合并/恢复都是写操作，拖放不替用户决定，ADR-845）；
// 纯文本（浏览器/编辑器选中文字）发 textDropped，跳跟打页
// 调 loadDroppedText 与 Ctrl+V 剪贴板载文同路（ADR-846）。
// 文本认 .txt/.md/.markdown（ADR-847，与导入对话框过滤器
// 同口径，Markdown 本就是纯文本，标记原样保留、预览可见）。
// 类型由列表里第一个可认文件决定（混合拖入按用户排列顺序）；
// 字体是库条目、彼此独立，同批字体全部导入，覆盖层图标
// 角标显示个数（>1 时），松手前就知道会收几个；文本同批
// 全收进导入队列逐个预览确认（ADR-856，至多 20 个，角标
// 同显个数），不再只取第一个、其余静默丢弃。
// 非 .txt/.md/.markdown/.ttf/.otf/.ttc/.json 且无纯文本在 onEntered 就拒绝，
// 光标显示禁止，不进 onDropped、不弹错误通知。带
// uri-list 的拖拽只认文件与仓库订阅链接（ADR-853：
// 浏览器拖入的 GitHub 仓库主页/Gitee/GitLab 文件页/
// manifest 地址经桥接 classifyRepoUrl 判定，规范化口径
// 单点在后端 ott_sdk；发 repoDropped 进添加订阅对话框
// 预填预览，不自动订阅）；普通链接/图片（uri-list 是
// https、text/plain 是地址）仍不把地址当正文载入。
// 纯文本整串是仓库地址（选中地址文字拖入）同理认 repo，
// 先于 plain 判定。
// DropArea 不吃鼠标点击，覆盖全窗不挡按钮/输入框。
DropArea {
    id: root

    signal filesDropped(var urls, string kind)
    signal textDropped(string text)
    signal repoDropped(string url)

    // 当前拖入的类型（"text"/"font"/"snapshot"/"plain"/"repo"/""）与个数，
    // 驱动覆盖层图标与角标；entered 时定、exited/dropped 时清。
    property string _dragKind: ""
    property int _dragCount: 0

    keys: ["text/uri-list", "text/plain"]

    function _droppableFiles(drag) {
        if (!drag.hasUrls)
            return null;
        // 取 uri-list 编码原文交给桥接 unquote 还原：drag.urls
        // 的 toString() 会解码 %20 等转义，空格/# 等字符在
        // URL 串里再解析容易变形。
        var lines = drag.getDataAsString("text/uri-list").split(/\r?\n/);
        var kind = "";
        var urls = [];
        for (var i = 0; i < lines.length; i++) {
            var url = lines[i].trim();
            if (!/^file:/i.test(url))
                continue;
            var fileKind = "";
            if (/\.(txt|md|markdown)$/i.test(url))
                fileKind = "text";
            else if (/\.(ttf|otf|ttc)$/i.test(url))
                fileKind = "font";
            else if (/\.json$/i.test(url))
                fileKind = "snapshot";
            else
                continue;
            if (kind === "") {
                kind = fileKind;
                urls.push(url);
            } else if (fileKind === kind
                    && (kind === "font" || kind === "text")) {
                // ADR-844 同批字体全部收；ADR-856 文本同批
                // 全收进队列（至多 20 个，角标显实际个数）。
                if (kind === "text" && urls.length >= 20)
                    continue;
                urls.push(url);
            }
        }
        if (kind === "")
            return null;
        return { urls: urls, kind: kind };
    }

    // ADR-853：仓库订阅链接判定经桥接（口径单点在后端
    // ott_sdk.classify_repo_subscription_url）；桥接缺失/
    // 回包非串一律不认，拖放行为回落 ADR-852 之前。
    function _repoUrl(candidate) {
        if (!appBridge
                || typeof appBridge.classifyRepoUrl !== "function")
            return "";
        var normalized = appBridge.classifyRepoUrl(candidate);
        return typeof normalized === "string" ? normalized : "";
    }

    function _dropHit(drag) {
        var files = root._droppableFiles(drag);
        if (files !== null)
            return files;
        if (drag.hasUrls) {
            // ADR-853：uri-list 里第一个可订阅的仓库链接认
            // repo（浏览器拖链接）；其余链接/图片/不可认
            // 文件照 ADR-846 拒绝，不回落纯文本——
            // text/plain 里是地址，不是正文。
            var lines = drag.getDataAsString("text/uri-list")
                .split(/\r?\n/);
            for (var i = 0; i < lines.length; i++) {
                var repo = root._repoUrl(lines[i].trim());
                if (repo !== "")
                    return { urls: [repo], kind: "repo" };
            }
            return null;
        }
        if (!drag.hasText)
            return null;
        var text = drag.getDataAsString("text/plain");
        if (!text || text.trim() === "")
            return null;
        // ADR-853：选中仓库地址文字拖入（无 uri-list）与
        // 拖链接同路；正文里夹链接整串判定不认，仍 plain。
        var plainRepo = root._repoUrl(text.trim());
        if (plainRepo !== "")
            return { urls: [plainRepo], kind: "repo" };
        return { urls: [], kind: "plain", text: text };
    }

    onEntered: function(drag) {
        var hit = root._dropHit(drag);
        root._dragKind = hit ? hit.kind : "";
        root._dragCount = hit ? hit.urls.length : 0;
        drag.accepted = hit !== null;
        if (drag.accepted)
            drag.accept(Qt.CopyAction);
    }

    onExited: {
        root._dragKind = "";
        root._dragCount = 0;
    }

    onDropped: function(drop) {
        var hit = root._dropHit(drop);
        root._dragKind = "";
        root._dragCount = 0;
        if (hit === null)
            return;
        drop.accept(Qt.CopyAction);
        if (hit.kind === "plain")
            root.textDropped(hit.text);
        else if (hit.kind === "repo")
            root.repoDropped(hit.urls[0]);
        else
            root.filesDropped(hit.urls, hit.kind);
    }

    Rectangle {
        anchors.fill: parent
        anchors.margins: 8
        visible: root.containsDrag
        radius: 8
        border.width: 2
        border.color: Theme.currentTheme.colors.primaryColor
        color: {
            var c = Theme.currentTheme.colors.primaryColor;
            return Qt.rgba(c.r, c.g, c.b, 0.08);
        }

        Item {
            anchors.centerIn: parent
            width: 48
            height: 48

            IconWidget {
                anchors.centerIn: parent
                size: 48
                icon: root._dragKind === "font"
                    ? "ic_fluent_text_font_20_regular"
                    : root._dragKind === "snapshot"
                        ? "ic_fluent_arrow_download_20_regular"
                        : root._dragKind === "plain"
                            ? "ic_fluent_clipboard_20_regular"
                            : root._dragKind === "repo"
                                ? "ic_fluent_library_20_regular"
                                : "ic_fluent_document_text_20_regular"
                color: Theme.currentTheme.colors.primaryColor
            }

            // ADR-844：批量角标——数字是内容本身（将导入
            // 几个），不是提示文字；单文件不出现。
            InfoBadge {
                visible: root._dragCount > 1
                count: root._dragCount
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.rightMargin: -8
                anchors.topMargin: -4
                Accessible.name: root._dragKind === "text"
                    ? qsTr("将逐个预览 %1 个文本文件").arg(root._dragCount)
                    : qsTr("将导入 %1 个字体").arg(root._dragCount)
            }
        }
    }
}
