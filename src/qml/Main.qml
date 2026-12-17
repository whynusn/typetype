// qml/main.qml
import QtQuick 2.15
import RinUI
import "shell"

FluentWindow {
    id: root
    visible: true
    width: 1024
    height: 780
    // ADR-816：窄窗重排——导航 <900 自动折叠为图标栏，五页在 640
    // 宽下无横向溢出（来源切换条横向滚动、日期框可收缩），最小窗宽
    // 由 800 降到 640（半屏分屏可用），WCAG 1.4.10 残差收窄。
    minimumWidth: 640
    minimumHeight: 520
    title: appBridge ? appBridge.windowTitle : "TypeType"

    // 全局通知管理器（见 shell/MainGlobalNotifier.qml，Phase 4-part39）：
    // 管理器实例 + 自动检查更新提示接线整体迁入组件；各页经
    // Window.window.appNotificationManager 的调用保持不变（别名链到
    // 组件内的管理器实例）。
    property alias appNotificationManager: globalNotifier.notificationManager

    onActiveChanged: {
        if (!active && appBridge
                && typeof appBridge.pauseTypingFromWindowDeactivate
                    === "function") {
            appBridge.pauseTypingFromWindowDeactivate();
        }
    }

    MainGlobalNotifier {
        id: globalNotifier
        anchors.fill: parent
    }

    // 导航定义（见 shell/MainNavigation.qml，Phase 4-part39）：五项
    // 标题 / 页面 / 图标 / 位置整体迁入组件；Main 只做绑定。
    navigationItems: mainNavigation.items

    MainNavigation {
        id: mainNavigation
    }

    defaultPage: Qt.resolvedUrl("pages/TypingPage.qml")
}
