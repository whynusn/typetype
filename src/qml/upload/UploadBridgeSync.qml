// UploadBridgeSync.qml — 导入文本桥接回流接线子系统（Phase 4-part43）
// 从 UploadTextPage.qml 抽出：页面原 AppBridge Connections 三路处理
// 器整体迁入，行为逐字保留。组件不直接碰页面属性 / 卡片实例 /
// 通知，全部动作只发信号，由 UploadTextPage 接信号后执行（与
// HubBridgeSync、TypingBridgeSync 不直引业务对象的惯例一致）。
//
// 调用方供给：
//   bridge：页面 appBridge，只作 Connections target，不调其方法；
//     上传成功后的表单清空、通知与失败提示一律在页面信号接线里执行。
// 开关与原页面一致：enabled: bridge !== null（原 Connections 的
// enabled: appBridge !== null 的等价条件；页面非 active 时也接收，
// 因上传回流发生在上传操作之后、页面仍在前台，与原语义一致，
// 不可误加 active 守卫——原块本就没有 active 开关）。
//
// 信号与原内联实现一一对应（发射即原执行，页面接线同步执行）：
//   uploadResultReceived(success, message)：上传结果到达——接线先置
//     uploading = false；成功时清空表单并弹成功提示（message 为空时
//     回退「文本已成功导入」），失败时弹失败提示。原处理器第三参
//     textId 从未使用，组件边界处丢弃，不再向页面透传；
//   textFileLoadedReceived(preview)：文件内容到达——接线按 preview
//     真假分支：有内容时写 contentArea.previewText 并弹「文件已导入」
//     提示（前 20 行预览、上传时直接传输文件），无内容时弹导入失败
//     提示（无法读取文件内容）；分支判定仍在页面，不在组件内；
//   textFilePathLoadedReceived(path)：文件路径到达——接线写
//     uploadPage.filePath = path。
//
// 不做：文件选择对话框调用（UploadContentCard 的 onImportRequested
// 页面接线）、提交校验（见 UploadSubmitHandler.qml）、通知本体
// （Severity/Error 5000ms 规则见 UploadNotifier.qml，Phase 4-part44）。
import QtQuick 2.15

Item {
    id: root

    property var bridge: null

    signal uploadResultReceived(bool success, string message)
    signal textFileLoadedReceived(var preview)
    signal textFilePathLoadedReceived(string path)

    Connections {
        target: root.bridge
        enabled: root.bridge !== null

        // ADR-725：success 只认 ===true（"false" 不冒充导入成功
        // 清表单），文案/预览/路径只认真字符串。
        function onUploadResult(success, message, textId) {
            success = success === true;
            if (typeof message !== "string") message = "";
            root.uploadResultReceived(success, message);
        }
        function onTextFileLoaded(preview) {
            if (typeof preview !== "string") preview = "";
            root.textFileLoadedReceived(preview);
        }
        function onTextFilePathLoaded(path) {
            if (typeof path !== "string") path = "";
            root.textFilePathLoadedReceived(path);
        }
    }
}
