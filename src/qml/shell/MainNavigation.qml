// MainNavigation.qml — 应用主壳导航定义子系统（Phase 4-part39）
// 从 Main.qml 抽出：五项导航定义整体迁入，行为逐字保留。组件为纯数据
// 定义，不持有窗口状态、不直引 appBridge，导航动作仍由 RinUI
// NavigationView 按 URL 缓存页面实例执行。
//
// 与原内联实现一一对应：
//   标题 / 图标 / 位置五项与原 navigationItems 逐字一致；
//   page 仍用 Qt.resolvedUrl 解析——本文件位于 src/qml/shell/，故用
//     "../pages/..."，解析后的绝对 URL 与原 Main.qml 的 "pages/..."
//     完全一致，共用 NavigationView 单实例缓存（TypingHubNavigator
//     的分片配置跳转 push 的也是同一绝对 URL，见其文件头注释）；
//   defaultPage 不在本组件内，仍由 Main.qml 持有（它是窗口的初始页
//     选择，不是导航定义本身）。
import QtQuick 2.15
import RinUI

QtObject {
    id: root

    readonly property var items: [
        {
            title: qsTr("跟打"),
            page: Qt.resolvedUrl("../pages/TypingPage.qml"),
            icon: "ic_fluent_keyboard_20_regular",
            position: Position.Top
        },
        {
            title: qsTr("载文"),
            page: Qt.resolvedUrl("../pages/TextLoadHubPage.qml"),
            icon: "ic_fluent_document_text_20_regular",
            position: Position.None
        },
        {
            title: qsTr("薄弱字"),
            page: Qt.resolvedUrl("../pages/WeakCharsPage.qml"),
            icon: "ic_fluent_text_quote_20_regular",
            position: Position.None
        },
        {
            title: qsTr("个人中心"),
            page: Qt.resolvedUrl("../pages/ProfilePage.qml"),
            icon: "ic_fluent_person_20_regular",
            position: Position.Bottom
        },
        {
            title: qsTr("设置"),
            page: Qt.resolvedUrl("../pages/SettingsPage.qml"),
            icon: "ic_fluent_settings_20_regular",
            position: Position.Bottom
        }
    ]
}
