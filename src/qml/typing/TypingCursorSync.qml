// TypingCursorSync.qml — 跟打页光标/字帖同步子系统（Phase 4-part15）
// 从 TypingPage.qml 抽出：光标位置变化与字帖状态变化两处 Connections
// 整体迁入，行为逐字保留。组件不直接碰 appBridge / upperPane /
// typingPage / typingZitiHint，一律发信号，由 TypingPage 接信号后
// 执行字帖刷新（与 TypingBridgeSync 等 typing 组件不直引业务对象
// 的惯例一致）。
//
// 两路信号与原内联实现一一对应：
//   光标位置变化（onCursorPosChanged）与字帖状态变化
//     （onZitiStateChanged）原体逐字相同——均调一次
//     typingZitiHint.refresh，且均不读信号参数：光标参数 newPos
//     被丢弃，刷新输入事后从 appBridge 重取（zitiEnabled、
//     getCursorPos）与 upperPane 取值（upperPane.text）。两路
//     原体相同不是巧合：同一刷新在两种触发下语义相同，改一处
//     漏一处即是漂移；故两路在此合并为一路 zitiRefreshRequested
//     信号，页面只写一次刷新接线，重复体清零；
//   守卫逐字保留：内部 Connections 以组件的 bridge 属性为 target、
//     active 属性为开关，页面以 bridge: appBridge 与
//     active: typingPage.active 供给（与原 Connections 的 target
//     与 enabled: typingPage.active 守卫等价；bridge 为空时
//     target 亦为空，两路信号均不分发，页面接线体的 appBridge
//     空守卫仍保留，与原刷新调用点的三目守卫等价）；
//   注意：本组件只做信号合并转发，不持有字帖刷新输入——刷新输入
//     （zitiEnabled、光标位置、上 pane 文本、查帖回调）一律由
//     页面接线在信号到达时从 appBridge / upperPane 现取，与原
//     两路调用点在信号到达时现取的时序一致；查帖回调不存为 var
//     属性（qmllint 会对 var 函数属性报 use-proper-function
//     警告），随每次刷新调用以函数参数传入。
// 与 ADR-085 的关系：ADR-085 曾把这两路定性为“向已抽出 handler
// 的薄转发，留在页面”；本轮复核发现两路原体逐字重复，薄转发
// 本身不是问题，重复体才是——合并转发后页面刷新调用点由 3 处
// （载文成功 1 + 本组件接线 1，原两路 2）减为 2 处，载文成功
// 接线不动。
import QtQuick 2.15

Item {
    id: root

    // 同步源：TypingPage 的 appBridge，由页面以 bridge: appBridge
    // 供给（id 作用域内前向引用，实例化顺序不影响绑定）。
    // appBridge 是上下文注入的 QObject，不是 Item，不能用 Item
    // 类型属性承接，故用 var。
    property var bridge: null

    // 同步开关：页面以 typingPage.active 供给，页面非活跃时两路
    // 信号均不转发（与原 Connections 的 enabled 守卫等价）。
    property bool active: false

    // 光标/字帖状态变化转发（调用方执行一次 typingZitiHint.refresh，
    // 输入从 appBridge / upperPane 现取，见文件头）。
    signal zitiRefreshRequested

    // 光标/字体状态变化需要守卫，防止页面切换后旧事件干扰——
    // 此处是光标与字帖两路：守卫相同、原体相同，合并为一路信号。
    Connections {
        target: root.bridge
        enabled: root.active

        function onCursorPosChanged(newPos) {
            root.zitiRefreshRequested();
        }

        function onZitiStateChanged() {
            root.zitiRefreshRequested();
        }
    }
}
