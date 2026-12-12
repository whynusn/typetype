// TypingActivationHandler.qml — 页面激活恢复子系统（Phase 4-part9）
// 从 TypingPage.qml 的 onActiveChanged 抽出：首次激活、焦点恢复、
// 分片状态同步与 readOnly 恢复共四路动作的判定整体迁入，行为逐字
// 保留。组件不直接碰 appBridge / upperPane / lowerPane /
// typingPage，一律发信号，由 TypingPage 接信号后执行（与
// TypingLoadResultHandler 等 typing 组件不直引 appBridge 的惯例一致）。
//
// 判定与原内联实现一一对应：
//   激活时（非激活不做任何事）：先发焦点与分片同步信号（原顺序：
//     焦点用 callLater、同步在前；调用方在接线里做 callLater 与
//     TypingSliceStatus.sync（Phase 4-part12 起），顺序不变）；
//   首次激活（有 Bridge 且非分片模式）：firstActivation 翻转为
//     false 后发标题/序号复位信号，有 startupKey 时发载文信号——
//     无可用本地来源时不发载文，避免空 key 触发“未知文本来源()”
//     误报；无 Bridge 时 firstActivation 保持 true，与原守卫等价；
//   readOnly 恢复（有 Bridge 且 textReadOnly）：无载文错误且上
//     pane 有文本时发重打信号，否则无错误且有 startupKey 时发载文
//     信号（信号丢失、用户切走再回来等场景的恢复路径）。
//
// 拆成两步调用是有意的，不是凑巧：首次激活的载文是同步调用，
// requestLoadText 内部的 prepare_for_text_load() 会立即把
// textReadOnly 置 true；原内联代码的恢复分支读的是执行完首次
// 载文后的 live 状态。若把两段并成一次调用、textReadOnly 只传
// 一份调用时快照，首次激活 + readOnly + 上 pane 为空 +
// 有 startupKey 的边角下会丢掉原代码会发出的第二路载文。
// 因此页面 onActiveChanged 必须先调 handleActivated、再以新鲜
// 的 appBridge.textReadOnly 调 handleReadOnlyRecovery，两步
// 之间不得插入其他改动 Bridge 状态的动作。
import QtQuick 2.15

Item {
    id: root

    // 页面级首次激活标记，原 TypingPage.firstActivation 迁入此处。
    property bool firstActivation: true

    // 切回本页把焦点交回输入区（调用方用 Qt.callLater 执行，
    // 页面刚激活时输入区可能还没完成布局/启用）。
    signal focusInputRequested

    // 分片状态与达标条件同步（调用方执行 TypingSliceStatus.sync，
    // Phase 4-part12 起替代原 syncSliceStatus / syncSliceCriteria）。
    signal sliceSyncRequested

    // 首次激活复位：调用方执行 setTextTitle(defaultTextTitle)
    // 与 setTextId(0)。
    signal resetTitleAndIdRequested

    // 载文动作（调用方执行 requestLoadText(key)）。
    signal loadTextRequested(string key)

    // 重打当前段动作（调用方执行
    // typingPaneTextHandler.handleRetypeRequest(upperPane.text)）。
    signal retypeRequested

    // 由 TypingPage 的 onActiveChanged 调用（第一步）。
    function handleActivated(active, hasBridge, sliceMode, startupKey) {
        // ADR-725：bool 只认真 bool，'false' 不误派发。
        active = active === true;
        hasBridge = hasBridge === true;
        sliceMode = sliceMode === true;
        if (!active) {
            return;
        }
        root.focusInputRequested();
        root.sliceSyncRequested();
        // ADR-725：startupKey 非 string 时不消费 firstActivation，
        // 留待合法激活再复位/载文（空串是合法的无来源）。
        if (hasBridge && !sliceMode && root.firstActivation
                && typeof startupKey !== "string") return;
        if (hasBridge && !sliceMode && root.firstActivation) {
            root.firstActivation = false;
            root.resetTitleAndIdRequested();
            if (startupKey) {
                root.loadTextRequested(startupKey);
            }
        }
    }

    // 由 TypingPage 的 onActiveChanged 调用（第二步，必须在
    // handleActivated 之后、以新鲜的 textReadOnly 调用，见文件头）。
    function handleReadOnlyRecovery(active, hasBridge, textReadOnly, loadErrorMessage, upperTextLength, startupKey) {
        // ADR-725：bool 只认真 bool；message 只认 string；
        // upperTextLength 只认有限非负数（NaN 不误走载文）。
        active = active === true;
        hasBridge = hasBridge === true;
        textReadOnly = textReadOnly === true;
        if (!active) {
            return;
        }
        if (!hasBridge || !textReadOnly) {
            return;
        }
        if (typeof loadErrorMessage !== "string") return;
        if (typeof upperTextLength !== "number"
                || !isFinite(upperTextLength) || upperTextLength < 0) return;
        if (typeof startupKey !== "string") startupKey = "";
        if (loadErrorMessage.length === 0 && upperTextLength > 0) {
            root.retypeRequested();
        } else if (loadErrorMessage.length === 0 && startupKey) {
            root.loadTextRequested(startupKey);
        }
    }
}
