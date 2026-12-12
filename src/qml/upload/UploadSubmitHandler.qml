// UploadSubmitHandler.qml — 导入文本提交校验子系统（Phase 4-part43）
// 从 UploadTextPage.qml 抽出：页面原 submitUpload() 三段校验与两路
// 桥接分发整体迁入，行为逐字保留。页面只做实例化、输入供给与
// 信号接线（通知与桥接调用仍在页面），不再持有提交校验本体。
//
// 调用方供给（页面以绑定供给，submit() 调用时现取，不提前缓存）：
//   titleText：标题卡片文本（titleCard.titleText 的别名转发，
//     直接 QML 属性读取——见 AGENTS.md「QML 绑定的依赖不能经由
//     .pragma library 的函数指针读取」陷阱，组件内不经 JS 库读值）；
//   contentText：手动输入文本（contentArea.contentText 的别名转发）；
//   filePath：已导入文件路径（页面 filePath 属性）；
//   maxContentLength：手动输入字数上限（页面 maxContentLength 属性）。
//
// 校验顺序与原 submitUpload() 逐字一致，不可调换：
//   1. 标题空（trim 后为空）→ validationFailed「验证失败 / 请输入标题」；
//   2. 无文件且无内容（trim 后为空）→ validationFailed
//      「验证失败 / 请选择文件或输入内容」；
//   3. 无文件且手动输入超限（注意：长度取未 trim 的 contentText.length，
//      与原实现一致；trim 只用于判空与上传文本）→ validationFailed
//      「验证失败 / 内容超出字数限制，请精简内容或使用文件导入」。
// 通过后按有无文件二选一分发，绝不双发：
//   uploadFromFileRequested(title, filePath)：页面接线置 uploading
//     并调 appBridge.uploadTextFromFile(title, filePath, "custom", true, false)；
//   uploadFromTextRequested(title, text)：text 已是 trim 后的手动输入，
//     页面接线置 uploading 并调 appBridge.uploadText(title, text, "custom",
//     true, false)；目标恒为本地文本库（云端上传已随 ADR-013 移除，
//     "custom"/true/false 三个兼容参数保留在页面桥接调用处，不进组件）。
//
// 不做：通知（Severity/Error 5000ms 规则见 UploadNotifier.qml，Phase 4-part44）、
// uploading 置位与桥接调用（页面接线执行，含原实现“先置 uploading
// 再判 appBridge 非空”的顺序，即使 appBridge 为空 uploading 也会
// 置 true，与原 submitUpload() 一致）；文件选择对话框调用仍在
// UploadContentCard 的 onImportRequested 页面接线里，不属于提交。
import QtQuick 2.15
import "../helpers/CodePointText.js" as CodePointText

Item {
    id: root

    property string titleText: ""
    property string contentText: ""
    property string filePath: ""
    property int maxContentLength: 10000

    // ADR-725：上限被毒化为非正/巨数时钳回默认，校验不恒失败
    // 也不放行无界内容。
    onMaxContentLengthChanged: {
        if (maxContentLength <= 0 || maxContentLength > 1000000)
            maxContentLength = 10000;
    }

    signal validationFailed(string title, string text)
    signal uploadFromFileRequested(string title, string filePath)
    signal uploadFromTextRequested(string title, string text)

    function submit() {
        if (typeof titleText !== "string"
                || typeof contentText !== "string"
                || typeof filePath !== "string") return;
        var title = titleText.trim();
        if (!title || title.length > 500) {
            validationFailed(qsTr("验证失败"), qsTr("请输入标题"));
            return;
        }

        // 检查内容：文件路径或手动输入
        var hasFile = filePath !== "";
        var hasContent = contentText.trim() !== "";
        if (!hasFile && !hasContent) {
            validationFailed(qsTr("验证失败"), qsTr("请选择文件或输入内容"));
            return;
        }

        // 手动输入时检查字数（长度取未 trim 的原文本，与原实现一致）
        // ADR-690：字数按码点，与输入区截断/计数同口径。
        if (!hasFile && CodePointText.codePointCount(contentText) > maxContentLength) {
            validationFailed(qsTr("验证失败"), qsTr("内容超出字数限制，请精简内容或使用文件导入"));
            return;
        }

        if (hasFile) {
            uploadFromFileRequested(title, filePath);
        } else {
            uploadFromTextRequested(title, contentText.trim());
        }
    }
}
