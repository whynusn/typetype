// AiLoadingBar.qml — AI 生成中提示条（跟打页顶部）
// 从 TypingPage.qml 抽出：纯展示，无属性、无信号；可见性与外层 Layout 由调用方控制。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Rectangle {
    id: root

    color: Theme.currentTheme
        ? Theme.currentTheme.colors.subtleSecondaryColor
        : Utils.fallbackSurfaceColor

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 8

        BusyIndicator {
            Layout.preferredWidth: 16
            Layout.preferredHeight: 16
            running: parent.parent.visible
        }

        Text {
            text: qsTr("AI 正在生成文本")
            typography: Typography.Body
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textSecondaryColor
                : Utils.fallbackSecondaryTextColor
        }
    }
}
