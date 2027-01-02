// TypingHubNavigator.qml — 跟打页分片配置跳转子系统（Phase 4-part12）
// 从 TypingPage.qml 的函数区抽出：openSliceConfig 整体迁入，行为逐字
// 保留。组件不直接碰 appBridge / typingPage，一律在 Item 作用域内
// 解析 Window.window（与 TypingNotifier.qml 的惯例一致：Connections
// 不是 Item，附加属性无从解析，但本组件自身是 Item，可直接解析）。
//
// 跳转与原内联实现一一对应（两步顺序不可调换）：
//   先写回已缓存的 TextLoadHubPage 实例的 initialSource，让缓存实例
//     切到 custom 页签——NavigationView 按 URL 缓存页面实例，重复
//     push 不重新应用 properties，不先写回则缓存实例停留在旧页签；
//   再 push 同一绝对 URL（与 Main.qml navigationItems 解析到同一
//     URL，共用单实例缓存），带 initialSource: "custom" 参数。
// 找不到缓存实例时只执行 push（新实例以 custom 参数创建），语义与
// 原内联实现等价。
import QtQuick 2.15

Item {
    id: root

    // 由 TypingPage 的工具栏分片配置请求与快捷键分片配置请求调用。
    function openSliceConfig() {
        if (Window.window && Window.window.navigationView) {
            var nav = Window.window.navigationView
            // NavigationView 按 URL 缓存页面实例，重复 push 不重新应用 properties；
            // 先直接写回 initialSource，让缓存的 hub 实例切到 custom 页签
            var instances = nav.pageInstances
            var keys = Object.keys(instances)
            for (var i = 0; i < keys.length; i++) {
                var instance = instances[keys[i]]
                if (instance && instance.objectName === "TextLoadHubPage") {
                    instance.initialSource = "custom"
                    break
                }
            }
            // 与 Main.qml navigationItems 解析到同一绝对 URL（src/qml/pages/TextLoadHubPage.qml），共用单实例缓存
            nav.push(Qt.resolvedUrl("../pages/TextLoadHubPage.qml"), { initialSource: "custom" });
        }
    }
}
