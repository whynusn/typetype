// qml/main.qml
import QtQuick 2.15
import RinUI
import "shell"

FluentWindow {
    id: root
    visible: true
    width: 1024
    height: 780
    // ADR-816/817：窄窗重排——导航 <900 自动折叠为图标栏，五页在
    // 560 宽下无横向溢出（来源切换条横向滚动、日期框可收缩、
    // SettingCard 窄卡上下堆叠），最小窗宽由 800 经 640 降到 560，
    // WCAG 1.4.10 残差继续收窄。
    minimumWidth: 560
    // ADR-825：短窗重排——440 高下六页内容由页内滚动承接、
    // 导航/合计条裁切已修、弹窗不溢出，最小窗高 520→440。
    minimumHeight: 440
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

    // 全窗口拖放导入（见 shell/MainDropImport.qml，ADR-842）：
    // 任意页拖入 .txt 跳导入页填预览；Main 只注入导航视图。
    MainDropImport {
        id: mainDropImport
        navigationView: root.navigationView
    }

    // 全窗口粘贴文件导入（见 shell/MainPasteImport.qml，
    // ADR-852）：任意页 Ctrl+V 粘贴字体/快照/文本文件按
    // 拖放同路分发；Main 只注入导航视图与分发组件。
    MainPasteImport {
        navigationView: root.navigationView
        dropImport: mainDropImport
    }

    defaultPage: Qt.resolvedUrl("pages/TypingPage.qml")
}
