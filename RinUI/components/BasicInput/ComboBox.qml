import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import Qt5Compat.GraphicalEffects
import "../../themes"
import "../../components"


ComboBox {
    id: root

    // 属性 / Properties
    property real controlRadius: Theme.currentTheme.appearance.buttonRadius
    property string placeholderText: ""
    property alias maximumHeight: menu.maximumHeight
    property string headerText: ""

    // ADR-801：本体名是调用方标签（如「排序方式」），当前值走
    // description——QQC ComboBox 无 value 接口，不给则读屏只报
    // 标签、不知道当前选了什么。未选（displayText 空）不报假值。
    Accessible.description: displayText

    implicitWidth: Math.max(contentItem.implicitWidth + 50, 60)
    // implicitHeight: contentItem.implicitHeight + 12

    padding: 0

    // accessibility
    FocusIndicator {
        Indicator {
            id: focusIndicator
            anchors.left: parent.left
            anchors.leftMargin: 2
            anchors.verticalCenter: parent.verticalCenter
        }
        anchors.margins: -1
        control: parent
    }


    // 背景 / Background //
    background: Rectangle {
        id: background
        anchors.fill: parent
        color: Theme.currentTheme.colors.controlColor
        radius: Theme.currentTheme.appearance.buttonRadius

        border.width: Theme.currentTheme.appearance.borderWidth  // 边框宽度 / Border Width
        border.color: Theme.currentTheme.colors.controlBorderColor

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

        // 底部指示器 / indicator //
        // ADR-811：底边是输入类控件的边界标识（WCAG 1.4.11
        // 非文字对比度下限 3:1）。旧 controlBottomBorderColor
        // 浅色 alpha 0.16 仅 1.45:1、深色 alpha 0.03 仅
        // 1.01:1，边界几乎不可见；与 TextField/TextArea/
        // SpinBox 同族对齐 textControlBorderColor（浅 3.30 /
        // 深 5.68），聚焦时同族走 primary + 高 2。
        Rectangle {
            id: indicator
            width: parent.width
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            radius: 999
            height: root.activeFocus ? Theme.currentTheme.appearance.borderWidth * 2 : Theme.currentTheme.appearance.borderWidth

            color: root.activeFocus ? Theme.currentTheme.colors.primaryColor : Theme.currentTheme.colors.textControlBorderColor

            Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
            Behavior on height { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
        }

        Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type: Easing.OutQuart } }
        opacity: flat && !hovered ? 0 : 1
    }

    // 指示器 / Indicator //
    indicator: ToolButton {
        id: dropIndicator
        flat: true
        width: 32
        height: 24
        focusPolicy: editable ? Qt.StrongFocus : Qt.NoFocus
        anchors.right: parent.right
        anchors.margins: 4
        anchors.verticalCenter: parent.verticalCenter
        icon.name: "ic_fluent_chevron_down_20_regular"
        Accessible.name: qsTr("展开选项")
        size: 14
        color: Theme.currentTheme.colors.textSecondaryColor
        hoverable: editable

        onClicked: menu.open()
    }

    // 清空按钮（仅可编辑时显示，位于下拉图标左侧）
    ToolButton {
        id: clearButton
        flat: true
        width: 24
        height: 24
        focusPolicy: root.editable ? Qt.StrongFocus : Qt.NoFocus
        anchors.right: dropIndicator.left
        anchors.rightMargin: 4
        anchors.verticalCenter: parent.verticalCenter
        icon.name: "ic_fluent_dismiss_20_regular"
        Accessible.name: qsTr("清除")
        size: 14
        color: Theme.currentTheme.colors.textSecondaryColor
        hoverable: root.editable
        visible: root.editable && root.displayText.length > 0

        onClicked: {
            root.editText = ""
            root.currentIndex = -1
        }
    }


    contentItem: TextField {
        id: text
        // ADR-801：内层输入框此前是无名 EditableText 节点。不可
        // 编辑时值已由本体 description 承载，ignored 去重；可编辑
        // 时焦点落在这里，名取本体标签。
        Accessible.name: root.Accessible.name
        Accessible.ignored: !root.editable
        anchors.fill: parent
        text: root.displayText
        editable: root.editable
        frameless: true
        placeholderText: root.placeholderText
        clearEnabled: false
    }

    // 弹出菜单 / Menu //
    popup: ContextMenu {
        id: menu
        // ADR-801：弹窗/列表名取本体标签，打开时读屏先定位语境。
        accessibleName: root.Accessible.name
        width: root.width
        model: root.model
        currentIndex: root.currentIndex

        function handleItemSelected(index) {
            root.currentIndex = index
            return true
        }
        onItemSelected: (index) => handleItemSelected(index)
    }

    // 动画
    Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(150); easing.type: Easing.OutQuart } }
    Behavior on implicitWidth { NumberAnimation { duration: Utils.animationDuration(100); easing.type: Easing.InOutQuart } }


    // 状态变化
    states: [
        State {
        name: "disabled"
            when: !enabled
            PropertyChanges {  // 禁用时禁止改变属性
                target: root;
                opacity: 0.4
            }
        },
        State {
            name: "pressed"
            when: pressed
            PropertyChanges {
                target: root;
                opacity: 0.7
            }
            PropertyChanges {
                target: background;
                color: Theme.currentTheme.colors.controlTertiaryColor
            }
        },
        State {
            name: "hovered"
            when: hovered
            PropertyChanges {
                target: background;
                opacity: 1
                color: Theme.currentTheme.colors.controlSecondaryColor
            }
        }
    ]
}
