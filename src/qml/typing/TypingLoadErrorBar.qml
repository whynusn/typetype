// TypingLoadErrorBar.qml — 载文失败持久错误行（ADR-451，R4 第三遍，I10）
// 载文失败此前只有两件事：loadErrorMessage 存起来（全页无任何控件渲染
// 它）+ 瞬时 toast；toast 一过页面回到默认文本，看不出失败、没有重试
// 入口。本行把错误变成持久态：红字错误信息 +「重试」按钮，错误由下次
// 成功载文清掉（TypingPaneTextHandler 已有清入口）。
// R2 例外：用户必须立刻行动的错误，原因 + 可操作项保留在错误态区域里，
// 不是一段说明文字。组件只负责展示与发信号，不直接碰 appBridge；
// 重试动作由调用方（TypingPage）按失败 kind 分发（见该文件接线）。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

Rectangle {
    id: root

    // 调用方传入的错误信息；为空时整行不占位。
    property string errorText: ""

    // 重试请求（调用方按失败 kind 分发到上次载文入口）。
    signal retryRequested

    visible: root.errorText.length > 0
    implicitHeight: errorRow.implicitHeight + 16
    radius: 8
    color: Theme.currentTheme ? Theme.currentTheme.colors.cardColor : Utils.fallbackSurfaceColor
    border.color: Theme.currentTheme ? Theme.currentTheme.colors.systemCriticalColor : Utils.fallbackPrimaryColor
    border.width: 1

    RowLayout {
        id: errorRow
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        anchors.topMargin: 8
        anchors.bottomMargin: 8
        spacing: 10

        Text {
            objectName: "loadErrorText"
            announceOnChange: true
            announcePriority: Accessible.Assertive
            text: root.errorText
            typography: Typography.Body
            color: Theme.currentTheme.colors.systemCriticalColor
            wrapMode: Text.WordWrap
            Layout.fillWidth: true
        }

        Button {
            objectName: "loadErrorRetryButton"
            text: qsTr("重试")
            highlighted: true
            onClicked: root.retryRequested()
        }
    }
}
