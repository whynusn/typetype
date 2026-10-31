import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 字符统计快照同步区块（Phase 7-part1，见 ADR-135）：把 Phase 6
// 的离线快照 CLI 闭环接到设置页。导出 / 导入均经 appBridge 转发
// 到 CharStatsAdapter；文件选择由 Bridge 的系统对话框完成，
// 本组件只做按钮、状态文案与信号接线，不持有同步本体。
// 约定与 NetworkSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
// 恢复（整表替换）仍只走 CLI：误恢复不可逆，不给界面入口。
ColumnLayout {
    spacing: 4

    property string statusText: qsTr("尚未同步：导出快照后拿到另一台设备导入即可合并")

    SettingSectionHeader {
        text: qsTr("字符统计同步")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导出快照")
        icon.name: "ic_fluent_arrow_upload_20_regular"
        description: qsTr("把本机字符统计导出为快照 JSON；增量导出只含上次同步后变化的字，并推进同步水位")

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("导出全量快照")
                onClicked: {
                    if (appBridge) appBridge.exportCharStatsSnapshot(false)
                }
            }

            Button {
                text: qsTr("导出增量快照")
                onClicked: {
                    if (appBridge) appBridge.exportCharStatsSnapshot(true)
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导入快照")
        icon.name: "ic_fluent_arrow_download_20_regular"
        description: qsTr("从另一台设备导出的快照合并进本机（同字取极值、重复导入幂等）；先预览可只看变化不写盘")

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("预览导入")
                onClicked: {
                    if (appBridge) appBridge.importCharStatsSnapshot(true)
                }
            }

            Button {
                text: qsTr("导入合并")
                highlighted: true
                onClicked: {
                    if (appBridge) appBridge.importCharStatsSnapshot(false)
                }
            }
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: statusText
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    Connections {
        target: appBridge
        function onCharStatsSyncExported(data) {
            statusText = qsTr("导出成功：%1快照，%2 字 → %3")
                .arg(data.kind === "delta" ? qsTr("增量") : qsTr("全量"))
                .arg(data.entries)
                .arg(data.path)
        }
        function onCharStatsSyncImported(data) {
            var prefix = data.dry_run ? qsTr("预览（未写盘）：") : qsTr("导入成功：")
            statusText = prefix + qsTr("共 %1 字，新增 %2 字，变化 %3 字")
                .arg(data.imported)
                .arg(data.new)
                .arg(data.changed)
        }
        function onCharStatsSyncFailed(message) {
            statusText = qsTr("同步失败：%1").arg(message)
        }
    }
}
