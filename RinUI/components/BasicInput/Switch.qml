import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import "../../themes"
import "../../components"


Switch {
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

    // width: 40
    // ADR-810：点按目标高 20 < WCAG 2.5.8 下限 24（其余控件
    // 均 >=32）；命中高提到 32 与 Button/ComboBox 对齐，轨道
    // 仍 40x20 居中，视觉不变、只是上下各多 6px 可点区。
    implicitHeight: 32

    property color backgroundColor: Theme.currentTheme.colors.controlSecondaryColor
    property color primaryColor: Theme.currentTheme.colors.primaryColor
    property string checkedText: qsTr("On")
    property string uncheckedText: qsTr("Off")

    // accessibility
    FocusIndicator {
        control: parent
        // radius: 999
    }

    // 背景 / Background
    background: Rectangle {
        id: background
        width: 40
        height: 20
        anchors.verticalCenter: parent.verticalCenter
        radius: height / 2
        color: checked ? primaryColor :
            hovered ? Theme.currentTheme.colors.controlTertiaryColor : backgroundColor

        // 边框 / Border
        border.color: checked ? "transparent" : Theme.currentTheme.colors.controlBorderStrongColor
        border.width: Theme.currentTheme.appearance.borderWidth

        Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuart } }
    }

    // 指示器 / Indicator //
    indicator: Rectangle {
        id: indicator
        width: pressed && enabled ? background.height - 3:
            hovered  && enabled ? background.height - 3 * 2 : background.height - 4 * 2
        height: (hovered || pressed) && enabled ? background.height - 3 * 2 : background.height - 4 * 2

        anchors.verticalCenter: background.verticalCenter
        radius: height / 2
        color: checked ? Theme.currentTheme.colors.textOnAccentColor : Theme.currentTheme.colors.controlBorderStrongColor

        Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuart } }

        Behavior on x { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
        Behavior on height { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }

        x: (hovered || pressed) && enabled
            ? visualPosition * (background.width - 3 - width) + (checked ? 0 : 3)
            : visualPosition * (background.width - 8 - width) + 4
    }

    contentItem: Row {
        anchors.left: parent.left
        anchors.verticalCenter: parent.verticalCenter
        spacing: 12
        Rectangle { width: 40; height: 20; color: "transparent" }  // 占位符

        Text {
            Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
            text: (root.text === '') ? root.checked ? checkedText : uncheckedText : root.text
        }
    }

    // 状态变化
    states: [
        State {
            name: "disabledSwitch"
            when: !root.enabled
            PropertyChanges {
                target: root
                opacity: 0.2169
                primaryColor: Theme.currentTheme.colors.disabledColor
            }
        },
        State {
            name: "pressedSwitch"
            when: pressed
            PropertyChanges {
                target: background
                opacity: 0.8
            }
        },
        State {
            name: "hoveredSwitch"
            when: hovered
            PropertyChanges {
                target: background
                opacity: 0.9
            }
        }
    ]

    // 动画
    Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type: Easing.OutQuart } }
}
