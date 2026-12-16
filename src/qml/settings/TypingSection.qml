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

        RowLayout {
            spacing: 8

            Text {
                typography: Typography.Caption
                text: qsTr("和弦模式")
                Layout.preferredWidth: 48
            }

            Switch {
                id: chordModeSwitch
                // ADR-450（R4 第三遍，I17b）：开关标签收进
                // Accessible.name，视觉零变化，不补文字。
                Accessible.name: qsTr("和弦模式")
                checked: appBridge ? appBridge.chordModeEnabled === true : false
                onCheckedChanged: {
                    // 等值守卫：绑定回写与后端 notify 会形成反馈环
                    // （checkedChanged → setChordModeEnabled → chordModeChanged
                    // → 绑定重算 checked），仅在状态确有不一致时才写回
                    if (appBridge && checked !== (appBridge.chordModeEnabled === true))
                        appBridge.setChordModeEnabled(checked)
                }
            }

            // S47b（ADR-447）：计数规则缩成一行短规则——“开关实时生效，
            // 已完成会话不重新换算”是开关的通用行为，不再逐卡复述。
            Text {
                typography: Typography.Caption
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("一次提交按提交字符数计逻辑击键，退格单独计一次")
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("错一罚五")
        icon.name: "ic_fluent_calculator_20_regular"
        // S48（ADR-447）：定义缩成短公式行。
        description: qsTr("有效字数 = 已打字数 - 错字数 × 5（最低 0）")

        RowLayout {
            spacing: 8

            Text {
                typography: Typography.Caption
                text: qsTr("错一罚五")
                Layout.preferredWidth: 48
            }

            Switch {
                id: penalizedSpeedSwitch
                // ADR-450（R4 第三遍，I17b）：开关标签收进
                // Accessible.name，视觉零变化，不补文字。
                Accessible.name: qsTr("错一罚五")
                checked: appBridge ? appBridge.penalizedSpeedEnabled === true : false
                onCheckedChanged: {
                    if (appBridge && checked !== (appBridge.penalizedSpeedEnabled === true))
                        appBridge.setPenalizedSpeedEnabled(checked)
                }
            }

            // S48b（ADR-447）：缩成短警告行，只留布局推不出的两点——
            // 换算范围与旧分数不可比；其余通用行为删。
            Text {
                typography: Typography.Caption
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("速度、峰值与历史均按有效字数换算；旧分数不可比")
            }
        }
    }
}
