import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import QtQuick.Shapes 1.15
import "../../themes"
import "../../components"

ToolTip {
    id: tooltip
    timeout: -1  // 显示时长
    text: "Tooltip"

    // ADR-814（WCAG 1.4.13 悬停/焦点内容）：此前提示只能靠
    // 移开指针或焦点消失——Esc 关不掉（探针实证：获焦提示
    // 按 Esc 后 visible 不变），指针移到提示本身上时触发
    // 控件失悬停、提示随即消失（放大镜/手抖用户没法把指针
    // 移到提示上读）。修法：hovered 暴露给调用方并入
    // visible 绑定（指针在提示上也保持显示）；Esc 置
    // dismissed 只隐藏视觉、不动 visible 绑定（直接 close
    // 会打断调用方的绑定、提示此后永不再现），visible 变
    // false 时复位，下次悬停/获焦正常再现。两个提示同时
    // 可见时 Esc 快捷键歧义，Qt 只通知其中一个的歧义回调
    // （探针实证），故歧义回调同样解除、连按 Esc 逐个关。
    readonly property bool hovered: tipHover.hovered
    property bool dismissed: false

    onVisibleChanged: {
        if (!visible)
            dismissed = false
    }

    Shortcut {
        sequence: "Escape"
        enabled: tooltip.visible && !tooltip.dismissed
        onActivated: tooltip.dismissed = true
        onActivatedAmbiguously: tooltip.dismissed = true
    }

    // 公共属性 / Common Properties
    property color backgroundColor: Theme.currentTheme.colors.backgroundAcrylicColor
    property color borderColor: Theme.currentTheme.colors.cardBorderColor
    property color textColor: Theme.currentTheme.colors.textColor
    property real controlRadius: Theme.currentTheme.appearance.buttonRadius

    function updateStyle() {
        backgroundColor = Theme.currentTheme.colors.backgroundAcrylicColor
        borderColor = Theme.currentTheme.colors.cardBorderColor
        textColor = Theme.currentTheme.colors.textColor
        controlRadius = Theme.currentTheme.appearance.buttonRadius
    }

    // 主题切换 / Theme Switching
    Connections {
        target: Theme
        function onCurrentThemeChanged() {
            updateStyle()
        }
    }

    Component.onCompleted: updateStyle()


    // 颜色动画 / Color Animation
    Behavior on backgroundColor { ColorAnimation { duration: Utils.animationDuration(150); easing.type: Easing.OutQuart } }
    Behavior on textColor { ColorAnimation { duration: Utils.animationDuration(150); easing.type: Easing.OutQuart } }
    Behavior on borderColor { ColorAnimation { duration: Utils.animationDuration(150); easing.type: Easing.OutQuart } }

    property string tipText: text  // 传递 tip 文字

    contentItem: Text {
        id: tooltipText
        anchors.centerIn: background
        typography: Typography.Caption
        text: tipText
        // ADR-814：Esc 解除只藏视觉（见 dismissed 注释）
        opacity: tooltip.dismissed ? 0 : 1
    }

    background: Rectangle {
        id: background
        width: tooltipText.width + 20
        height: tooltipText.height + 14
        anchors.horizontalCenter: parent.horizontalCenter
        y: -6
        opacity: tooltip.dismissed ? 0 : 1

        // ADR-814：指针移到提示上不消失（hovered 供调用方
        // 并入 visible 绑定）；HoverHandler 只跟移动、不接
        // 按压，不吞触发控件的点击。
        HoverHandler {
            id: tipHover
        }

        radius: controlRadius
        color: backgroundColor
        border.color: borderColor

        layer.enabled: true
        layer.effect: Shadow {
            style: "tooltip"
            source: background
        }
    }

    // 动画 / Animation //
    enter: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: tooltip
                property: "opacity"
                from: 0
                to: 1
                duration: Utils.animationDuration(250)
                easing.type: Easing.InOutQuart
            }
        }
    }
    exit: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: tooltip
                property: "opacity"
                from: 1
                to: 0
                duration: Utils.animationDuration(300)
                easing.type: Easing.InOutQuart
            }
        }
    }
}
