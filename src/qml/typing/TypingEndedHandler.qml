// TypingEndedHandler.qml — 跟打结束处理子系统（Phase 4-part6）
// 从 TypingPage.qml 的 onTypingEnded 抽出：跟打结束时的全部分支判定
// 整体迁入，行为逐字保留。组件不直接碰 appBridge / upperPane /
// lowerPane / typingNotifier，一律发信号，由 TypingPage 接信号后执行
// （与 TypingShortcuts 等 typing 组件不直引 appBridge 的惯例一致）。
//
// 判定与原内联实现一一对应：
//   分片模式：fail → 降击重打；pass → 不降击重打；其余（advance）→
//     onFailAction 非 none 时推进下一段，否则重打当前段；
//   非分片且晴发文自动分段：推进下一段并计分；
//   其余（正常模式）：复制成绩并弹成功通知。
// 分片结果的收集（collectSliceResult / checkSliceResult）与 onFailAction
// 的读取仍在页面完成——那是 appBridge 编排调用，不是分支判定；
// 本组件只按调用方传入的判定输入发信号。
import QtQuick 2.15

Item {
    id: root

    // 分片结算动作（调用方执行清 pane 与对应的 appBridge 调用）
    signal sliceFail
    signal slicePass
    signal sliceAdvanceNext
    signal sliceAdvanceReload

    // 非分片结束动作
    signal wenlaiAutoNext
    signal normalFinish

    // 由 TypingPage 的 onTypingEnded 调用：参数均取自 appBridge，调用方
    // 在分片分支先 collectSliceResult / checkSliceResult 再传入结果。
    function handleEnded(sliceMode, isWenlaiActive, wenlaiSegmentMode, sliceResult, onFailAction) {
        // ADR-725：bool 只认真 bool；sliceResult / onFailAction
        // 白名单外 fail-closed 不派发（不清 pane、不推进、不复制）。
        if (typeof sliceMode !== "boolean") return;
        if (sliceMode === true && sliceResult !== "fail"
                && sliceResult !== "pass" && sliceResult !== "advance") return;
        if (sliceMode === true && sliceResult === "advance"
                && onFailAction !== "retype" && onFailAction !== "shuffle"
                && onFailAction !== "none") return;
        isWenlaiActive = isWenlaiActive === true;
        if (sliceMode) {
            if (sliceResult === "fail") {
                root.sliceFail();
            } else if (sliceResult === "pass") {
                root.slicePass();
            } else if (onFailAction !== "none") {
                root.sliceAdvanceNext();
            } else {
                root.sliceAdvanceReload();
            }
        } else if (isWenlaiActive && wenlaiSegmentMode === "auto") {
            root.wenlaiAutoNext();
        } else {
            root.normalFinish();
        }
    }
}
