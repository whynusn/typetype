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

    // 提交校验（见 upload/UploadSubmitHandler.qml，Phase 4-part43）：
    // 原 submitUpload() 三段校验与两路桥接分发整体迁入组件；
    // 页面只做实例化、输入供给（标题 / 内容 / 文件路径 / 字数上限
    // 均以绑定供给，提交时现取）与信号接线（校验失败弹验证提示、
    // 分发时先置 uploading 再调桥接，目标恒为本地），不再持有
    // 提交校验本体。
    UploadSubmitHandler {
        id: uploadSubmitHandler
        titleText: titleCard.titleText
        contentText: contentArea.contentText
        filePath: uploadPage.filePath
        maxContentLength: uploadPage.maxContentLength
        onValidationFailed: showInfo(Severity.Error, title, text)
        onUploadFromFileRequested: {
            uploadPage.uploading = true;
            if (appBridge) appBridge.uploadTextFromFile(title, filePath, "custom", true, false);
        }
        onUploadFromTextRequested: {
            uploadPage.uploading = true;
            if (appBridge) appBridge.uploadText(title, text, "custom", true, false);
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
    // 页面负责清空与提交（提交走 UploadSubmitHandler.submit()）。
    UploadActionBar {
        uploading: uploadPage.uploading
        onCancelRequested: clearForm()
        onUploadRequested: uploadSubmitHandler.submit()
    }

    // 桥接回流接线（见 upload/UploadBridgeSync.qml，Phase 4-part43）：
    // 原 AppBridge Connections 三路处理器整体迁入组件；页面只做
    // 实例化、桥接供给与信号接线（上传结果先清 uploading 再按成败
    // 分支、文件内容按有无分支、文件路径写入 filePath），不再直写
    // Connections 处理体。
    UploadBridgeSync {
        id: uploadBridgeSync
        bridge: appBridge
        onUploadResultReceived: {
            uploadPage.uploading = false;
            if (success) {
                clearForm();
                showInfo(Severity.Success, qsTr("导入成功"), message || qsTr("文本已成功导入"));
            } else {
                showInfo(Severity.Error, qsTr("导入失败"), message);
            }
        }
        onTextFileLoadedReceived: {
            if (preview) {
                contentArea.previewText = preview;
                showInfo(Severity.Info, qsTr("文件已导入"), qsTr("已显示前 20 行预览，上传时直接传输文件"));
            } else {
                showInfo(Severity.Error, qsTr("导入失败"), qsTr("无法读取文件内容"));
            }
        }
        onTextFilePathLoadedReceived: {
            uploadPage.filePath = path;
        }
    }
}
