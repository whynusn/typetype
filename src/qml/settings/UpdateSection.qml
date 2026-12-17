import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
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
    id: root
    spacing: 4

    property bool updateChecking: false
    property bool updateDownloading: false
    property bool updateAvailable: false
    property string updateVersion: ""
    property string updateErrorText: ""
    property int updateProgress: 0
    // 本次会话内完成过一次手动检查（让「已是最新版本」反馈态可见）
    property bool updateChecked: false

    // ADR-451（R4 第三遍，I12）：检查 / 下载结束后的焦点回归目标
    // （"" | "check" | "download"）——检查按钮点下即禁用、下载行点下
    // 即消失（本轮改为只禁用不消失），焦点会滑走；结束时焦点若已无家
    // 可归（滑到页面根），才回落到发起处；用户其间已走开时不抢焦点。
    property string _focusReturnTarget: ""

    // ADR-725：直达面形状收口——只认有限 number / 严格数字串，
    // bool/数组/对象/十六进制串不强转；入口非数组收口、截断上限。
    function _finiteNumber(value) {
        if (typeof value === "number")
            return Number.isFinite(value) ? value : NaN
        if (typeof value === "string" && /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(value)) {
            var parsed = Number(value)
            return Number.isFinite(parsed) ? parsed : NaN
        }
        return NaN
    }
    function _isEntry(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }
    function _cleanEntries(value, limit) {
        var kept = []
        if (!(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]"))
            return kept
        var count = Math.min(value.length, limit)
        for (var i = 0; i < count; i++) {
            if (_isEntry(value[i]))
                kept.push(value[i])
        }
        return kept
    }
    function _countValue(value) {
        var v = _finiteNumber(value)
        return (Number.isFinite(v) && v >= 0 && v <= 1000000000) ? Math.floor(v) : 0
    }
    function _textValue(value) {
        return typeof value === "string" ? value : ""
    }

    // ADR-451（R4 第三遍，I12）：焦点是否无家可归——activeFocusItem
    // 为空，或落在区块祖先链上（页面根 / 窗口内容根等容器，不是可交互
    // 控件）。SliceStatusBar._focusIsHomeless 同款（ADR-448 I5）。
    function _focusIsHomeless() {
        var win = Window.window
        if (!win) return false
        var item = win.activeFocusItem
        if (!item) return true
        var node = root.parent
        while (node) {
            if (node === item) return true
            node = node.parent
        }
        return false
    }

    // ADR-451（R4 第三遍，I12）：检查 / 下载结束后的焦点回落——
    // 检查回检查按钮；下载回下载按钮（行还在且按钮已恢复可用时），
    // 否则回检查按钮；焦点已有去处时不做任何事。
    function _maybeRestoreFocus() {
        if (root._focusReturnTarget === "") return
        var target = root._focusReturnTarget
        root._focusReturnTarget = ""
        if (!root._focusIsHomeless()) return
        if (target === "download" && updateDownloadButton.visible && updateDownloadButton.enabled) {
            updateDownloadButton.forceActiveFocus()
        } else {
            updateCheckButton.forceActiveFocus()
        }
    }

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
                    // ADR-451（R4 第三遍，I12a）：点下即禁用，焦点当场滑走；
                    // 记下回归目标，检查结束时焦点若无家可归才回落。
                    root._focusReturnTarget = "check"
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
                    Accessible.name: qsTr("正在检查更新…")
                    Layout.preferredWidth: 18
                    Layout.preferredHeight: 18
                    running: updateChecking
                }
            }

            // 无新版（仅在完成过一次手动检查后可见——卡片 visible 靠 updateChecked 撑起）
            Text {
                visible: updateChecked && !updateChecking && !updateAvailable && updateErrorText.length === 0 && !updateDownloading
                typography: Typography.Body
                announceOnChange: true
                // ADR-808：文案绑条件式（无结果空串），结果出现即
                // 文案变化、走播报通道；visible 条件与此同口径。
                text: visible ? qsTr("已是最新版本") : ""
                color: Theme.currentTheme.colors.systemSuccessColor
            }

            // 有新版
            // ADR-451（R4 第三遍，I12b）：下载行只禁用不消失——此前
            // visible 绑 updateAvailable && !updateDownloading，一点
            // 下载整行消失、焦点滑走；本轮行常驻，按钮失能，结束回落。
            RowLayout {
                visible: updateAvailable
                spacing: 8

                Text {
                    typography: Typography.Body
                    announceOnChange: true
                    text: qsTr("新版本：") + "v" + updateVersion
                    color: Theme.currentTheme.colors.textAccentColor
                    Layout.fillWidth: true
                    elide: Text.ElideRight
                }

                Button {
                    id: updateDownloadButton
                    text: qsTr("下载并安装")
                    highlighted: true
                    enabled: !updateDownloading
                    onClicked: {
                        // ADR-451（R4 第三遍，I12b）：记下回归目标，下载
                        // 结束（done / error）时焦点若无家可归才回落。
                        root._focusReturnTarget = "download"
                        updateDownloading = true
                        updateProgress = 0
                        if (appBridge) appBridge.downloadAndInstallUpdate(updateVersion)
                    }
                }

                ToolButton {
                    id: dismissButton
                    flat: true
                    icon.name: "ic_fluent_dismiss_20_regular"
                    Accessible.name: qsTr("忽略此版本")
                    ToolTip {
                        id: dismissTip
                        text: qsTr("忽略此版本")
                        // 原页面里 hovered 解析到 FluentPage（QQC Page 自带
                        // hovered），并非按钮本身；组件根为 ColumnLayout，
                        // 无 ambient hovered 可解析（冒烟会报 undefined），
                        // 故显式绑定到按钮自身的 hovered——即提示的本意。
                        // ADR-451（R4 第三遍，I12c）：键盘 Tab 到按钮时也
                        // 显示提示——此前只认 hovered，键盘用户看不到标签。
                        delay: 600
                        visible: (dismissButton.hovered || dismissButton.activeFocus || dismissTip.hovered) && !dismissButton.pressed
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
                Accessible.name: qsTr("更新下载进度")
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
                announceOnChange: true
                announcePriority: Accessible.Assertive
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
            // ADR-725：bool 只认真 bool、version/error 只认 string。
            var errorText = typeof error === "string" ? error : ""
            var isAvailable = available === true
                && typeof version === "string" && version.length > 0
            if (errorText.length > 0) {
                updateErrorText = errorText
                updateAvailable = false
                updateVersion = ""
            } else {
                updateErrorText = ""
                updateAvailable = isAvailable
                updateVersion = isAvailable ? version : ""
                // 仅手动检查落地「已是最新」反馈；自动检查（无 updateChecking 前置）静默，
                // 避免后台检查失败被吞后误显示「已是最新版本」
                if (wasManual && !isAvailable)
                    updateChecked = true
            }
            // ADR-451（R4 第三遍，I12a）：检查结束焦点回落（单出口——
            // 此前错误分支提前 return，焦点回落只走了成功路）。
            root._maybeRestoreFocus()
        }

        function onUpdateDownloadProgress(percent) {
            var value = _finiteNumber(percent)
            if (Number.isFinite(value))
                updateProgress = Math.max(0, Math.min(100, Math.round(value)))
        }

        function onUpdateStatusChanged(status) {
            if (typeof status === "string" && status.indexOf("error:") === 0) {
                updateDownloading = false
                // ADR-632：失败文案为空时兜底——空文案会让错误行收起、
                // 下载失败与无事发生同貌（ADR-629/630/631 同款）。
                var downloadError = status.substring(6)
                updateErrorText = downloadError.length > 0
                    ? downloadError : qsTr("下载更新失败")
                // ADR-451（R4 第三遍，I12b）：下载失败，焦点回落。
                root._maybeRestoreFocus()
            } else if (status === "downloading") {
                updateDownloading = true
            } else if (status === "done") {
                updateDownloading = false
                // ADR-451（R4 第三遍，I12b）：下载结束，焦点回落。
                root._maybeRestoreFocus()
            }
        }
    }
}
