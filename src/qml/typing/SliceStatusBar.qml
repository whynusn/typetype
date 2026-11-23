// SliceStatusBar.qml — 跟打页分段状态条（分片模式下的段信息 + 段间导航）
// 从 TypingPage.qml 抽出：只负责展示与发信号，不直接碰 appBridge；
// 段切换动作由调用方（TypingPage）接信号后转发给 appBridge。
// 可见性与外层 Layout 由调用方控制（与 ScoreArea 等 typing 组件一致）。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Rectangle {
    id: root

    // 展示属性（调用方从 TypingSliceStatus 派生后传入）
    property string primaryText: ""
    property string secondaryText: ""
    property string criteriaText: ""
    property int passCount: 0
    property bool sliceMode: false
    property int sliceIndex: 0
    property int totalSliceCount: 0

    // 段间导航请求（调用方接信号后调用 appBridge 对应方法）
    signal prevSliceRequested
    signal randomSliceRequested
    signal nextSliceRequested

    radius: 8
    color: Theme.currentTheme ? Theme.currentTheme.colors.cardColor : Utils.fallbackSurfaceColor
    border.color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : Utils.fallbackPrimaryColor
    border.width: 1

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 10

        Rectangle {
            Layout.preferredWidth: 22
            Layout.preferredHeight: 22
            radius: Utils.radiusCard
            color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor + "20" : Utils.fallbackPrimaryColor + "20"

            Text {
                anchors.centerIn: parent
                text: qsTr("段")
                typography: Typography.Caption
                font.bold: true
                color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : Utils.fallbackPrimaryColor
            }
        }

        Column {
            Layout.fillWidth: true
            spacing: 1

            Text {
                text: root.primaryText
                typography: Typography.BodyStrong
                font.bold: true
                color: Theme.currentTheme ? Theme.currentTheme.colors.textColor : Utils.fallbackTextColor
            }

            Text {
                text: root.secondaryText
                typography: Typography.Caption
                color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
                visible: root.secondaryText.length > 0
            }
        }

        Text {
            text: root.criteriaText
            typography: Typography.Caption
            color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
            visible: root.criteriaText.length > 0
        }

        Text {
            text: "达标次数: " + root.passCount
            typography: Typography.Body
            font.bold: true
            color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : Utils.fallbackPrimaryColor
            visible: root.sliceMode
        }

        Item {
            Layout.fillWidth: true
        }

        // S32（ADR-447）：快捷键后缀即发现机制——手动换段说明弹窗已删，
        // Ctrl+O/P/R 的去向改由这三个按钮表达（同工具栏 [C^D] 等）。
        Button {
            text: "\u2190 " + qsTr("上一段[C^O]")
            enabled: root.sliceIndex > 1
            visible: enabled
            onClicked: root.prevSliceRequested()
        }

        Button {
            text: qsTr("随机段[C^R]")
            enabled: root.sliceMode
            onClicked: root.randomSliceRequested()
        }

        Button {
            text: qsTr("下一段[C^P]") + " \u2192"
            enabled: root.sliceIndex < root.totalSliceCount
            visible: enabled
            onClicked: root.nextSliceRequested()
        }
    }
}
