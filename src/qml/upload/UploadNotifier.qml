import QtQuick 2.15
import RinUI

// UploadNotifier.qml — 导入文本通知子系统（Phase 4-part44）
// 从 UploadTextPage.qml 抽出：原页面级 showInfo() 辅助函数整体迁入，
// 行为逐字保留。抽取理由与 TypingNotifier.qml 一致：组件自身就是
// Item，函数体在组件作用域内解析 Window.window，页面信号接线里只需
// 调 uploadNotifier.show，不再在页面根作用域外另写通知本体。
// 组件不直接碰 appBridge：只做通知展示，级别 / 标题 / 消息一律由
// 调用方传入，时长规则收敛于此一处。
Item {
    id: root

    // 通知展示（原 showInfo 逐字保留）：验证类错误停留较久，
    // 成功 / 提示类自动关闭；无窗口或无通知管理器时静默丢弃。
    function show(severity, title, text) {
        if (typeof severity !== "number" || !Number.isFinite(severity))
            return
        if (typeof title !== "string") title = ""
        if (typeof text !== "string") text = ""
        if (Window.window && Window.window.appNotificationManager) {
            // 验证类错误停留较久，成功/提示类自动关闭
            var duration = severity === Severity.Error ? 5000 : 2500
            Window.window.appNotificationManager.show(severity, title, text, duration)
        }
    }
}
