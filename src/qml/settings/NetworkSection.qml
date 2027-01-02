import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 网络设置区块：打字历史卡片 + 开源文库卡片（远程脚本开关与
// 免责说明）。两卡片只依赖 appBridge 的打字历史与脚本开关属性，
// 无页面其他区块的状态与控件，无信号处理、无对话框、无模型，
// 整体平移后解析不变。
// 约定与 AppearanceSection / UpdateSection 一致：根为 ColumnLayout，
// 标题行在组件内，桥接经上下文 appBridge 直引，不另设 bridge 属性。
ColumnLayout {
    spacing: 4

    SettingSectionHeader {
        text: qsTr("网络")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("打字历史")
        icon.name: "ic_fluent_history_20_regular"

        RowLayout {
            spacing: 8

            SpinBox {
                Accessible.name: qsTr("打字历史上限")
                id: historyMaxSpinBox
                from: 100
                to: 100000
                stepSize: 1000
                value: appBridge ? appBridge.typingHistoryMaxRecords : 2000
                onValueModified: {
                    if (appBridge) appBridge.setTypingHistoryMaxRecords(value)
                }
            }

            Item { Layout.fillWidth: true }

            // S5（ADR-447）：上限值并进本行——“当前 N / 上限 M 条”，
            // SpinBox 的数值即上限，不再用长句解释截断规则。
            Text {
                text: qsTr("当前 %1 / 上限 %2 条").arg(appBridge ? appBridge.typingHistoryCount : 0).arg(historyMaxSpinBox.value)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        id: registryUrlCard
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-818：长句说明换行需内容列拿满宽
        title: qsTr("开源文库")
        icon.name: "ic_fluent_text_bullet_list_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-818
            spacing: 6

            RowLayout {
                Layout.fillWidth: true  // ADR-818
                spacing: 8

                Text {
                    typography: Typography.Caption
                    text: qsTr("远程脚本")
                    Layout.preferredWidth: 48 * Utils.textScale  // ADR-818
                }

                Switch {
                    id: ottScriptsSwitch
                    // ADR-450（R4 第三遍，I17b）：开关标签收进
                    // Accessible.name，视觉零变化，不补文字。
                    Accessible.name: qsTr("远程脚本")
                    checked: appBridge ? appBridge.scriptsEnabled === true : false
                    onCheckedChanged: {
                        // 等值守卫：绑定回写与后端 notify 会形成反馈环
                        // （checkedChanged → setScriptsEnabled → scriptsEnabledChanged
                        // → 绑定重算 checked），仅在状态确有不一致时才写回
                        if (appBridge && checked !== (appBridge.scriptsEnabled === true))
                            appBridge.setScriptsEnabled(checked)
                    }
                }

                Text {
                    typography: Typography.Caption
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0  // ADR-818：长句换行而非撑宽
                    wrapMode: Text.WordWrap
                    text: qsTr("执行开源文库分发的 ott-script 脚本（Windows 默认关闭：沙箱隔离强度不足）")
                }

            }

            // ADR-818：免责句整行排在开关行下——此前与开关同行，
            // 两句长文的隐式宽把内容列撑出卡外（200% 溢 393px，
            // 100% 亦靠布局硬压）。整行后按卡宽换行，文字不删。
            Text {
                typography: Typography.Caption
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                wrapMode: Text.WordWrap
                text: qsTr("TypeType 为中立打字工具，不含广告与聚合搜索；对订阅来源的内容与脚本不承担审核责任，请仅订阅可信来源。")
            }
        }
    }
}
