import QtQuick 2.15
import "../themes"

Item {
    id: root
    anchors.fill: parent
    z: 9999

    required property Item control
    property real radius: Theme.currentTheme.appearance.buttonRadius
    // ADR-813：调用方可关掉本环（如 frameless 内层输入框，
    // 焦点环由外层控件承载，避免双环）；默认开，旧调用不变。
    property bool active: true

    visible: root.active && control.activeFocus &&
         (control.focusReason === Qt.TabFocusReason ||
          control.focusReason === Qt.BacktabFocusReason)

    Rectangle {
        anchors.fill: parent
        anchors.margins: -(2 + 1) + Theme.currentTheme.appearance.borderWidth
        color: "transparent"
        border.width: 2
        border.color: Theme.currentTheme.colors.focusBorderOuter
        radius: root.radius

        // inner
        Rectangle {
            anchors.fill: parent
            anchors.margins: parent.border.width
            radius: root.radius
            color: "transparent"
            border.color: Theme.currentTheme.colors.focusBorderInner
        }
    }
}
