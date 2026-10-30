import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI
import "../upload"

FluentPage {
    id: uploadPage
    property bool active: false  // 由 NavigationView 注入
    title: qsTr("导入文本")
    contentSpacing: 4

    onActiveChanged: {
        if (active) {
            clearForm();
        }
    }

    property bool uploading: false
    property string filePath: ""  // 导入的文件路径
    property int maxContentLength: 10000  // 手动输入字数上限

    function clearForm() {
        titleCard.titleText = "";
        contentArea.contentText = "";
        filePath = "";
    }

    function showInfo(severity, title, text) {
        if (Window.window && Window.window.appNotificationManager) {
            // 验证类错误停留较久，成功/提示类自动关闭
            var duration = severity === Severity.Error ? 5000 : 2500
            Window.window.appNotificationManager.show(severity, title, text, duration)
        }
    }

    function submitUpload() {
        var title = titleCard.titleText.trim();
        if (!title) {
            showInfo(Severity.Error, qsTr("验证失败"), qsTr("请输入标题"));
            return;
        }

        // 检查内容：文件路径或手动输入
        var hasFile = uploadPage.filePath !== "";
        var hasContent = contentArea.contentText.trim() !== "";
        if (!hasFile && !hasContent) {
            showInfo(Severity.Error, qsTr("验证失败"), qsTr("请选择文件或输入内容"));
            return;
        }

        // 手动输入时检查字数
        if (!hasFile && contentArea.contentText.length > maxContentLength) {
            showInfo(Severity.Error, qsTr("验证失败"), qsTr("内容超出字数限制，请精简内容或使用文件导入"));
            return;
        }

        uploadPage.uploading = true;
        if (appBridge) {
            // 目标恒为本地文本库（云端上传已随 ADR-013 移除，参数保留兼容）
            if (hasFile) {
                appBridge.uploadTextFromFile(title, uploadPage.filePath, "custom", true, false);
            } else {
                appBridge.uploadText(title, contentArea.contentText.trim(), "custom", true, false);
            }
        }
    }

    // 标题（见 upload/UploadTitleCard.qml，Phase 4-part38）：
    // 标题卡片整体迁入组件；页面只以别名读写标题文本与清空。
    UploadTitleCard {
        id: titleCard
    }

    // 内容（见 upload/UploadContentCard.qml，Phase 4-part38）：
    // 内容卡片整体迁入组件；字数上限由页面传入，导入点击走信号，
    // 页面负责调文件选择对话框。
    UploadContentCard {
        maxContentLength: uploadPage.maxContentLength
        onImportRequested: {
            if (appBridge) appBridge.openTextFileDialog();
        }
    }

    // 内容显示区（见 upload/UploadContentArea.qml，Phase 4-part38）：
    // 文件提示 / 文件预览 / 手动输入与字数统计整体迁入组件；
    // 文件路径与字数上限由页面传入，截断提示走信号由页面弹提示。
    UploadContentArea {
        id: contentArea
        filePath: uploadPage.filePath
        maxContentLength: uploadPage.maxContentLength
        onLimitReached: {
            showInfo(Severity.Warning, qsTr("字数限制"), qsTr("已截断至 " + maxContentLength + " 字，请使用文件导入大文本"));
        }
    }

    // 上传进度
    ProgressBar {
        Layout.fillWidth: true
        visible: uploadPage.uploading
        indeterminate: true
    }

    // 按钮区
    Item {
        Layout.fillHeight: true
    }

    // 取消 / 导入按钮行（见 upload/UploadActionBar.qml，Phase 4-part38）：
    // 按钮行整体迁入组件；上传中状态由页面传入，取消与导入走信号，
    // 页面负责清空与导入校验、桥接调用。
    UploadActionBar {
        uploading: uploadPage.uploading
        onCancelRequested: clearForm()
        onUploadRequested: submitUpload()
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onUploadResult(success, message, textId) {
            uploadPage.uploading = false;
            if (success) {
                clearForm();
                showInfo(Severity.Success, qsTr("导入成功"), message || qsTr("文本已成功导入"));
            } else {
                showInfo(Severity.Error, qsTr("导入失败"), message);
            }
        }
        function onTextFileLoaded(preview) {
            if (preview) {
                contentArea.previewText = preview;
                showInfo(Severity.Info, qsTr("文件已导入"), qsTr("已显示前 20 行预览，上传时直接传输文件"));
            } else {
                showInfo(Severity.Error, qsTr("导入失败"), qsTr("无法读取文件内容"));
            }
        }
        function onTextFilePathLoaded(path) {
            uploadPage.filePath = path;
        }
    }
}
