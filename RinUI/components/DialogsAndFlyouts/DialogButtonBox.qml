import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import "../../components"


DialogButtonBox {
    id: buttonBox

    implicitWidth: 320

    // ADR-823（本地修改 34）：与 Dialog 同口径的紧凑档（窗高 ≤640
    // 时上下 padding 24→12）；无按钮时 padding 归零、背景不画——
    // 此前晴发文登录等无标准按钮弹窗页脚是 48px 纯 padding 空条。
    readonly property bool _compactChrome:
        Overlay.overlay ? Overlay.overlay.height <= 640 : false

    background: Rectangle {
        visible: buttonBox.count > 0
        anchors.fill: parent
        color: Theme.currentTheme.colors.backgroundColor
        border.color: Theme.currentTheme.colors.windowBorderColor
        radius: Theme.currentTheme.appearance.windowRadius

        Rectangle {
            anchors.top: parent.top
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.margins: 1
            height: parent.radius
            color: parent.color
        }
    }

    padding: 24
    topPadding: count > 0 ? (_compactChrome ? 12 : 24) : 0
    bottomPadding: count > 0 ? (_compactChrome ? 12 : 24) : 0
    spacing: 8

    alignment: undefined

    contentItem: RowLayout {
        spacing: buttonBox.spacing

        Repeater {
            model: buttonBox.contentModel
        }
    }

    delegate: Button {
        Layout.alignment: Qt.AlignRight
        Layout.preferredWidth: buttonBox.availableWidth / 2
        Layout.fillWidth: !(buttonBox.count === 1)
        highlighted: DialogButtonBox.buttonRole === DialogButtonBox.AcceptRole  // 高亮
    }
}
