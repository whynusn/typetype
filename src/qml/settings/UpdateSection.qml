import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 关于与更新设置区块：当前版本卡片（手动检查更新）+ 更新状态卡片
// （检查中 / 已是最新 / 发现新版本 / 下载进度 / 错误），以及三路更新
// 信号处理（onUpdateCheckFinished / onUpdateDownloadProgress /
// onUpdateStatusChanged）。七项更新状态自洽于本组件，主页不再持有
// 任何更新状态与更新信号处理；仅手动检查才落地「已是最新」反馈，
// 自动检查静默（见 onUpdateCheckFinished 内的 wasManual 判定）。
// 约定与 WenlaiSection / AiSection 一致：根为 ColumnLayout，标题行
// 在组件内，桥接经上下文 appBridge 直引，不另设 bridge 属性。
ColumnLayout {
    spacing: 4

    property bool updateChecking: false
    property bool updateDownloading: false
    property bool updateAvailable: false
    property string updateVersion: ""
    property string updateErrorText: ""
    property int updateProgress: 0
    // 本次会话内完成过一次手动检查（让「已是最新版本」反馈态可见）
    property bool updateChecked: false

    SettingSectionHeader {
        text: qsTr("关于与更新")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("当前版本")
        icon.name: "ic_fluent_info_20_regular"

        RowLayout {
            spacing: 8

            Text {
                typography: Typography.Body
                text: "v" + (appBridge ? appBridge.currentVersion : "0.1.0")
                color: Theme.currentTheme.colors.textColor
                Layout.fillWidth: true
            }

            Button {
                id: updateCheckButton
                text: qsTr("检查更新")
                icon.name: "ic_fluent_arrow_sync_20_regular"
                enabled: !updateChecking && !updateDownloading
                onClicked: {
                    updateChecking = true
                    updateChecked = false
                    updateErrorText = ""
                    updateVersion = ""
                    updateAvailable = false
                    if (appBridge) appBridge.checkForUpdate()
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        visible: updateChecking || updateAvailable || updateErrorText.length > 0 || updateDownloading || updateChecked
        title: updateAvailable
            ? qsTr("发现新版本")
            : (updateErrorText.length > 0
                ? qsTr("检查更新失败")
                : qsTr("更新"))
        icon.name: updateAvailable
            ? "ic_fluent_cloud_arrow_down_20_regular"
            : "ic_fluent_arrow_sync_20_regular"

        ColumnLayout {
            spacing: 8

            // 检查中：只有转圈——BusyIndicator 已说明加载态（S52，
            // ADR-447；A3/B15 的反向情形——那两处已有转圈，本处没有）。
            RowLayout {
                visible: updateChecking
                spacing: 8

                BusyIndicator {
                    Layout.preferredWidth: 18
                    Layout.preferredHeight: 18
                    running: updateChecking
                }
            }

            // 无新版（仅在完成过一次手动检查后可见——卡片 visible 靠 updateChecked 撑起）
            Text {
                visible: updateChecked && !updateChecking && !updateAvailable && updateErrorText.length === 0 && !updateDownloading
                typography: Typography.Body
                text: qsTr("已是最新版本")
                color: Theme.currentTheme.colors.systemSuccessColor
            }

            // 有新版
            RowLayout {
                visible: updateAvailable && !updateDownloading
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("新版本：") + "v" + updateVersion
                    color: Theme.currentTheme.colors.primaryColor
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                Button {
                    text: qsTr("下载并安装")
                    highlighted: true
                    onClicked: {
                        updateDownloading = true
                        updateProgress = 0
                        if (appBridge) appBridge.downloadAndInstallUpdate(updateVersion)
                    }
                }

                ToolButton {
                    id: dismissButton
                    flat: true
                    icon.name: "ic_fluent_dismiss_20_regular"
                    ToolTip {
                        text: qsTr("忽略此版本")
                        // 原页面里 hovered 解析到 FluentPage（QQC Page 自带
                        // hovered），并非按钮本身；组件根为 ColumnLayout，
                        // 无 ambient hovered 可解析（冒烟会报 undefined），
                        // 故显式绑定到按钮自身的 hovered——即提示的本意。
                        visible: dismissButton.hovered
                    }
                    onClicked: {
                        if (appBridge) appBridge.dismissUpdate()
                        updateAvailable = false
                        updateVersion = ""
                        updateChecked = false
                    }
                }
            }

            // 下载进度（RinUI ProgressBar，主题化；API 与 QQC 兼容）
            ProgressBar {
                visible: updateDownloading
                Layout.fillWidth: true
                from: 0
                to: 100
                value: updateProgress
                indeterminate: updateProgress <= 0
            }

            Text {
                visible: updateDownloading
                typography: Typography.Caption
                text: updateProgress > 0 ? qsTr("下载中 %1%").arg(updateProgress) : qsTr("准备下载…")
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            // 错误
            Text {
                visible: updateErrorText.length > 0
                typography: Typography.Caption
                text: updateErrorText
                color: Theme.currentTheme.colors.systemCriticalColor
                wrapMode: Text.WordWrap
                Layout.fillWidth: true
            }
        }
    }

    Connections {
        target: appBridge
        enabled: appBridge !== null

        function onUpdateCheckFinished(available, version, error) {
            var wasManual = updateChecking
            updateChecking = false
            if (error && error.length > 0) {
                updateErrorText = error
                updateAvailable = false
                updateVersion = ""
                return
            }
            updateErrorText = ""
            updateAvailable = available
            updateVersion = available ? version : ""
            // 仅手动检查落地「已是最新」反馈；自动检查（无 updateChecking 前置）静默，
            // 避免后台检查失败被吞后误显示「已是最新版本」
            if (wasManual && !available)
                updateChecked = true
        }

        function onUpdateDownloadProgress(percent) {
            updateProgress = percent
        }

        function onUpdateStatusChanged(status) {
            if (status && status.indexOf("error:") === 0) {
                updateDownloading = false
                updateErrorText = status.substring(6)
            } else if (status === "downloading") {
                updateDownloading = true
            } else if (status === "done") {
                updateDownloading = false
            }
        }
    }
}
