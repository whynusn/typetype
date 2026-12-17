// TypingTotalsBar.qml — 底部合计条（跟打页：窗口标题 + 今日/总字数）
// 从 TypingPage.qml 抽出：只负责展示，不直接碰 appBridge；
// 派生文案由调用方拼好后传入，外层 Layout 由调用方控制。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Rectangle {
    id: root

    // 展示属性（调用方从 appBridge 传入；无 appBridge 时传空串）
    property string titleText: "TypeType"
    property string statsText: ""

    color: Theme.currentTheme
        ? Theme.currentTheme.colors.cardColor
        : Utils.fallbackSurfaceColor
    border.color: Theme.currentTheme
        ? Theme.currentTheme.colors.dividerBorderColor
        : Utils.fallbackSecondaryTextColor
    border.width: 1

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 12

        Text {
            Layout.fillWidth: true
            text: root.titleText
            elide: Text.ElideRight
            typography: Typography.Body
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textSecondaryColor
                : Utils.fallbackSecondaryTextColor
        }

        Text {
            text: root.statsText
            elide: Text.ElideRight  // ADR-819：窄窗省略不撑宽
            Layout.minimumWidth: 0
            typography: Typography.Body
            font.bold: true
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textColor
                : Utils.fallbackTextColor
        }
    }
}
