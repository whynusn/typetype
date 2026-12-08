// TypingToolRequests.qml — 跟打页工具栏请求转发子系统（Phase 4-part13）
// 从 TypingPage.qml 抽出：页面最后一处以 ToolLine 为 target 的
// Connections（六路工具栏请求转发）整体迁入，行为逐字保留。组件
// 不直接碰 appBridge / upperPane / typingPage，一律发信号，由
// TypingPage 接信号后执行（与 TypingSegmentNavigator 等 typing 组件
// 不直引业务对象的惯例一致）。
//
// 转发与原内联实现一一对应（六路信号，顺序与原 Connections 内一致）：
//   requestShuffle -> shuffleRequested（原体无守卫，接线原样执行）；
//   requestLoadTextFromClipboard -> clipboardLoadRequested（原体无守卫）；
//   requestLoadWenlai -> wenlaiRequested（接线调分片导航触发，
//     wenlaiLoading 判定输入仍由接线方从 appBridge 供给）；
//   requestRetype -> retypeRequested（接线调 pane 文本重打，文本仍由
//     接线方从 upperPane 供给）；
//   requestOpenSliceConfig -> sliceConfigRequested（接线调分片配置跳转）；
//   requestSendText -> sendTextRequested（接线仍走 TypingShareFormatter
//     组装、复制到剪贴板与成功通知，原空文本守卫与复制通知不变）。
// 守卫与原 Connections 一致：内部 Connections 的 enabled 绑组件的
// active 属性，页面以 typingPage.active 供给（与 TypingShortcuts 的
// active 供给惯例一致），页面非活跃时工具栏请求不转发。
// 注意：ToolLine 的 requestAiText 不在本组件内——它从未进过这处
// Connections，一直由 ToolLine 实例自身的 onRequestAiText 接线直调
// appBridge.requestAiText()，本轮不动。
import QtQuick 2.15

Item {
    id: root

    // 转发源：TypingPage 的 ToolLine 实例，由页面以 toolLine: toolLine
    // 供给（id 作用域内前向引用，实例化顺序不影响绑定）。
    property Item toolLine: null

    // 转发开关：页面以 typingPage.active 供给，页面非活跃时不转发。
    property bool active: false

    // 六路转发信号（见文件头与原 Connections 的对应关系）。
    signal shuffleRequested
    signal clipboardLoadRequested
    signal wenlaiRequested
    signal retypeRequested
    signal sliceConfigRequested
    signal sendTextRequested

    Connections {
        target: root.toolLine
        enabled: root.active

        function onRequestShuffle() {
            root.shuffleRequested();
        }

        function onRequestLoadTextFromClipboard() {
            root.clipboardLoadRequested();
        }

        function onRequestLoadWenlai() {
            root.wenlaiRequested();
        }

        function onRequestRetype() {
            root.retypeRequested();
        }

        function onRequestOpenSliceConfig() {
            root.sliceConfigRequested();
        }

        function onRequestSendText() {
            root.sendTextRequested();
        }
    }
}
