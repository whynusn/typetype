import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 字符统计快照同步区块（Phase 7-part1，见 ADR-135；恢复入口见
// Phase 7-part3，ADR-137）：把 Phase 6 的离线快照 CLI 闭环接到设置页。
// 导出 / 导入 / 恢复均经 appBridge 转发到 CharStatsAdapter；文件选择
// 由 Bridge 的系统对话框完成，本组件只做按钮、状态文案与信号接线，
// 不持有同步本体。恢复是整表替换，故分两步：先预览拿删除清单，
// 确认对话框确认后才真正恢复，且确认时恒写恢复前备份（快照路径 +
// ".before-restore.json"），备份失败则取消恢复。
// 约定与 NetworkSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
ColumnLayout {
    spacing: 4

    property string statusText: qsTr("尚未同步：导出快照后拿到另一台设备导入即可合并")
    property string pendingRestorePath: ""
    property int pendingRestoreDeleted: 0
    property int pendingRestoreRestored: 0
    property string pendingRestoreCharsText: ""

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

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("恢复快照")
        icon.name: "ic_fluent_arrow_reset_20_regular"
        description: qsTr("用全量快照整表替换本机统计（快照里没有的字会被删除）；先预览删除清单，确认后才恢复，恢复前自动写一份备份")

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("预览恢复")
                onClicked: {
                    if (appBridge) appBridge.restoreCharStatsSnapshot()
                }
            }
        }
    }

    Dialog {
        id: restoreConfirmDialog
        title: qsTr("确认恢复字符统计？")
        modal: true
        width: 420

        contentItem: ColumnLayout {
            spacing: 12

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("恢复会把本机统计整表替换为快照内容：共 %1 字，其中 %2 字会被删除（快照里没有的字）。恢复前会自动备份当前统计，备份失败则取消恢复。")
                    .arg(pendingRestoreRestored)
                    .arg(pendingRestoreDeleted)
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: pendingRestoreDeleted > 0
                text: qsTr("将被删除的字：%1").arg(pendingRestoreCharsText)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("备份将写入：%1").arg(pendingRestorePath + ".before-restore.json")
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            RowLayout {
                spacing: 8
                Layout.alignment: Qt.AlignRight

                Button {
                    text: qsTr("取消")
                    onClicked: restoreConfirmDialog.close()
                }

                Button {
                    text: qsTr("确认恢复")
                    onClicked: {
                        if (appBridge) appBridge.restoreCharStatsSnapshotFrom(pendingRestorePath, pendingRestorePath + ".before-restore.json")
                        restoreConfirmDialog.close()
                    }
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
        function onCharStatsSyncRestorePreviewed(data) {
            pendingRestorePath = data.path
            pendingRestoreDeleted = data.deleted
            pendingRestoreRestored = data.restored
            var chars = data.deleted_chars
            if (!chars || chars.length === 0) {
                pendingRestoreCharsText = qsTr("无")
            } else {
                pendingRestoreCharsText = chars.slice(0, 20).join("、")
                if (chars.length > 20)
                    pendingRestoreCharsText += qsTr(" 等 %1 字").arg(chars.length)
            }
            restoreConfirmDialog.open()
        }
        function onCharStatsSyncRestored(data) {
            statusText = qsTr("恢复成功：共 %1 字，删除 %2 字，恢复前备份 → %3")
                .arg(data.restored)
                .arg(data.deleted)
                .arg(data.backup_path)
        }
    }
}
