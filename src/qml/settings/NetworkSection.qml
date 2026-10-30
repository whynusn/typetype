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
        description: qsTr("最多保留的历史记录条数，超出后自动截断旧记录")

        RowLayout {
            spacing: 8

            SpinBox {
                id: historyMaxSpinBox
                from: 100
                to: 100000
                stepSize: 1000
                value: appBridge ? appBridge.typingHistoryMaxRecords : 2000
                onValueModified: {
                    if (appBridge) appBridge.setTypingHistoryMaxRecords(value)
                }
            }

            Text {
                text: qsTr("条")
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Item { Layout.fillWidth: true }

            Text {
                text: qsTr("当前: %1 条").arg(appBridge ? appBridge.typingHistoryCount : 0)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        id: registryUrlCard
        Layout.fillWidth: true
        title: qsTr("开源文库")
        icon.name: "ic_fluent_text_bullet_list_20_regular"
        description: qsTr("开源文库远程脚本开关")

        ColumnLayout {
            spacing: 6

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Caption
                    text: qsTr("远程脚本")
                    Layout.preferredWidth: 48
                }

                Switch {
                    id: ottScriptsSwitch
                    checked: appBridge ? appBridge.scriptsEnabled : false
                    onCheckedChanged: {
                        // 等值守卫：绑定回写与后端 notify 会形成反馈环
                        // （checkedChanged → setScriptsEnabled → scriptsEnabledChanged
                        // → 绑定重算 checked），仅在状态确有不一致时才写回
                        if (appBridge && checked !== appBridge.scriptsEnabled)
                            appBridge.setScriptsEnabled(checked)
                    }
                }

                Text {
                    typography: Typography.Caption
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: qsTr("执行开源文库分发的 ott-script 脚本（Windows 默认关闭：沙箱隔离强度不足）")
                }

                Text {
                    typography: Typography.Caption
                    Layout.fillWidth: true
                    wrapMode: Text.WordWrap
                    text: qsTr("TypeType 为中立打字工具，不含广告与聚合搜索；对订阅来源的内容与脚本不承担审核责任，请仅订阅可信来源。")
                }
            }
        }
    }
}
