// TypingBridgeSync.qml — 跟打页桥接同步接线子系统（Phase 4-part14）
// 从 TypingPage.qml 抽出：页面最后两处仍以业务对象为 target 的同步
// 型 Connections（LowerPane 焦点同步与分片状态同步）整体迁入，行为
// 逐字保留。组件不直接碰 appBridge / upperPane / typingPage，一律
// 发信号，由 TypingPage 接信号后执行（与 TypingToolRequests 等
// typing 组件不直引业务对象的惯例一致）。
//
// 同步与原内联实现一一对应（两处 Connections，守卫各不相同，不可
// 合并为一路——合并会改掉其中一方的守卫语义）：
//   LowerPane 焦点同步：内部 Connections 以组件的 lowerPane 属性为
//     target、active 属性为开关，页面以 lowerPane: lowerPane 与
//     active: typingPage.active 供给（与原 Connections 的 target
//     与 enabled: typingPage.active 守卫等价）；信号到达时只发
//     lowerPaneFocusRequested(hasFocus)，接线调
//     appBridge.setLowerPaneFocused(hasFocus)，原体逐字搬运；
//   分片状态同步：内部 Connections 以组件的 bridge 属性为 target、
//     bridge 非空为开关，页面以 bridge: appBridge 供给（与原
//     Connections 的 target 与 enabled: appBridge !== null 守卫
//     等价）；sliceStatusChanged 到达时只发 sliceStatusRequested，
//     接线只改 typingSliceStatus.sliceStatusText、达标条件文本不动
//     （与 TypingSliceStatus 的“状态信号只改状态文本”约定一致）；
//     sliceModeChanged 到达时只发 sliceModeRequested，接线调
//     typingSliceStatus.sync，从 appBridge 取值后成对传入。
// 注意：bridge 以 var 属性供给（appBridge 是上下文注入的 QObject，
// 不是 Item，不能用 Item 类型属性承接）；lowerPane 是 Item，沿用
// TypingToolRequests 的 toolLine 供给惯例。组件不直引 sliceStatus，
// 状态写入与成对同步一律由接线方执行。
import QtQuick 2.15
import RinUI

Item {
    id: root

    // 同步源：TypingPage 的 appBridge，由页面以 bridge: appBridge
    // 供给（id 作用域内前向引用，实例化顺序不影响绑定）。
    property var bridge: null

    // 同步源：TypingPage 的 LowerPane 实例，由页面以
    // lowerPane: lowerPane 供给。
    property Item lowerPane: null

    // 焦点同步开关：页面以 typingPage.active 供给，页面非活跃时
    // 不转发焦点变化（分片状态同步不受此开关约束，见下）。
    property bool active: false

    // 焦点变化转发（调用方执行 appBridge.setLowerPaneFocused）。
    signal lowerPaneFocusRequested(bool hasFocus)

    // 分片状态文本转发（调用方只改 typingSliceStatus.sliceStatusText）。
    signal sliceStatusRequested(string status)

    // 分片模式变化转发（调用方调 typingSliceStatus.sync 成对同步）。
    signal sliceModeRequested

    // 主题深浅转发（ADR-806：调用方调 appBridge.setDarkMode，
    // 上栏已打字符按新配色重着色、错字下划线为非颜色线索）。
    signal darkModeRequested(bool dark)

    // 光标/字体状态变化需要守卫，防止页面切换后旧事件干扰——
    // 此处是焦点同步：页面非活跃时 LowerPane 焦点变化不转发。
    Connections {
        target: root.lowerPane
        enabled: root.active

        function onLowerPaneFocusChanged(hasFocus) {
            root.lowerPaneFocusRequested(hasFocus);
        }
    }

    // 分片状态同步不受页面 active 守卫约束，只守卫 bridge 非空——
    // 原 Connections 的 enabled: appBridge !== null 在此等价为
    // enabled: root.bridge !== null；bridge 为空时 target 亦为空，
    // 两路信号均不分发。
    Connections {
        target: root.bridge
        enabled: root.bridge !== null

        function onSliceStatusChanged(status) {
            root.sliceStatusRequested(status);
        }

        function onSliceModeChanged() {
            root.sliceModeRequested();
        }
    }

    // 主题深浅同步（ADR-806）：启动先发一次当前值，之后随
    // Theme.currentTheme 变化转发；currentTheme 未就绪时跳过，
    // 下次切换补上。不受页面 active 守卫约束——后台切主题，
    // 回到跟打页时已打字符也应是新配色。
    function _emitDarkMode() {
        if (Theme.currentTheme)
            root.darkModeRequested(Theme.currentTheme.isDark === true);
    }
    Component.onCompleted: _emitDarkMode()
    Connections {
        target: Theme

        function onCurrentThemeChanged() {
            root._emitDarkMode();
        }
    }
}
