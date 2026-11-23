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

        ColumnLayout {
            spacing: 8

            // S49（ADR-447）：始终包含的三项做成锁定开启的选项行——
            // 开关选中且禁用即“不可关”，与下方可选项同形、同列对齐；
            // 三项 key 见 SCORE_TEXT_REQUIRED_KEYS（speed / key_stroke /
            // code_length），描述已删。
            Repeater {
                model: [
                    { "label": qsTr("速度") },
                    { "label": qsTr("击键") },
                    { "label": qsTr("码长") },
                ]

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        typography: Typography.Body
                        text: modelData.label
                        Layout.preferredWidth: 72
                    }

                    Switch {
                        checked: true
                        enabled: false
                    }

                    Item { Layout.fillWidth: true }
                }
            }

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
                        // ADR-450（R4 第三遍，I17b）：动态开关标签收进
                        // Accessible.name（锁定开启的三项 disabled，Tab
                        // 跳过，不另加；此处只覆盖可聚焦的动态项）。
                        Accessible.name: modelData.label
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
