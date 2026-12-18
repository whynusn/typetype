import QtQuick 2.15
import RinUI

// UploadDropArea.qml — 文件拖放区（ADR-841，ADR-842 提升窗口级，
// ADR-843 扩认字体，ADR-844 字体批量，ADR-845 扩认快照）
// 此前导入本地文本只有「从文件导入」按钮一条路：把 .txt 从文件
// 管理器拖到窗口上毫无反应（全仓无 DropArea）。本组件由
// shell/MainDropImport 覆盖整个窗口：拖入可认文件时整窗描边 +
// 半透明填充 + 居中图标（布局自己会说话，不加提示文字，R2；
// 图标随文件类型切换——.txt 文档图标、.ttf/.otf 字体图标，
// 拖进来的是什么一眼看清）；松手只发 filesDropped 信号
// （urls + kind），MainDropImport 按类型分发：文本跳导入页调
// appBridge.loadDroppedTextFile 走预览回流，字体跳设置页调
// loadDroppedFontFiles 走批量入库汇总回报；快照（.json）
// 跳设置页调 loadDroppedSnapshotFile 只做干跑预览、不写盘
// （合并/恢复都是写操作，拖放不替用户决定，ADR-845）。
// 类型由列表里第一个可认文件决定（混合拖入按用户排列顺序）；
// 字体是库条目、彼此独立，同批字体全部导入，覆盖层图标
// 角标显示个数（>1 时），松手前就知道会收几个；文本是单
// 文档预览确认流，只取第一个 .txt（角标不出现）。
// 非 .txt/.ttf/.otf/.json 在 onEntered 就拒绝，光标显示禁止，
// 不进 onDropped、不弹错误通知。
// DropArea 不吃鼠标点击，覆盖全窗不挡按钮/输入框。
DropArea {
    id: root

    signal filesDropped(var urls, string kind)

    // 当前拖入文件的类型（"text"/"font"/"snapshot"/""）与个数，
    // 驱动覆盖层图标与角标；entered 时定、exited/dropped 时清。
    property string _dragKind: ""
    property int _dragCount: 0

    keys: ["text/uri-list"]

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
            if (/\.txt$/i.test(url))
                fileKind = "text";
            else if (/\.(ttf|otf)$/i.test(url))
                fileKind = "font";
            else if (/\.json$/i.test(url))
                fileKind = "snapshot";
            else
                continue;
            if (kind === "") {
                kind = fileKind;
                urls.push(url);
            } else if (fileKind === kind && kind === "font") {
                // ADR-844：同批字体全部收；文本只取第一个。
                urls.push(url);
            }
        }
        if (kind === "")
            return null;
        return { urls: urls, kind: kind };
    }

    onEntered: function(drag) {
        var hit = root._droppableFiles(drag);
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
        var hit = root._droppableFiles(drop);
        root._dragKind = "";
        root._dragCount = 0;
        if (hit === null)
            return;
        drop.accept(Qt.CopyAction);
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
                Accessible.name: qsTr("将导入 %1 个字体").arg(root._dragCount)
            }
        }
    }
}
