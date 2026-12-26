import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../upload"

FluentPage {
    id: uploadPage
    property bool active: false  // 由 NavigationView 注入
    title: qsTr("导入文本")
    contentSpacing: 4

    onActiveChanged: {
        if (active) {
            titleCard.titleText = "";
            contentArea.contentText = "";
            uploadPage.filePath = "";
        }
    }

    property bool uploading: false
    property string filePath: ""  // 导入的文件路径
    property int maxContentLength: 10000  // 手动输入字数上限

    // 通知（见 upload/UploadNotifier.qml，Phase 4-part44）：
    // 原 showInfo() 整体迁入组件；页面只做实例化，六处通知调用点
    // 改调 uploadNotifier.show，时长规则（验证类错误 5000ms、其余
    // 2500ms）收敛于组件内，页面不再持有通知本体。
    UploadNotifier {
        id: uploadNotifier
    }

    // 拖放导入在窗口级（shell/MainDropImport.qml，ADR-842）：
    // 任意页拖入 .txt 跳到本页填预览，本页不再自带 DropArea，
    // 避免与窗口级双触发；预览回流仍走下方 UploadBridgeSync。

    // 标题（见 upload/UploadTitleCard.qml，Phase 4-part38）：
    // 标题卡片整体迁入组件；页面只以别名读写标题文本与清空。
    UploadTitleCard {
        id: titleCard
    }

    // 内容（见 upload/UploadContentCard.qml，Phase 4-part38）：
    // 内容卡片整体迁入组件；导入点击走信号，页面负责调文件选择对话框。
    // 字数上限不在本卡（ADR-458），由内容显示区与提交校验持有。
    UploadContentCard {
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
            uploadNotifier.show(Severity.Warning, qsTr("字数限制"), qsTr("已截断至 " + maxContentLength + " 字，请使用文件导入大文本"));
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
        onValidationFailed: function(title, text) { uploadNotifier.show(Severity.Error, title, text) }
        onUploadFromFileRequested: function(title, filePath) {
            uploadPage.uploading = true;
            if (appBridge) appBridge.uploadTextFromFile(title, filePath, "custom", true, false);
        }
        onUploadFromTextRequested: function(title, text) {
            uploadPage.uploading = true;
            if (appBridge) appBridge.uploadText(title, text, "custom", true, false);
        }
    }

    // 上传进度区（见 upload/UploadProgressSection.qml，Phase 4-part44）：
    // 原不确定进度条与撑满填充整体迁入组件；页面只做实例化与
    // 上传中状态供给，按钮行位置（始终顶到底部）与原页面一致，
    // 页面不再持有进度条与填充本体。
    UploadProgressSection {
        Layout.fillWidth: true
        Layout.fillHeight: true
        uploading: uploadPage.uploading
    }

    // 取消 / 导入按钮行（见 upload/UploadActionBar.qml，Phase 4-part38）：
    // 按钮行整体迁入组件；上传中状态由页面传入，取消与导入走信号，
    // 页面负责清空（取消接线直写标题 / 内容 / 文件路径三赋值，
    // Phase 4-part46 起不再经 clearForm 薄转发）与提交（提交走
    // UploadSubmitHandler.submit()）。
    UploadActionBar {
        uploading: uploadPage.uploading
        onCancelRequested: {
            titleCard.titleText = "";
            contentArea.contentText = "";
            uploadPage.filePath = "";
            // ADR-856：取消 = 跳过队列当前文件，通知
            // MainDropImport 载入下一个预览（无队列无动作）。
            if (appBridge
                    && typeof appBridge.notifyImportPreviewCancelled === "function")
                appBridge.notifyImportPreviewCancelled();
        }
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
        onUploadResultReceived: function(success, message) {
            // ADR-725：success 只认真 bool，'false' 不假成功清表单；
            // message 只认 string。
            success = success === true;
            if (typeof message !== "string") message = "";
            uploadPage.uploading = false;
            if (success) {
                titleCard.titleText = "";
                contentArea.contentText = "";
                uploadPage.filePath = "";
                uploadNotifier.show(Severity.Success, qsTr("导入成功"), message || qsTr("文本已成功导入"));
            } else {
                uploadNotifier.show(Severity.Error, qsTr("导入失败"), message);
            }
        }
        onTextFileLoadedReceived: function(preview) {
            // ADR-725：preview 只认 string，{}/123 不强转写预览。
            if (typeof preview !== "string") preview = "";
            if (preview) {
                contentArea.previewText = preview;
                // ADR-454（R4 第二遍）：正文删，只留标题——预览框本身在页面上可见。
                uploadNotifier.show(Severity.Info, qsTr("文件已导入"), "");
            } else {
                uploadNotifier.show(Severity.Error, qsTr("导入失败"), qsTr("无法读取文件内容"));
            }
        }
        onTextFilePathLoadedReceived: function(path) {
            if (typeof path !== "string") return;
            uploadPage.filePath = path;
        }
    }
}
