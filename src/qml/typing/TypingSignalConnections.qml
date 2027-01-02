// TypingSignalConnections.qml — 跟打页信号接线收尾（Phase 4-part40）
// 从 TypingPage.qml 抽出：页面最后两处内联 Connections 整体迁入，
// 此后页面不再持有任何 Connections 本体，只做组件实例化与信号接线。
// 组件不直接碰 appBridge / typingPage / 各处理器与 pane，一律发信号，
// 由 TypingPage 接信号后执行（与 TypingBridgeSync / HubFederatedSync
// 的接线组件惯例一致）。
//
// 两处接线一一对应，守卫各不相同，不可合并为一路——合并会改掉其中
// 一方的守卫语义：
//   载文结果接线：以组件的 bridge 属性为 target，无 enabled 开关
//     （原页面 Item 包裹的 Connections 同样无开关）。载文结果必须
//     始终处理，不守卫 active——否则异步载文完成时若页面恰好非活跃
//     （如窗口管理器短暂失焦），textLoaded 信号被静默丢弃，
//     readOnly 卡在 true。原页面以 Item 包裹此 Connections，是为
//     避免 Qt 在页面层级误报 Window.window 警告；本组件根即 Item，
//     不再需要额外包裹层。
//   跟打结束 / 历史接线：以组件的 bridge 属性为 target、active 属性
//     为开关（页面以 typingPage.active 供给，与原 Connections 的
//     enabled: typingPage.active 守卫等价）。typingEnded /
//     historyRecordUpdated 来自后台定时器，守卫防止旧实例重复弹窗。
// 信号到达时只做转发：载文六路按原转发体发信号（失败 kind 区分与
// AI 局部文本的加载中守卫仍在 TypingLoadResultHandler 内判定，
// 本组件不复写）；历史与结束两路原样转发参数，动作执行在页面接线。
// 唯一改名：桥接 localArticleSegmentLoadFailed 在此转发为
// localSegmentLoadFailed（与组件其余短信号名一致，页面接线同步改名）。
// 注意：组件信号名与桥接信号名同名是刻意的——处理器函数名
// （onTextLoaded 等）由桥接信号名决定，转发信号（root.textLoaded
// 等）以 root. 前缀区分，二者不冲突。
import QtQuick 2.15

Item {
    id: root

    // 接线源：TypingPage 的 appBridge，由页面以 bridge: appBridge
    // 供给（id 作用域内前向引用，实例化顺序不影响绑定）。
    property var bridge: null

    // 结束 / 历史接线开关：页面以 typingPage.active 供给；载文结果
    // 接线不受此开关约束（见文件头）。
    property bool active: false

    // 载文结果转发（调用方调 TypingLoadResultHandler 的分发函数）。
    signal textLoaded(string text, int textId, string sourceLabel)
    signal textLoadFailed(string message)
    signal wenlaiLoadFailed(string message)
    signal aiTextPartial(string text)
    signal aiTextFailed(string message)
    signal localSegmentLoadFailed(string message)

    // 后台定时器转发（调用方调 TypingHistoryHandler / TypingEndedHandler）。
    signal historyRecordUpdated(var newRecord)
    signal typingEnded

    // ADR-448（R4 第三遍，I9）：AI 生成结束转发（调用方做焦点回归）——
    // 生成一开始下 pane 整个禁用，焦点当场滑走；生成结束时页面接信号
    // 把焦点送回下 pane 输入区。只在页面活跃时转发（与结束 / 历史同款
    // active 守卫），生成在别的页面结束时不抢焦点。
    signal aiTextLoadingFinished

    // 载文结果接线：无开关，始终处理（见文件头 readOnly 原因）。
    Connections {
        target: root.bridge

        function onTextLoaded(text, textId, sourceLabel) {
            root.textLoaded(text, textId, sourceLabel);
        }

        function onTextLoadFailed(message) {
            root.textLoadFailed(message);
        }

        function onWenlaiLoadFailed(message) {
            root.wenlaiLoadFailed(message);
        }

        function onAiTextPartial(text) {
            root.aiTextPartial(text);
        }

        function onAiTextFailed(message) {
            root.aiTextFailed(message);
        }

        function onLocalArticleSegmentLoadFailed(message) {
            root.localSegmentLoadFailed(message);
        }
    }

    // 跟打结束 / 历史接线：只在页面活跃时转发，防止旧实例重复弹窗。
    Connections {
        target: root.bridge
        enabled: root.active

        function onHistoryRecordUpdated(newRecord) {
            root.historyRecordUpdated(newRecord);
        }

        function onTypingEnded() {
            root.typingEnded();
        }

        // ADR-448（R4 第三遍，I9）：AI 生成结束只转发“结束”一刻（由真变
        // 假）；生成开始不转发，页面不做任何事。
        function onAiTextLoadingChanged() {
            if (root.bridge && !root.bridge.aiTextLoading)
                root.aiTextLoadingFinished();
        }
    }
}
