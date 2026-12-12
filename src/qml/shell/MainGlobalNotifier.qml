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
//     version 非空时弹 6000ms 提示；正文自 ADR-476 起缩为「v%1 可用」
//     （寻路提示改由「去更新」动作按钮承接，见 S7），回调定义在根
//     Item 上（Connections 不是 Item，附加属性无从解析，见 AGENTS.md
//     陷阱）；处理器直接调组件内 id，不经 Window.window；
//   管理器以别名转发：Main.qml 的 appNotificationManager 别名经本组件
//     的 notificationManager 别名链到该实例，各页经
//     Window.window.appNotificationManager 的调用保持不变。
import QtQuick 2.15
import RinUI
import "../managers"

Item {
    id: root

    property alias notificationManager: appNotificationManager

    // S7 动作回调（ADR-476，R4 第二遍）：定义在根 Item 上——Connections
    // 不是 Item，词法作用域里没有 Window 附加属性（AGENTS.md 陷阱），
    // 回调经 show() 的 options.onAction 传入；点「去更新」推设置页
    // （InstantSourcePanel.qml:77 同款跳转）。
    function _onUpdateAction(actionId) {
        if (actionId === "go-update" && Window.window && Window.window.navigationView) {
            Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))
        }
    }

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
            available = available === true
            if (typeof version !== "string" || version.length > 100)
                version = ""
            if (available && version) {
                appNotificationManager.show(
                    Severity.Info,
                    qsTr("发现新版本"),
                    qsTr("v%1 可用").arg(version),
                    6000,
                    {
                        actions: [{id: "go-update", label: qsTr("去更新")}],
                        onAction: root._onUpdateAction
                    }
                )
            }
        }
    }
}
