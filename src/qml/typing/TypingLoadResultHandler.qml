// TypingLoadResultHandler.qml — 载文结果处理子系统（Phase 4-part8）
// 从 TypingPage.qml 首个（不守卫 active 的）Connections 抽出：载文成功、
// 四类载文失败与 AI 文本局部结果共六路信号处理的分发与标题判定
// 整体迁入，行为逐字保留。组件不直接碰 appBridge / upperPane /
// lowerPane / typingPage / typingNotifier，一律发信号，由 TypingPage
// 接信号后执行（与 TypingEndedHandler 等 typing 组件不直引 appBridge
// 的惯例一致）。
//
// 分发与原内联实现一一对应：
//   载文成功：原样转发 text / textId / sourceLabel，由调用方执行
//     typingPaneTextHandler.applyLoadedText、typingZitiHint.refresh 与 textId / sourceLabel 的
//     条件回写（那是动作执行，不是分发判定）；
//   四类失败：text（载文失败）/ wenlai（晴发文加载失败）/ ai（AI
//     文本生成失败）/ local（本地文章加载失败）按 kind 映射标题后
//     统一发 failed 信号，调用方只做一次 loadErrorMessage 回写、
//     handleTextLoadFailed 与 notifyError——原四处逐字相同的三行
//     动作收敛为一路接线，未知 kind 回退通用标题；
//   AI 局部文本：aiTextLoading 为真时转发，否则静默丢弃（与原
//     `appBridge && appBridge.aiTextLoading` 守卫等价，调用方在
//     appBridge 为空时传入 false）；调用方执行
//     typingPaneTextHandler.setUpperTextSafe。
import QtQuick 2.15

Item {
    id: root

    // 载文成功动作（调用方执行 typingPaneTextHandler.applyLoadedText 等；参数类型与
    // Bridge textLoaded(str, int, str) 一致）
    signal loaded(string text, int textId, string sourceLabel)

    // 载文失败动作（调用方执行 loadErrorMessage / loadErrorKind 回写、
    // handleTextLoadFailed 与 notifyError；kind 供调用方重试分发——
    // ADR-451 I10：wenlai 重抽、ai 重生成、local 分片重打当前片、
    // 其余走上次标准载文入口）。
    signal failed(string title, string message, string kind)

    // AI 局部文本动作（调用方执行 typingPaneTextHandler.setUpperTextSafe）
    signal aiPartial(string text)

    // 由 TypingPage 的载文 Connections 调用。
    function handleLoaded(text, textId, sourceLabel) {
        // ADR-725：正文只认非空 string；textId/label 毒值归一，
        // 不强转派发（{} 不变 "[object Object]" 标题）。
        if (typeof text !== "string" || text.length === 0) return;
        textId = (typeof textId === "number" && isFinite(textId)
                && textId > 0) ? Math.floor(textId) : 0;
        if (typeof sourceLabel !== "string") sourceLabel = "";
        root.loaded(text, textId, sourceLabel);
    }

    // kind 取值：text / wenlai / ai / local；其余回退通用标题。
    function handleLoadFailed(kind, message) {
        // ADR-725：kind 白名单外归一 text（通用标题语义保留），
        // message 只认 string。
        if (kind !== "text" && kind !== "wenlai" && kind !== "ai"
                && kind !== "local") kind = "text";
        if (typeof message !== "string") message = "";
        var title;
        if (kind === "wenlai") {
            title = qsTr("晴发文加载失败");
        } else if (kind === "ai") {
            title = qsTr("AI 文本生成失败");
        } else if (kind === "local") {
            title = qsTr("本地文章加载失败");
        } else {
            title = qsTr("载文失败");
        }
        root.failed(title, message, kind);
    }

    function handleAiPartial(text, aiTextLoading) {
        // ADR-725：bool 只认真 bool，正文只认 string。
        aiTextLoading = aiTextLoading === true;
        if (typeof text !== "string") return;
        if (aiTextLoading) {
            root.aiPartial(text);
        }
    }
}
