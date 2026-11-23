import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 字提示设置区块：字提示方案卡片（含启用开关、方案下拉、刷新按钮）
// + 方案模型与同步函数 + 两路字提示信号处理。方案模型、同步锁与
// 信号处理自洽于本组件，主页不再持有任何字提示状态与接线；字提示
// 加载由本组件 Component.onCompleted 触发（子组件先于页面完成，
// 时序等价，均为页面创建时一次性加载）。
// 约定与 AppearanceSection / NetworkSection 一致：根为 ColumnLayout，
// 标题行在组件内（共享 SettingSectionHeader，字级与上下间距与原
// 页面标题行一致），桥接经上下文 appBridge 直引，不另设 bridge 属性。
// 注意：启用开关的 objectName 是 ui_probe 设置场景按名查找的关键
// 交互节点，迁移时必须保留，见 tools/ui_probe/scenarios/
// app_settings_interactions.yaml。
ColumnLayout {
    spacing: 4

    property bool syncingZitiControls: false

    ListModel {
        id: zitiSchemeModel
    }

    function syncZitiSchemeModel(items) {
        syncingZitiControls = true
        zitiSchemeModel.clear()
        if (items) {
            for (var i = 0; i < items.length; i++) {
                var count = items[i].entryCount || 0
                var label = items[i].name || ""
                if (count > 0)
                    label = label + " (" + count + qsTr("字") + ")"
                zitiSchemeModel.append({
                    nameValue: items[i].name || "",
                    label: label
                })
            }
        }
        var selectedIndex = -1
        for (var j = 0; j < zitiSchemeModel.count; j++) {
            if (zitiSchemeModel.get(j).nameValue === appBridge.zitiCurrentScheme) {
                selectedIndex = j
                break
            }
        }
        zitiSchemeCombo.currentIndex = selectedIndex
        syncingZitiControls = false
    }

    Component.onCompleted: {
        if (appBridge) {
            appBridge.loadZitiSchemes()
        }
    }

    SettingSectionHeader {
        text: qsTr("字提示")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("字提示方案")
        icon.name: "ic_fluent_text_grammar_wand_20_regular"
        // S41（ADR-447）：未加载时 description 为空（开关 + 方案下拉 +
        // 打字页提示条自明）；已加载时仍显示“方案名，N 字”数据句。
        description: appBridge && appBridge.zitiLoadedCount > 0
            ? appBridge.zitiCurrentScheme + qsTr("，") + appBridge.zitiLoadedCount + qsTr(" 字")
            : ""

        RowLayout {
            spacing: 8

            Switch {
                id: zitiEnabledSwitch
                // 命名关键交互节点：页面里同源 Switch 有多个（AI/键盘/…），
                // 自动化验收靠 objectName 才指得准，只按类型+顺序会点到别的开关
                objectName: "zitiEnabledSwitch"
                checked: appBridge ? appBridge.zitiEnabled : false
                onCheckedChanged: {
                    if (appBridge && !syncingZitiControls)
                        appBridge.setZitiEnabled(checked)
                }
            }

            ComboBox {
                id: zitiSchemeCombo
                implicitWidth: 180
                model: zitiSchemeModel
                textRole: "label"
                onCurrentIndexChanged: {
                    if (!appBridge || syncingZitiControls)
                        return
                    if (currentIndex >= 0 && currentIndex < zitiSchemeModel.count) {
                        appBridge.loadZitiScheme(zitiSchemeModel.get(currentIndex).nameValue)
                    }
                }
            }

            Button {
                text: qsTr("刷新")
                onClicked: {
                    if (appBridge)
                        appBridge.loadZitiSchemes()
                }
            }

            Button {
                text: qsTr("导入方案")
                onClicked: {
                    if (appBridge)
                        appBridge.openZitiFileDialog()
                }
            }
        }
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onZitiSchemesLoaded(items) {
            syncZitiSchemeModel(items)
        }

        function onZitiStateChanged() {
            syncingZitiControls = true
            zitiEnabledSwitch.checked = appBridge.zitiEnabled
            syncingZitiControls = false
        }
    }
}
