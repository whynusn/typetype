import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import QtQuick.Layouts 2.15
import Qt5Compat.GraphicalEffects
import "../../themes"
import "../../components"

Button {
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
    property color primaryColor: Theme.currentTheme.colors.primaryColor
    property color textColor: Theme.currentTheme.colors.textColor
    property alias color: root.backgroundColor
    property color backgroundColor: flat ? Theme.currentTheme.colors.subtleSecondaryColor :
        highlighted ? primaryColor : Theme.currentTheme.colors.controlColor
    // default property alias icon.source: icon.source
    // property alias size: text.font.pixelSize
    property alias radius: background.radius

    property bool hoverable: true  // 是否可悬停
    property bool accessibliityIndicator: true  // 是否显示辅助提示
    property string suffixIconName: ""  // 后缀图标

    readonly property color hoverColor: !highlighted && !flat
        ? Theme.currentTheme.colors.controlSecondaryColor : backgroundColor
    icon.width: font.pixelSize * 1.3
    icon.height: font.pixelSize * 1.3


    // accessibility
    FocusIndicator {
        control: parent
        opacity: accessibliityIndicator
    }

    padding: 6
    topPadding: 5
    bottomPadding: 7

    background: Rectangle {
        id: background
        anchors.fill: parent
        color: hovered ? hoverColor : backgroundColor
        radius: Theme.currentTheme.appearance.buttonRadius

        border.width: Theme.currentTheme.appearance.borderWidth  // 边框宽度 / Border Width
        border.color: flat ? "transparent" :
            enabled ? highlighted ? primaryColor : Theme.currentTheme.colors.controlBorderColor :
            highlighted ? Theme.currentTheme.colors.disabledColor : Theme.currentTheme.colors.controlBorderColor

        // 裁切
        layer.enabled: true
        layer.smooth: true
        layer.effect: OpacityMask {
            maskSource: Rectangle {
                width: background.width
                height: background.height
                radius: background.radius
            }
        }

        // 底部border
        Rectangle {
            id: indicator
            width: parent.width
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            height: Theme.currentTheme.appearance.borderWidth

            color: flat ? "transparent" :
                enabled ? highlighted ? Theme.currentTheme.colors.controlAccentBottomBorderColor
                        : Theme.currentTheme.colors.controlBottomBorderColor
                    : "transparent"
        }

        Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type: Easing.OutQuart } }
        opacity: flat && !hovered || !hoverable ? 0 : 1
    }

    implicitWidth: Math.max(row.implicitWidth + 26, 40)
    implicitHeight: Math.max(text.height + 12, 32)

    contentItem: Item {
        clip: true
        anchors.fill: parent

        Row {
            id: row
            spacing: 8
            anchors.centerIn: parent
            IconWidget {
                id: iconWidget
                property bool isSetedIcon: icon || source.toString()
                // size: icon || source > 0 ? text.font.pixelSize * 1.3 : 0  // 图标大小 / Icon Size
                width: isSetedIcon ? root.icon.width : 0  // 图标大小 / Icon Size
                height: isSetedIcon ? root.icon.height : 0  // 图标大小 / Icon Size
                icon: root.icon.name
                source: root.icon.source
                y: 0.25
                color: {
                    if (icon.color) return icon.color
                    if (!enabled) {
                        return flat 
                            ? Theme.currentTheme.colors.disabledColor 
                            : (highlighted 
                                ? Theme.currentTheme.colors.textOnAccentColor 
                                : Theme.currentTheme.colors.textColor)
                    }
                    if (highlighted) {
                        return flat 
                            ? Theme.currentTheme.colors.textAccentColor 
                            : Theme.currentTheme.colors.textOnAccentColor
                    }
                    return Theme.currentTheme.colors.textColor
                }
            }
            Text {
                Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                id: text
                typography: Typography.Body
                text: root.text
                color: highlighted ? flat ? Theme.currentTheme.colors.textAccentColor :
                    Theme.currentTheme.colors.textOnAccentColor : Theme.currentTheme.colors.textColor
            }
            // 后缀图标
            IconWidget {
                id: suffixIcon
                size: 12
                height: parent.height
                icon: root.suffixIconName
                color: Theme.currentTheme.colors.textSecondaryColor
                visible: root.suffixIconName !== ""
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
                opacity: 0.65
                backgroundColor: highlighted 
                    ? Theme.currentTheme.colors.disabledColor 
                    : Theme.currentTheme.colors.controlColor
            }
            PropertyChanges {
                target: text
                color: flat 
                    ? Theme.currentTheme.colors.disabledColor 
                    : (highlighted 
                        ? Theme.currentTheme.colors.textOnAccentColor
                        : Theme.currentTheme.colors.textColor)
            }
        },
        State {
            name: "pressed"
            when: pressed
            PropertyChanges {
                target: root;
                opacity: !highlighted && !flat ? 0.7 : 0.65
                backgroundColor:  !highlighted && !flat ? Theme.currentTheme.colors.controlTertiaryColor : backgroundColor
            }
        },
        State {
            name: "hovered"
            when: hovered && hoverable
            PropertyChanges {
                target: root;
                opacity: !highlighted && !flat ? 1 : 0.875
            }
        }
    ]
}
