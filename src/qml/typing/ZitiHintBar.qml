// ZitiHintBar.qml — 字帖提示条（跟打页：当前字帖方案 + 提示文本）
// 从 TypingPage.qml 抽出：只负责展示，不直接碰 appBridge；
// 可见性与外层 Layout 由调用方控制（与 SliceStatusBar 等 typing 组件一致）。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Rectangle {
    id: root

    // 展示属性（调用方从 appBridge / typingZitiHint.currentHint 传入）
    property string schemeText: ""
    property string hintText: ""

    radius: 4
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
        spacing: 8

        Text {
            text: root.schemeText
            elide: Text.ElideRight  // ADR-819
            Layout.minimumWidth: 0
            typography: Typography.Caption
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textSecondaryColor
                : Utils.fallbackSecondaryTextColor
        }

        Text {
            Layout.fillWidth: true
            text: root.hintText
            elide: Text.ElideRight
            typography: Typography.BodyStrong
            font.bold: true
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textColor
                : Utils.fallbackTextColor
        }
    }
}
