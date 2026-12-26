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
// 拖进来的是什么一眼看清）；松手只发 groupsDropped 信号
// （urls + kind），MainDropImport 按类型分发：文本跳导入页调
// appBridge.loadDroppedTextFile 走预览回流，字体跳设置页调
// loadDroppedFontFiles 走批量入库汇总回报；快照（.json）
// 跳设置页调 loadDroppedSnapshotFile 只做干跑预览、不写盘
// （合并/恢复都是写操作，拖放不替用户决定，ADR-845）；
// 纯文本（浏览器/编辑器选中文字）发 textDropped，跳跟打页
// 调 loadDroppedText 与 Ctrl+V 剪贴板载文同路（ADR-846）。
// 文本认 .txt/.md/.markdown（ADR-847，与导入对话框过滤器
// 同口径，Markdown 本就是纯文本，标记原样保留、预览可见）。
// 可认文件按类型全部分组收下（ADR-857：此前第一个可认
// 文件决定类型、其余类型静默丢弃，文本+字体一起拖只进
// 一半）；松手发 groupsDropped 分组列表，MainDropImport
// 逐组分发。字体是库条目、彼此独立，同批字体全部导入；
// 文本同批全收进导入队列逐个预览确认（ADR-856，至多
// 20 个）；快照同批全收批量干跑预览（ADR-860，至多
// 20 个）。覆盖层按组
// 并排显示类型图标、角标显示收下的总个数（>1 时），
// 松手前就知道会收什么、收几个。
// 文件夹拖入递归展开（ADR-858：分类下沉桥接
// classifyImportUrls 同步判定，目录判定先于后缀、
// 展开与直拖合并封顶，角标报实际收下个数；桥接
// 缺失时回落本地后缀判定，文件夹照旧拒绝）。
// .zip/tar 家族压缩包同口径展开（ADR-865、ADR-866：包内可认成员由
// 分类单点解压到临时缓存进同一分组，角标报实际
// 收下个数；桥接缺失时回落后缀判定，压缩包照旧
// 拒绝）。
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

    signal groupsDropped(var groups)
    signal textDropped(string text)
    signal repoDropped(var urls)

    // 当前拖入的类型组（["text","font",...] 或
    // ["plain"]/["repo"]/[]）与收下的总个数，驱动覆盖层
    // 并排图标与角标；entered 时定、exited/dropped 时清。
    property var _dragKinds: []
    property var _dragGroups: []
    property int _dragCount: 0
    // ADR-858：entered 的判定结果缓存供 dropped 复用
    // ——文件夹展开要扫盘，entered/dropped 各算一遍
    // 既双扫、两次结果还可能不一致（角标与实际收下
    // 对不上）。exited/dropped 时清。
    property var _enteredHit: null

    // 覆盖层读屏名（ADR-857）：逐组报个数，混合拖入
    // 读屏也知道会收什么；单组文案与此前一致。
    function _dragAccessibleName() {
        var parts = [];
        for (var i = 0; i < root._dragGroups.length; i++) {
            var group = root._dragGroups[i];
            if (group.kind === "text")
                parts.push(qsTr("将逐个预览 %1 个文本文件")
                    .arg(group.urls.length));
            else if (group.kind === "font")
                parts.push(qsTr("将导入 %1 个字体")
                    .arg(group.urls.length));
            else if (group.kind === "snapshot")
                parts.push(qsTr("将预览 %1 个快照")
                    .arg(group.urls.length));
            else if (group.kind === "repo")
                parts.push(qsTr("将逐个确认 %1 个仓库订阅")
                    .arg(group.urls.length));
        }
        return parts.join("，");
    }

    keys: ["text/uri-list", "text/plain"]

    function _droppableFiles(drag) {
        if (!drag.hasUrls)
            return null;
        // ADR-858：优先桥接分类（文件夹展开、目录判定
        // 先于后缀）；桥接/槽缺失才回落本地后缀判定。
        // 桥接回空组是真判定（空文件夹/无可认文件），
        // 不回落——回落会把 x.txt 文件夹误收成文本。
        if (appBridge
                && typeof appBridge.classifyImportUrls === "function") {
            var lines = drag.getDataAsString("text/uri-list")
                .split(/\r?\n/);
            var fileUrls = [];
            for (var i = 0; i < lines.length; i++) {
                var line = lines[i].trim();
                if (/^file:/i.test(line))
                    fileUrls.push(line);
            }
            if (fileUrls.length === 0)
                return null;
            return root._groupsHit(
                appBridge.classifyImportUrls(fileUrls));
        }
        return root._droppableFilesBySuffix(drag);
    }

    // ADR-858：桥接分组回包校验（毒化回包不冒充导入：
    // 未知 kind/空组/非串 url 丢弃，单组封顶与后端
    // 分类口径一致），整形与本地判定同形。桥接回包的
    // 列表是 V4Sequence、Array.isArray 为假，数组判定
    // 走 length 类型（MainDropImport._normalizeGroups
    // 同口径，探针实证）。
    function _groupsHit(result) {
        if (!result || !result.groups
                || typeof result.groups.length !== "number")
            return null;
        var caps = { text: 20, font: 100, snapshot: 20, repo: 20 };
        var groups = [];
        var count = 0;
        for (var i = 0; i < result.groups.length; i++) {
            var group = result.groups[i];
            if (!group || !caps.hasOwnProperty(group.kind)
                    || !group.urls
                    || typeof group.urls.length !== "number")
                continue;
            var urls = [];
            for (var j = 0; j < group.urls.length
                    && urls.length < caps[group.kind]; j++) {
                if (typeof group.urls[j] === "string"
                        && group.urls[j] !== "")
                    urls.push(group.urls[j]);
            }
            if (urls.length === 0)
                continue;
            groups.push({ kind: group.kind, urls: urls });
            count += urls.length;
        }
        if (groups.length === 0)
            return null;
        var kinds = [];
        for (var g = 0; g < groups.length; g++)
            kinds.push(groups[g].kind);
        return {
            groups: groups,
            kinds: kinds,
            count: count,
            kind: groups[0].kind,
            urls: groups[0].urls
        };
    }

    function _droppableFilesBySuffix(drag) {
        if (!drag.hasUrls)
            return null;
        // 取 uri-list 编码原文交给桥接 unquote 还原：drag.urls
        // 的 toString() 会解码 %20 等转义，空格/# 等字符在
        // URL 串里再解析容易变形。
        var lines = drag.getDataAsString("text/uri-list").split(/\r?\n/);
        // ADR-857：按类型分组全收，组序按各类型首次
        // 出现序、组内保持用户排列序。
        var groups = [];
        var byKind = {};
        var count = 0;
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
            if (!byKind[fileKind]) {
                byKind[fileKind] = { kind: fileKind, urls: [] };
                groups.push(byKind[fileKind]);
            }
            var bucket = byKind[fileKind].urls;
            // ADR-844 同批字体全部收；ADR-856 文本同批
            // 全收进队列（至多 20 个）；ADR-860 快照同批
            // 全收批量预览（至多 20 个）。
            if (fileKind === "text" && bucket.length >= 20)
                continue;
            if (fileKind === "snapshot" && bucket.length >= 20)
                continue;
            bucket.push(url);
            count++;
        }
        if (groups.length === 0)
            return null;
        var kinds = [];
        for (var g = 0; g < groups.length; g++)
            kinds.push(groups[g].kind);
        return {
            groups: groups,
            kinds: kinds,
            count: count,
            kind: groups[0].kind,
            urls: groups[0].urls
        };
    }

    function _kindIcon(kind) {
        return kind === "font"
            ? "ic_fluent_text_font_20_regular"
            : kind === "snapshot"
                ? "ic_fluent_arrow_download_20_regular"
                : kind === "plain"
                    ? "ic_fluent_clipboard_20_regular"
                    : kind === "repo"
                        ? "ic_fluent_library_20_regular"
                        : "ic_fluent_document_text_20_regular";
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

    // ADR-864：uri-list 里全部可订阅的仓库链接（去重、
    // 至多 20 个）——多链接逐个进添加订阅对话框确认，
    // 不再只取第一个、其余静默丢弃。
    function _repoUrls(drag) {
        var urls = [];
        if (!drag.hasUrls)
            return urls;
        var lines = drag.getDataAsString("text/uri-list")
            .split(/\r?\n/);
        for (var i = 0; i < lines.length && urls.length < 20; i++) {
            var repo = root._repoUrl(lines[i].trim());
            if (repo !== "" && urls.indexOf(repo) < 0)
                urls.push(repo);
        }
        return urls;
    }

    function _dropHit(drag) {
        var files = root._droppableFiles(drag);
        var repos = root._repoUrls(drag);
        if (files !== null) {
            // ADR-864：文件与仓库链接混拖全收——repo 组
            // 附在文件组后（MainDropImport 组序殿后逐个
            // 确认），不再因文件优先丢掉链接。
            if (repos.length > 0) {
                files.groups = files.groups.concat(
                    [{ kind: "repo", urls: repos }]);
                files.kinds = files.kinds.concat(["repo"]);
                files.count += repos.length;
            }
            return files;
        }
        if (drag.hasUrls) {
            // ADR-853/864：uri-list 里可订阅的仓库链接认
            // repo（浏览器拖链接）；其余链接/图片/不可认
            // 文件照 ADR-846 拒绝，不回落纯文本——
            // text/plain 里是地址，不是正文。
            if (repos.length > 0)
                return { urls: repos, kind: "repo", kinds: ["repo"], count: repos.length, groups: [{ kind: "repo", urls: repos }] };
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
            return { urls: [plainRepo], kind: "repo", kinds: ["repo"], count: 1, groups: [{ kind: "repo", urls: [plainRepo] }] };
        return { urls: [], kind: "plain", kinds: ["plain"], count: 0, groups: [], text: text };
    }

    onEntered: function(drag) {
        var hit = root._dropHit(drag);
        root._enteredHit = hit;
        root._dragKinds = hit ? hit.kinds : [];
        root._dragGroups = hit ? hit.groups : [];
        root._dragCount = hit ? hit.count : 0;
        drag.accepted = hit !== null;
        if (drag.accepted)
            drag.accept(Qt.CopyAction);
    }

    onExited: {
        root._enteredHit = null;
        root._dragKinds = [];
        root._dragGroups = [];
        root._dragCount = 0;
    }

    onDropped: function(drop) {
        // ADR-858：复用 entered 的判定（扫盘只扫一遍、
        // 角标与收下一致）；无 entered 先行（合成投递）
        // 才现算。
        var hit = root._enteredHit !== null
            ? root._enteredHit : root._dropHit(drop);
        root._enteredHit = null;
        root._dragKinds = [];
        root._dragGroups = [];
        root._dragCount = 0;
        if (hit === null)
            return;
        drop.accept(Qt.CopyAction);
        if (hit.kind === "plain")
            root.textDropped(hit.text);
        else if (hit.kind === "repo")
            root.repoDropped(hit.urls);
        else
            root.groupsDropped(hit.groups);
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
            width: Math.max(48, iconRow.width)
            height: 48

            // ADR-857：混合拖入按组并排图标，收什么
            // 一眼看清（布局自己会说话，不加提示文字）。
            Row {
                id: iconRow
                anchors.centerIn: parent
                spacing: 12

                Repeater {
                    model: root._dragKinds
                    IconWidget {
                        required property string modelData
                        size: 48
                        icon: root._kindIcon(modelData)
                        color: Theme.currentTheme.colors.primaryColor
                    }
                }
            }

            // ADR-844：批量角标——数字是内容本身（将收
            // 几个），不是提示文字；单文件不出现。
            InfoBadge {
                visible: root._dragCount > 1
                count: root._dragCount
                anchors.right: parent.right
                anchors.top: parent.top
                anchors.rightMargin: -8
                anchors.topMargin: -4
                Accessible.name: root._dragAccessibleName()
            }
        }
    }
}
