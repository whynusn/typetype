import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

/**
 * 全局通知管理器。
 *
 * 用法：
 *   Window.window.appNotificationManager.show(Severity.Success, "标题", "消息", 2000)
 *   带动作按钮（HCI H2，ADR-426）：
 *   show(Severity.Warning, "", "消息", 4000, {
 *       actions: [{id: "confirm-trust", label: "去确认信任"}],
 *       onAction: function(id) { ... }
 *   })
 *
 * 通知会堆叠显示在窗口顶部中央，自动关闭后销毁。
 * 同时显示的通知数受 maxVisible 限制，超出部分进入队列。
 */
ColumnLayout {
    id: root

    property int maxVisible: 3

    spacing: 8

    QtObject {
        id: internal
        property var active: []
        property var pending: []
        // 待显示队列上限：超出时丢弃最新一条，避免无界堆积。
        readonly property int maxPending: 50
    }

    function _visibleCap() {
        return Math.max(1, maxVisible)
    }

    function show(severity, title, message, duration, options) {
        if (duration === undefined) duration = 2500
        // duration 只认有限正数或 -1（不自动关闭），其余回落默认。
        if (typeof duration !== "number" || !isFinite(duration)
                || (duration !== -1 && duration <= 0))
            duration = 2500
        var opts = (options !== null && typeof options === "object"
                    && !(Array.isArray(options) || Object.prototype.toString.call(options) === "[object V4Sequence]")) ? options : {}
        var actions = (Array.isArray(opts.actions) || Object.prototype.toString.call(opts.actions) === "[object V4Sequence]") ? opts.actions : []
        // ADR-814（WCAG 2.2.1 时限）：错误通知与带动作按钮的
        // 通知一律常驻、由用户关闭——此前口径不一：跟打页错误
        // 常驻，导入页错误 5 秒消失，「去更新」6 秒、「去确认
        // 信任」默认 4 秒，动作入口会赶在用户反应前消失。集中
        // 在管理器强制，调用方传什么时长都不再漏。成功/提示/
        // 警告短文案仍自动关闭（悬停/焦点暂停见 InfoBar）。
        if (severity === Severity.Error || actions.length > 0)
            duration = -1
        var data = {
            severity: severity,
            title: typeof title === "string" ? title : "",
            message: typeof message === "string" ? message : "",
            duration: duration,
            showCopy: opts.showCopy === true,
            // 动作按钮（HCI H2，ADR-426）：[{id, label}] + 回调 onAction(id)。
            actions: actions,
            onAction: (typeof opts.onAction === "function") ? opts.onAction : null
        }
        if (internal.active.length < root._visibleCap()
                && internal.pending.length === 0) {
            // 创建失败不丢通知：放回队首，等下一个销毁事件重试。
            if (!createNotification(data))
                internal.pending.unshift(data)
        } else if (internal.pending.length < internal.maxPending) {
            internal.pending.push(data)
        }
    }

    function createNotification(data) {
        var comp = Qt.createComponent("../components/AppNotification.qml")
        if (comp.status !== Component.Ready) {
            console.error("[AppNotificationManager] Failed to create AppNotification:", comp.errorString())
            return false
        }
        var obj = comp.createObject(root, {
            severity: data.severity,
            title: data.title,
            text: data.message,
            duration: data.duration,
            showCopy: data.showCopy,
            actions: data.actions
        })
        if (!obj) {
            console.error("[AppNotificationManager] createObject returned null")
            return false
        }
        // 动作点击回调（HCI H2）：通知只发 id，回调归属调用方。
        obj.actionTriggered.connect(function(actionId) {
            if (typeof data.onAction === "function") data.onAction(actionId)
        })
        internal.active.push(obj)
        obj.Component.onDestruction.connect(function() { onNotificationDestroyed(obj) })
        return true
    }

    function onNotificationDestroyed(obj) {
        var idx = internal.active.indexOf(obj)
        // 重复/未知销毁不抽队列，否则会突破 maxVisible。
        if (idx < 0) return
        internal.active.splice(idx, 1)
        while (internal.active.length < root._visibleCap()
                && internal.pending.length > 0) {
            var next = internal.pending.shift()
            if (!createNotification(next)) {
                // 创建失败放回队首，不丢通知，也不继续抽干队列。
                internal.pending.unshift(next)
                break
            }
        }
    }
}
