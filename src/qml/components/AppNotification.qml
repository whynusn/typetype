import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import RinUI

/**
 * 全局通知项。
 *
 * 基于 RinUI InfoBar 封装，支持自动关闭、手动关闭、复制内容。
 * 由 AppNotificationManager 动态创建，关闭后自动销毁。
 *
 * 复制按钮由 InfoBar 原生支持（rights 区域，图标(左) | 正文 | 复制(右) | 关闭(右)）。
 *
 * 动作按钮（HCI H2，ADR-426）：调用方经 actions 传入
 * [{id, label}, ...]，按钮渲染进 InfoBar 的 custom 行；点某动作
 * 发 actionTriggered(actionId) 并关闭本通知，管理器再回调
 * onAction(actionId)。无 actions 时不渲染按钮，行为与旧版一致。
 *
 * 用法（通过 AppNotificationManager）：
 *   show(Severity.Error, "标题", "消息", -1, { showCopy: true })
 *   show(Severity.Warning, "", "消息", 4000, {
 *       actions: [{id: "confirm-trust", label: "去确认信任"}],
 *       onAction: function(id) { ... }
 *   })
 */
InfoBar {
    id: root
    objectName: "appNotification"

    property int duration: 2500  // 自动关闭时间(ms)，-1 表示不自动关闭
    property var actions: []  // 动作按钮 [{id, label}]，空 = 无动作
    signal actionTriggered(string actionId)

    timeout: duration
    position: Position.Top
    isDynamic: true
    closable: true
    showCopy: true
    copyText: root.text

    // 动作按钮（默认属性进 InfoBar 的 custom 行，见 InfoBar.qml）。
    Repeater {
        model: root.actions
        Button {
            objectName: "notificationActionButton"
            text: (modelData && modelData.label) || ""
            visible: text.length > 0
            onClicked: {
                root.actionTriggered((modelData && modelData.id) || "")
                root.close()
            }
        }
    }
}
