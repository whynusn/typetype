import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 打字统计设置区块（ADR-145/147）：和弦模式与错一罚五开关。
// 约定与 NetworkSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
ColumnLayout {
    spacing: 4

    SettingSectionHeader {
        text: qsTr("打字统计")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("和弦模式")
        icon.name: "ic_fluent_keyboard_20_regular"
        description: qsTr("多个物理按键组成的和弦只计一次逻辑击键，不再随物理按键数重复累加；关闭保持普通统计")

        RowLayout {
            spacing: 8

            Text {
                typography: Typography.Caption
                text: qsTr("和弦模式")
                Layout.preferredWidth: 48
            }

            Switch {
                id: chordModeSwitch
                checked: appBridge ? appBridge.chordModeEnabled : false
                onCheckedChanged: {
                    // 等值守卫：绑定回写与后端 notify 会形成反馈环
                    // （checkedChanged → setChordModeEnabled → chordModeChanged
                    // → 绑定重算 checked），仅在状态确有不一致时才写回
                    if (appBridge && checked !== appBridge.chordModeEnabled)
                        appBridge.setChordModeEnabled(checked)
                }
            }

            Text {
                typography: Typography.Caption
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("开启后一次提交按实际提交字符数计逻辑击键，退格单独计一次；开关实时生效，已完成会话不重新换算")
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("错一罚五")
        icon.name: "ic_fluent_calculator_20_regular"
        description: qsTr("速度改用有效字数计算：已打字数 - 错字数 × 5，最低为 0；关闭保持原速度口径")

        RowLayout {
            spacing: 8

            Text {
                typography: Typography.Caption
                text: qsTr("错一罚五")
                Layout.preferredWidth: 48
            }

            Switch {
                id: penalizedSpeedSwitch
                checked: appBridge ? appBridge.penalizedSpeedEnabled : false
                onCheckedChanged: {
                    if (appBridge && checked !== appBridge.penalizedSpeedEnabled)
                        appBridge.setPenalizedSpeedEnabled(checked)
                }
            }

            Text {
                typography: Typography.Caption
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("开启后速度、峰值与历史记录均按有效字数换算；开关实时生效，已完成会话不重新换算，旧分数与开启后不可比")
            }
        }
    }
}
