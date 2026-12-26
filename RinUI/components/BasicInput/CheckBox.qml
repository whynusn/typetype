import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import "../../themes"
import "../../components"


CheckBox {
    id: root

    // ADR-832：Enter/Return 激活（QQC AbstractButton 原生只有
    // Space，探针实证聚焦 Button/Switch 按 Enter 纹丝不动；
    // 导航项 ADR-831 已单独补过，现收口到按钮族基类单点，
    // ToolButton/PillButton 等根为本类自动继承）。只认无修饰
    // （小键盘 Enter 带 KeypadModifier），Ctrl/Alt+Enter 留给
    // 上层快捷键；长按重复只在 autoRepeat 时连发，与 Space
    // 口径一致；click() 与鼠标点击同路（toggled/clicked 全发）。
    Keys.onReturnPressed: function(event) { _enterActivate(event) }
    Keys.onEnterPressed: function(event) { _enterActivate(event) }
    // ADR-835：QQC AbstractButton 原生 Space 无视修饰键——
    // Ctrl/Alt+Shift+Space 照样激活/切换（探针实证 Switch
    // Ctrl+Space 翻转），与 ADR-832 Enter 只认无修饰不一致，
    // 组合键本应留给输入法/系统/上层快捷键。带修饰吞键不
    // 激活；无修饰不设 accepted，原生 Space 按压/释放不变。
    Keys.onPressed: function(event) { _spaceGuard(event) }
    function _spaceGuard(event) {
        if (event.key === Qt.Key_Space
                && event.modifiers !== Qt.NoModifier
                && event.modifiers !== Qt.KeypadModifier)
            event.accepted = true
    }
    function _enterActivate(event) {
        if (event.modifiers !== Qt.NoModifier
                && event.modifiers !== Qt.KeypadModifier)
            return
        event.accepted = true
        if (!enabled || (event.isAutoRepeat && !autoRepeat))
            return
        click()
    }
    property color backgroundColor: Theme.currentTheme.colors.controlSecondaryColor
    property color primaryColor: Theme.currentTheme.colors.primaryColor

    spacing: 8

    // accessibility
    FocusIndicator {
        control: parent
    }

    contentItem: Text {
        Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
        leftPadding: root.indicator.width + root.spacing
        verticalAlignment: Text.AlignVCenter

        text: root.text
    }

    // 指示器 / indicator //
    indicator: Rectangle {
        id: background
        width: 20
        height: 20
        x: root.leftPadding
        y: parent.height / 2 - height / 2
        radius: Theme.currentTheme.appearance.buttonRadius
        color: checkState !== Qt.Unchecked ? primaryColor :
            hovered ? Theme.currentTheme.colors.controlTertiaryColor : backgroundColor
        // 边框 / Border
        border.color: checkState !== Qt.Unchecked ? "transparent" : Theme.currentTheme.colors.controlBorderStrongColor
        border.width: Theme.currentTheme.appearance.borderWidth

        Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuart } }
        Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type: Easing.OutQuart } }

        // 指示器 / Indicator //
        Rectangle {
            id: mask
            anchors.verticalCenter: background.verticalCenter
            anchors.left: background.left
            anchors.leftMargin: 4
            width: checkState !== Qt.Unchecked ? 12 : 0
            height: 12
            clip: true
            color: "transparent"

            Behavior on width { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeedMiddle); easing.type: Easing.OutQuint } }

            IconWidget {
                id: indicator
                icon: checkState !== Qt.PartiallyChecked
                    ? "ic_fluent_checkmark_20_filled" :
                    "ic_fluent_subtract_20_regular"
                size: 12
                color: Theme.currentTheme.colors.textOnAccentColor

                Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type: Easing.OutQuart } }
            }
        }
    }

    Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type: Easing.OutQuart } }

    // 状态变化
    states: [
        State {
        name: "disabled"
            when: !enabled
            PropertyChanges {
                target: root
                opacity: 0.4
                primaryColor: Theme.currentTheme.colors.disabledColor
            }
        },
        State {
            name: "pressed"
            when: pressed
            PropertyChanges {
                target: background;
                opacity: 0.65
            }
        },
        State {
            name: "hovered"
            when: hovered
            PropertyChanges {
                target: background;
                opacity: 0.875
            }
        }
    ]
}
