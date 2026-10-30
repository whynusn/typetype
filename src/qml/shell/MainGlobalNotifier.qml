// MainGlobalNotifier.qml — 应用主壳全局通知子系统（Phase 4-part39）
// 从 Main.qml 抽出：全局通知管理器实例 + 自动检查更新提示接线整体
// 迁入，行为逐字保留。组件不持有窗口几何与导航定义，窗口失活暂停
// 仍由 Main.qml 持有（那是窗口自身的 active 行为，不是通知子系统）。
//
// 与原内联实现一一对应：
//   AppNotificationManager 实例的顶部居中锚定 / 上边距 12 /
//     宽 min(parent.width - 48, 420) / z 999 逐字一致——父级由窗口换
//     为本组件根 Item，Main.qml 以 anchors.fill: parent 实例化本组件，
//     故管理器相对窗口的几何与原来一致；
//   更新提示 Connections 逐字一致：守卫 appBridge 非空，available 且
//     version 非空时弹 6000ms 提示，文案与原内联一致；处理器直接调
//     组件内 id，不经 Window.window（Connections 不是 Item，附加属性
//     无从解析，见 AGENTS.md 陷阱）；
//   管理器以别名转发：Main.qml 的 appNotificationManager 别名经本组件
//     的 notificationManager 别名链到该实例，各页经
//     Window.window.appNotificationManager 的调用保持不变。
import QtQuick 2.15
import RinUI
import "../managers"

Item {
    id: root

    property alias notificationManager: appNotificationManager

    AppNotificationManager {
        id: appNotificationManager
        anchors.top: parent.top
        anchors.topMargin: 12
        anchors.horizontalCenter: parent.horizontalCenter
        width: Math.min(parent.width - 48, 420)
        z: 999
    }

    // 自动检查发现新版本时全局感知：设置页卡片只在用户打开设置页时可见，
    // 其余页面靠通知入口（手动检查时用户正盯着卡片，多一条通知无副作用）。
    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onUpdateCheckFinished(available, version, error) {
            if (available && version) {
                appNotificationManager.show(
                    Severity.Info,
                    qsTr("发现新版本"),
                    qsTr("v%1 可用，前往「设置 → 关于与更新」下载安装").arg(version),
                    6000
                )
            }
        }
    }
}
