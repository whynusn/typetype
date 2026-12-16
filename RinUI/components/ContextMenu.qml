import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import "../themes"
import "../components"


Popup {
    id: contextMenu

    // 选中信号 / Signal //
    signal itemSelected(int index)

    property alias model: listView.model
    property alias currentIndex: listView.currentIndex
    property int maximumHeight: 300  // 最大高度
    property string textRole: ""
    property bool keyboardNavigation: false

    implicitWidth: 100
    implicitHeight: Math.min(listView.contentHeight + 6, maximumHeight)
    y: parent.height
    height: implicitHeight
    closePolicy: Popup.CloseOnPressOutside
    focus: true

    // 展开动画：当 height 随 implicitHeight 变化时平滑过渡
    // 首次打开时 contentHeight 从 0 变为正确值，height 跟随 implicitHeight 自然展开
    Behavior on height {
        NumberAnimation {
            duration: Utils.animationSpeedMiddle
            easing.type: Easing.OutQuint
        }
    }

    // 内容 / ListView //
    contentItem: ListView {
        id: listView
        clip: true
        focus: true
        spacing: 0
        anchors.fill: parent  // 清除边距
        anchors.topMargin: 2
        anchors.bottomMargin: 2

        // 垂直滚动条 / Vertical ScrollBar //
        ScrollBar.vertical: ScrollBar {
            id: scrollBar
            policy: ScrollBar.AsNeeded
            visible: contextMenu.opened
        }
        model: control.popup.visible ? control.delegateModel : null

        // 选择器 / Selection //
        delegate: ItemDelegate {
            id: delegate
            width: listView.width
            height: text.implicitHeight + 20  // 自适应
            highlighted: ListView.isCurrentItem  // 当前项高亮
            focusPolicy: Qt.StrongFocus

            background: Rectangle {
                id: itemBg
                anchors.fill: parent
                anchors.leftMargin: 5
                anchors.rightMargin: 5
                anchors.topMargin: 3
                radius: Theme.currentTheme.appearance.buttonRadius
                color: pressed
                    ? Theme.currentTheme.colors.subtleTertiaryColor
                    : (highlighted || hovered)
                        ? Theme.currentTheme.colors.subtleSecondaryColor
                        : Theme.currentTheme.colors.subtleColor

                Text {
                    Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                    id: text
                    anchors.fill: parent
                    anchors.leftMargin: 11
                    anchors.rightMargin: 11
                    anchors.topMargin: 6
                    anchors.bottomMargin: 8
                    verticalAlignment: Text.AlignVCenter

                    typography: Typography.Body
                    wrapMode: Text.Wrap
                    text: model[contextMenu.parent.textRole]
                }

                // 选择指示器
                Indicator {
                    currentItemHeight: itemBg.height
                    visible: highlighted
                }

                // accessibility
                FocusIndicator {
                    control: parent
                    visible: highlighted && keyboardNavigation
                }

                Behavior on color { ColorAnimation { duration: Utils.appearanceSpeed; easing.type:Easing.InOutQuart } }
            }

            Keys.onUpPressed: {
                contextMenu.keyboardNavigation = true
                listView.decrementCurrentIndex()
            }

            Keys.onDownPressed: {
                contextMenu.keyboardNavigation = true
                listView.incrementCurrentIndex()
            }

            onClicked: {
                contextMenu.close()
                listView.currentIndex = index
                contextMenu.itemSelected(index)
            }
        }
    }

    // 背景 / Background //
    background: Rectangle {
        id: background
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundAcrylicColor
        border.color: Theme.currentTheme.colors.controlBorderColor

        // 阴影 / Shadow //
        layer.enabled: true
        layer.effect: Shadow {
            id: shadow
            style: "flyout"
            source: background
        }
    }

    // 按钮 / Button //


    // Behavior on y removed: dropdown should expand in-place without vertical sliding

    enter: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: contextMenu
                property: "opacity"
                from: 0
                to: 1
                duration: 70
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: scrollBar
                property: "opacity"
                from: 0
                to: 1
                duration: 1000
                easing.type: Easing.InOutCubic
            }
        }
    }
    exit: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: contextMenu
                property: "opacity"
                from: 1
                to: 0
                duration: 150
                easing.type: Easing.InOutQuart
            }
        }
    }
}
