// TypingPaneTextHandler.qml — 跟打页 pane 文本生命周期子系统（Phase 4-part11）
// 从 TypingPage.qml 的函数区抽出：applyLoadedText、handleRetypeRequest、
// _setUpperTextSafe、_clearTypingPanes 四个 pane 文本操作整体迁入，
// 行为逐字保留。组件不直接碰 appBridge / upperPane / lowerPane /
// typingPage，一律发信号，由 TypingPage 接信号后执行（与
// TypingHistoryHandler 等 typing 组件不直引业务对象的惯例一致）。
//
// 编排与原内联实现一一对应（信号按发出顺序同步执行，顺序即语义）：
//   载文落地 applyLoadedText：先清载文错误、再清下 pane、再安全设
//     上文（光标归 0 后赋值）、再调 handleLoadedText、再把上 pane
//     置顶并滚动、最后延迟同步 lastText——原函数体内六步顺序不变；
//   重打 handleRetypeRequest：清下 pane、重载当前上 pane 文本
//     （handleLoadedText 的文本参数由调用方以当前上 pane 文本供给，
//     文本对象仍由页面接线取 upperPane.textDocument，与原内联
//     handleLoadedText(upperPane.textDocument, upperPane.text) 等价）、
//     最后延迟同步 lastText；
//   清 pane clearTypingPanes：清下 pane 后安全设上文为空（光标归 0
//     后赋值），与原三处逐字相同的清 pane 代码块等价；
//   安全设上文 setUpperTextSafe：光标归 0 后赋值，不滚动。
//
// 动作执行的细节仍在页面接线（那是 pane 原语，不是编排判定）：
//   清下 pane = suppressTextChanged 置 true、text 清空、再置 false，
//     避免清空格触发 onTextChanged 计入打字统计；
//   设上文 = setCursorAndScroll(0, false) 后赋值，避免旧文长光标
//     靠后、新文更短时赋值瞬间越界警告；
//   置顶滚动 = setCursorAndScroll(0, true)，只在载文落地后执行；
//   延迟同步 lastText 用 Qt.callLater，捕获异步 onTextChanged 事件
//     （如 IME preedit 清除）后才同步，确保 lastText 与下 pane 一致。
// 原 applyLoadedText 调 handleLoadedText 时未守卫 appBridge：载文
// 落地只可能由 appBridge 的 textLoaded 信号触发，调用时 Bridge 必
// 定存在；重打路径原先守卫 appBridge，接线统一守卫后两路在可达
// 状态下语义等价。
import QtQuick 2.15

Item {
    id: root

    // 清载文错误（调用方执行 typingPage.loadErrorMessage = ""）。
    signal clearLoadErrorRequested

    // 清下 pane（调用方执行 suppressTextChanged 守卫下的 text 清空）。
    signal clearLowerPaneRequested

    // 安全设上文（调用方执行 setCursorAndScroll(0, false) 后赋值）。
    signal setUpperTextRequested(string text)

    // 载文回调（调用方执行 appBridge.handleLoadedText，文本对象取自
    // 页面上 pane，文本内容即信号参数）。
    signal loadedTextRequested(string text)

    // 上 pane 置顶并滚动（调用方执行 setCursorAndScroll(0, true)）。
    signal scrollUpperToTopRequested

    // 延迟同步 lastText（调用方用 Qt.callLater 执行 lastText 同步）。
    signal syncLastTextRequested

    // 由 TypingPage 的载文成功接线与 AI 局部文本接线调用。
    function setUpperTextSafe(plainText) {
        // ADR-725：只认 string，校验在派发前（空串仍可清上文）。
        if (typeof plainText !== "string") return;
        root.setUpperTextRequested(plainText);
    }

    // 由 TypingPage 的分片结算三路信号接线调用。
    function clearTypingPanes() {
        root.clearLowerPaneRequested();
        root.setUpperTextRequested("");
    }

    // 由 TypingPage 的重打请求接线调用：upperText 为调用时上 pane
    // 的当前文本（调用方以 upperPane.text 供给）。
    function handleRetypeRequest(upperText) {
        // ADR-725：非空 string 才重打，校验在清状态之前。
        if (typeof upperText !== "string" || upperText.length === 0) return;
        root.clearLowerPaneRequested();
        root.loadedTextRequested(upperText);
        root.syncLastTextRequested();
    }

    // 由 TypingPage 的载文成功接线调用。
    function applyLoadedText(plainText) {
        // ADR-725：非空 string 才落地，校验在清状态之前。
        if (typeof plainText !== "string" || plainText.length === 0) return;
        root.clearLoadErrorRequested();
        root.clearLowerPaneRequested();
        root.setUpperTextRequested(plainText);
        root.loadedTextRequested(plainText);
        root.scrollUpperToTopRequested();
        root.syncLastTextRequested();
    }
}
