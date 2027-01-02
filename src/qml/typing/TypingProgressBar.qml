// TypingProgressBar.qml — 简洁的打字进度条（参考 RinUI 风格）
import QtQuick 2.15
import RinUI

Rectangle {
    id: root
    property real progress: 0.0   // 0.0 ~ 1.0

    // ADR-799：自绘 Rectangle 无无障碍接口，打字进度读屏静默；
    // 给 ProgressBar 角色 + 名，百分比走 description（QML 侧
    // 无 value 接口可设）。不 announce：逐字变化主动播报会刷屏，
    // 浏览到此处读当前值即可。
    Accessible.role: Accessible.ProgressBar
    Accessible.name: qsTr("打字进度")
    Accessible.description: qsTr("%1%").arg(Math.round(
        Math.max(0, Math.min(1, isFinite(progress) ? progress : 0)) * 100))

    height: 3
    radius: 99
    color: Theme.currentTheme ? Theme.currentTheme.colors.cardColor : "#e0e0e0"
    clip: true

    Rectangle {
        id: indicator
        height: parent.height
        radius: parent.radius
        color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : "#4b88ff"
        width: root.progress * root.width
        opacity: 0.85

        Behavior on width {
            NumberAnimation {
                duration: Utils.animationDuration(120)
                easing.type: Easing.OutCubic
            }
        }
    }
}
