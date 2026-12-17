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
            Layout.minimumWidth: 0
            text: root.titleText
            // ADR-825：合计条高固定（30×倍率），标题此前在窄宽×
            // 大字下换行成两行（200%×560 高 82 > 条高 60），下半
            // 被窗底裁掉。单行省略，完整标题仍在窗口标题栏。
            maximumLineCount: 1
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
            typography: Typography.Body
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textSecondaryColor
                : Utils.fallbackSecondaryTextColor
        }

        Text {
            text: root.statsText
            elide: Text.ElideRight  // ADR-819：窄窗省略不撑宽
            maximumLineCount: 1  // ADR-825：与标题同口径单行
            wrapMode: Text.NoWrap
            Layout.minimumWidth: 0
            typography: Typography.Body
            font.bold: true
            color: Theme.currentTheme
                ? Theme.currentTheme.colors.textColor
                : Utils.fallbackTextColor
        }
    }
}
