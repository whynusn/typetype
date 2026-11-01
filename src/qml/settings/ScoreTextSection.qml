import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 成绩文本设置区块（ADR-148）：复制/分享的成绩文本可选项。
// 约定与 TypingSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
// 可选项列表由桥接供给（getScoreTextOptions），每项开关写回桥接；
// 慢字词上限 1–10，默认 10；速度/击键/码长三项恒显，不在列表中。
ColumnLayout {
    spacing: 4

    SettingSectionHeader {
        text: qsTr("成绩文本")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("成绩文本可选项")
        icon.name: "ic_fluent_clipboard_20_regular"
        description: qsTr("复制或分享成绩时包含的可选项；速度、击键、码长始终包含")

        ColumnLayout {
            spacing: 8

            Repeater {
                model: appBridge ? appBridge.getScoreTextOptions() : []

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        typography: Typography.Body
                        text: modelData.label
                        Layout.preferredWidth: 72
                    }

                    Switch {
                        checked: appBridge ? appBridge.isScoreTextItemEnabled(modelData.key) : false
                        onCheckedChanged: {
                            if (appBridge && checked !== appBridge.isScoreTextItemEnabled(modelData.key))
                                appBridge.setScoreTextItemEnabled(modelData.key, checked)
                        }
                    }

                    Item { Layout.fillWidth: true }
                }
            }

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("慢字词上限")
                }

                SpinBox {
                    from: 1
                    to: 10
                    value: appBridge ? appBridge.scoreTextSlowCharsLimit : 10
                    onValueModified: {
                        if (appBridge) appBridge.setScoreTextSlowCharsLimit(value)
                    }
                }

                Text {
                    typography: Typography.Caption
                    text: qsTr("条")
                }

                Item { Layout.fillWidth: true }
            }
        }
    }
}
