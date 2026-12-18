import QtQuick 2.15
import RinUI

// UploadDropArea.qml — .txt 拖放区（ADR-841，ADR-842 提升窗口级）
// 此前导入本地文本只有「从文件导入」按钮一条路：把 .txt 从文件
// 管理器拖到窗口上毫无反应（全仓无 DropArea）。本组件由
// shell/MainDropImport 覆盖整个窗口：拖入 .txt 时整窗描边 +
// 半透明填充 + 居中文档图标（布局自己会说话，不加提示文字，
// R2）；松手只发 fileDropped 信号，MainDropImport 负责跳导入页
// 并调 appBridge.loadDroppedTextFile，与对话框导入共用同一条
// 预览回流（textFileLoaded/textFilePathLoaded）。
// 非 .txt 在 onEntered 就拒绝，拖放光标显示禁止，不进 onDropped、
// 不弹错误通知；多文件取第一个 .txt（与对话框单选口径一致）。
// DropArea 不吃鼠标点击，覆盖全窗不挡按钮/输入框。
DropArea {
    id: root

    signal fileDropped(string url)

    keys: ["text/uri-list"]

    function _firstTextFile(drag) {
        if (!drag.hasUrls)
            return "";
        // 取 uri-list 编码原文交给桥接 unquote 还原：drag.urls
        // 的 toString() 会解码 %20 等转义，空格/# 等字符在
        // URL 串里再解析容易变形。
        var lines = drag.getDataAsString("text/uri-list").split(/\r?\n/);
        for (var i = 0; i < lines.length; i++) {
            var url = lines[i].trim();
            if (/^file:/i.test(url) && /\.txt$/i.test(url))
                return url;
        }
        return "";
    }

    onEntered: function(drag) {
        drag.accepted = root._firstTextFile(drag) !== "";
        if (drag.accepted)
            drag.accept(Qt.CopyAction);
    }

    onDropped: function(drop) {
        var url = root._firstTextFile(drop);
        if (url === "")
            return;
        drop.accept(Qt.CopyAction);
        root.fileDropped(url);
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

        IconWidget {
            anchors.centerIn: parent
            size: 48
            icon: "ic_fluent_document_text_20_regular"
            color: Theme.currentTheme.colors.primaryColor
        }
    }
}
