// TypingNotifier.qml — 跟打页通知子系统（Phase 4-part5）
// 从 TypingPage.qml 抽出：原页面级 _notifyError / _notifySuccess 两个
// 辅助函数整体迁入，行为逐字保留。
// 抽取理由与 AGENTS.md 陷阱一致：Connections 不是 Item，词法作用域里
// 没有 Window 附加属性，直接在信号处理器里写 Window.window 会在每次
// 信号分发时报 TypeError；必须收敛到 Item 作用域内的函数里解析。
// 本组件自身就是 Item，函数体在组件作用域内解析 Window.window，
// 因此页面 Connections 里只需调 typingNotifier.notifyError /
// notifySuccess，不再在 Connections 作用域内碰 Window.window。
// 组件不直接碰 appBridge：只做通知展示，标题/消息/时长一律由调用方传入。
import QtQuick 2.15
import RinUI

Item {
    id: root

    // 错误通知：常驻（duration -1），带复制按钮（原 _notifyError 逐字保留）
    function notifyError(title, message) {
        // ADR-725：标题/消息只认 string，不强转展示。
        if (typeof title !== "string") title = "";
        if (typeof message !== "string") message = "";
        if (Window.window && Window.window.appNotificationManager)
            Window.window.appNotificationManager.show(Severity.Error, title, message, -1, {
                showCopy: true
            });
    }

    // 成功通知：标题为空，时长由调用方传入（原 _notifySuccess 逐字保留）
    function notifySuccess(message, duration) {
        // ADR-725：消息只认 string；duration 有限才接受，
        // NaN/Infinity 回退默认时长并钳界。
        if (typeof message !== "string") return;
        if (typeof duration !== "number" || !isFinite(duration))
            duration = 1600;
        else
            duration = Math.max(-1, Math.min(60000, Math.floor(duration)));
        if (Window.window && Window.window.appNotificationManager)
            Window.window.appNotificationManager.show(Severity.Success, "", message, duration);
    }

    // 提示通知：瞬时信息（Severity.Info），时长由调用方传入——
    // ADR-451（R4 第三遍，I19）：分片导航加载中被吞键时的反馈。
    function notifyInfo(message, duration) {
        if (typeof message !== "string") return;
        if (typeof duration !== "number" || !isFinite(duration))
            duration = 1600;
        else
            duration = Math.max(-1, Math.min(60000, Math.floor(duration)));
        if (Window.window && Window.window.appNotificationManager)
            Window.window.appNotificationManager.show(Severity.Info, "", message, duration);
    }
}
