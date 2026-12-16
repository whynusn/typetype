import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import "../../themes"
import "../../components"


Dialog {
    id: root

    property bool titleBarVisible: false

    anchors.centerIn: Overlay.overlay  // Center in the overlay
    closePolicy: Popup.NoAutoClose  // 更符合fds规范

    padding: 24
    topPadding: 24
    bottomPadding: 24
    implicitWidth: Math.max(Utils.dialogMinimumWidth, Math.min(implicitContentWidth + 48, Utils.dialogMaximumWidth))

    contentItem: ColumnLayout {
        spacing: 12
        Text {
            Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
            Layout.fillWidth: true
            typography: Typography.Subtitle
            text: root.title
        }
    }


    header: Item {}

    // 定制footer
    footer: DialogButtonBox {
        id: buttonBox
        standardButtons: root.standardButtons
    }

    // 背景 + 阴影：阴影是背景矩形的独立兄弟项（z 在下），背景矩形本身
    // 不再挂 layer.effect。离屏渲染画不出 layer 层时，背景仍不透明；
    // 见 RinUI/LOCAL_MODIFICATIONS.md 修改 8。
    background: Item {
        anchors.fill: parent

        Shadow {
            style: "dialog"
            source: backgroundRect
        }

        Rectangle {
            id: backgroundRect
            anchors.fill: parent
            color: Theme.currentTheme.colors.backgroundAcrylicColor
            border.color: Theme.currentTheme.colors.windowBorderColor
            border.width: 1
            radius: Theme.currentTheme.appearance.windowRadius

            Behavior on color {
                ColorAnimation {
                    duration: Utils.animationDuration(Utils.backdropEnabled ? 0 : 150)
                }
            }
        }
    }

    Overlay.modal: Rectangle {
        color: Theme.currentTheme.colors.backgroundSmokeColor
    }

    // 动画 / Animation //
    enter: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                from: 0
                to: 1
                duration: Utils.animationDuration(Utils.appearanceSpeed)
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: root
                property: "scale"
                from: 1.1
                to: 1
                duration: Utils.animationDuration(Utils.animationSpeedMiddle)
                easing.type: Easing.OutQuint
            }
        }
    }

    exit: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                from: 1
                to: 0
                duration: Utils.animationDuration(100)
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: root
                property: "scale"
                from: 1
                to: 1.1
                duration: Utils.animationDuration(Utils.animationSpeedMiddle)
                easing.type: Easing.OutQuint
            }
        }
    }
}
