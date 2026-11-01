import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 个人中心统计卡片区块：今日字数 / 总字数 / 平均速度 / 最高速度 /
// 平均键准 / 总场次六张卡片。卡片模型与取值公式整体自洽于本组件，
// 页面不再持有该区块；桥接经上下文 appBridge 直引，不另设 bridge 属性
// （与 settings/ 区块及 ProfileTrendChart 约定一致）。
// 间距常量取自原页面根属性：__xs 为 4、__sm 为 8、__md 为 16，组件内自给。
// 原页面列数判定用页面根宽（root.width >= 760 时 3 列否则 2 列）；
// 组件根宽即布局分配宽，与原页面内容宽等价，故改用自身 width 判定。
GridLayout {
    // 快照输入（ADR-146 子部分 3）：页面持有活动期快照并下发，
    // 本组件不再直绑桥接历史属性，避免缓存页面在离开后重算。
    property int todayTypedChars: 0
    property int totalTypedChars: 0
    property real typingHistoryAverageSpeed: 0
    property real typingHistoryMaxSpeed: 0
    property real typingHistoryAverageKeyAccuracy: 0
    property int typingHistoryCount: 0

    readonly property int __xs: 4
    readonly property int __sm: 8
    readonly property int __md: 16
    columnSpacing: __md
    rowSpacing: __md
    columns: width >= 760 ? 3 : 2

    Repeater {
        model: [
            { label: qsTr("今日字数"), value: todayTypedChars, unit: qsTr("字"), icon: "ic_fluent_calendar_20_regular" },
            { label: qsTr("总字数"), value: totalTypedChars, unit: qsTr("字"), icon: "ic_fluent_autosum_20_regular" },
            { label: qsTr("平均速度"), value: typingHistoryAverageSpeed.toFixed(0), unit: qsTr("字/分"), icon: "ic_fluent_gauge_20_regular" },
            { label: qsTr("最高速度"), value: typingHistoryMaxSpeed.toFixed(0), unit: qsTr("字/分"), icon: "ic_fluent_flash_20_regular" },
            { label: qsTr("平均键准"), value: typingHistoryAverageKeyAccuracy.toFixed(1), unit: qsTr("%"), icon: "ic_fluent_target_arrow_20_regular" },
            { label: qsTr("总场次"), value: typingHistoryCount, unit: qsTr("场"), icon: "ic_fluent_trophy_20_regular" }
        ]

        Frame {
            Layout.fillWidth: true
            radius: 8
            hoverable: false
            padding: __md

            ColumnLayout {
                anchors.fill: parent
                spacing: __sm

                RowLayout {
                    Layout.fillWidth: true
                    spacing: __sm

                    IconWidget {
                        icon: modelData.icon
                        Layout.preferredWidth: 16
                        Layout.preferredHeight: 16
                        Layout.alignment: Qt.AlignVCenter
                        color: Theme.currentTheme.colors.primaryColor
                    }
                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: modelData.label
                    }
                }

                RowLayout {
                    Layout.fillWidth: true
                    spacing: __xs
                    Layout.leftMargin: 22  // 与标签行的 icon+spacing 对齐

                    Text {
                        typography: Typography.Title
                        color: Theme.currentTheme.colors.primaryColor
                        text: String(modelData.value)
                    }
                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: modelData.unit
                    }
                    Item { Layout.fillWidth: true }
                }
            }
        }
    }
}
