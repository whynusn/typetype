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

    // ADR-796：通知此前读屏完全静默——InfoBar 是 Frame，标题/正文
    // 在内层 Text（不在无障碍树），role=Border、Name 为空，自动
    // 关闭后更无从回看。给 AlertMessage 角色 + 完整名称供浏览，
    // 创建时主动播报（排队中的通知在真正显示时才创建、才播报）：
    // Error/Warning 用 Assertive 打断，Success/Info 用 Polite。
    // 严重度视觉上靠图标+底色传达，播报文本给 Warning/Error
    // 加前缀补回；带动作按钮时附动作名，读屏用户才知道有可操作项。
    Accessible.role: Accessible.AlertMessage
    Accessible.name: root._announceText()

    function _announceText() {
        var parts = []
        if (root.severity === Severity.Error)
            parts.push(qsTr("错误"))
        else if (root.severity === Severity.Warning)
            parts.push(qsTr("警告"))
        if (root.title.length > 0)
            parts.push(root.title)
        if (root.text.length > 0)
            parts.push(root.text)
        var labels = []
        for (var i = 0; i < root.actions.length; i++) {
            var label = root.actions[i] && root.actions[i].label
            if (typeof label === "string" && label.length > 0)
                labels.push(label)
        }
        if (labels.length > 0)
            parts.push(qsTr("可操作：%1").arg(labels.join(qsTr("、"))))
        return parts.join(qsTr("："))
    }

    Component.onCompleted: {
        var message = root._announceText()
        if (message.length > 0)
            Accessible.announce(message,
                (root.severity === Severity.Error
                 || root.severity === Severity.Warning)
                ? Accessible.Assertive : Accessible.Polite)
    }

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
