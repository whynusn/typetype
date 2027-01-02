// PausedBar.qml — 已暂停提示条（跟打页）
// 从 TypingPage.qml 抽出：纯展示，无属性、无信号；可见性与外层 Layout 由调用方控制。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Rectangle {
    id: root

    color: Theme.currentTheme ? Theme.currentTheme.colors.subtleSecondaryColor : Utils.fallbackSurfaceColor

    Text {
        anchors.centerIn: parent
        text: qsTr("已暂停")
        color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
    }
}
