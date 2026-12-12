// qml/main.qml
import QtQuick 2.15
import RinUI
import "shell"

FluentWindow {
    id: root
    visible: true
    width: 1024
    height: 780
    minimumWidth: 800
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
