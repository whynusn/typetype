import QtQuick 2.15
import RinUI

// UploadDropArea.qml — 文件拖放区（ADR-841，ADR-842 提升窗口级，
// ADR-843 扩认字体）
// 此前导入本地文本只有「从文件导入」按钮一条路：把 .txt 从文件
// 管理器拖到窗口上毫无反应（全仓无 DropArea）。本组件由
// shell/MainDropImport 覆盖整个窗口：拖入可认文件时整窗描边 +
// 半透明填充 + 居中图标（布局自己会说话，不加提示文字，R2；
// 图标随文件类型切换——.txt 文档图标、.ttf/.otf 字体图标，
// 拖进来的是什么一眼看清）；松手只发 fileDropped 信号（url +
// kind），MainDropImport 按类型分发：文本跳导入页调
// appBridge.loadDroppedTextFile 走预览回流，字体跳设置页调
// loadDroppedFontFile 走 addFont 回报。
// 非 .txt/.ttf/.otf 在 onEntered 就拒绝，拖放光标显示禁止，
// 不进 onDropped、不弹错误通知；多文件取列表里第一个可认的
// （与对话框单选口径一致，混合拖入按用户排列顺序取先到者）。
// DropArea 不吃鼠标点击，覆盖全窗不挡按钮/输入框。
DropArea {
    id: root

    signal fileDropped(string url, string kind)

    // 当前拖入文件的类型（"text"/"font"/""），驱动覆盖层图标；
    // entered 时定、exited/dropped 时清。
    property string _dragKind: ""

    keys: ["text/uri-list"]

    function _firstDroppableFile(drag) {
        if (!drag.hasUrls)
            return null;
        // 取 uri-list 编码原文交给桥接 unquote 还原：drag.urls
        // 的 toString() 会解码 %20 等转义，空格/# 等字符在
        // URL 串里再解析容易变形。
        var lines = drag.getDataAsString("text/uri-list").split(/\r?\n/);
        for (var i = 0; i < lines.length; i++) {
            var url = lines[i].trim();
            if (!/^file:/i.test(url))
                continue;
            if (/\.txt$/i.test(url))
                return { url: url, kind: "text" };
            if (/\.(ttf|otf)$/i.test(url))
                return { url: url, kind: "font" };
        }
        return null;
    }

    onEntered: function(drag) {
        var hit = root._firstDroppableFile(drag);
        root._dragKind = hit ? hit.kind : "";
        drag.accepted = hit !== null;
        if (drag.accepted)
            drag.accept(Qt.CopyAction);
    }

    onExited: root._dragKind = ""

    onDropped: function(drop) {
        var hit = root._firstDroppableFile(drop);
        root._dragKind = "";
        if (hit === null)
            return;
        drop.accept(Qt.CopyAction);
        root.fileDropped(hit.url, hit.kind);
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
            icon: root._dragKind === "font"
                ? "ic_fluent_text_font_20_regular"
                : "ic_fluent_document_text_20_regular"
            color: Theme.currentTheme.colors.primaryColor
        }
    }
}
