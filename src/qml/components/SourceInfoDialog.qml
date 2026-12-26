import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SourceBadges.js" as Badges
import "../helpers/FocusScroll.js" as FocusScroll

/**
 * 开源文库源详情弹窗（只读信息 + 刷新频率覆盖）。
 *
 * 入口：源组头「源详情」按钮。数据来自快照条目注入的源元数据、
 * appBridge.getFederatedSourceStatuses()（健康状态）与
 * appBridge.getSourceRefreshOverrides()（用户 per-source 覆盖）。
 */
Dialog {
    id: root
    objectName: "sourceInfoDialog"

    property string authority: ""
    property string sourceLabel: ""
    property string sourceType: ""
    property string repoId: ""
    property string repoUrl: ""
    // D6 源级 rights（由 openSourceInfo 从条目 _rights_* 字段传入）
    property string rightsLicense: ""
    property string rightsProvenance: ""
    property string rightsStatus: ""
    // ADR-465：认领人（由 openSourceInfo 从条目 _claimed_by 传入；空串 = 未认领）
    property string claimedBy: ""
    // ADR-465：unmaintained 且已认领时显示认领文案（中间态），否则权利状态文案。
    readonly property string _rightsStatusText:
        (root.rightsStatus === "unmaintained" && root.claimedBy.length > 0)
        ? Badges.claimedStatusText(root.claimedBy)
        : Badges.rightsStatusText(root.rightsStatus)
    property var _status: null
    property var _repo: null
    property var _overrides: ({})
    property bool _syncingOverride: false
    // ADR-637：刷新覆盖写失败错误行（下拉回滚到实际覆盖/策略）。
    property string _overrideErrorText: ""
    // ADR-442（R4 第三遍）：刷新进行中由后端既有状态派生——
    // appBridge.refreshingFederatedSources（组头刷新动画同款口径，
    // 适配器在完成/失败/超时三路都清状态，按钮不会卡死在禁用态）；
    // mock bridge 未定义该属性时守卫回落为 false。
    readonly property bool _refreshing:
        appBridge && (Array.isArray(appBridge.refreshingFederatedSources) || Object.prototype.toString.call(appBridge.refreshingFederatedSources) === "[object V4Sequence]")
        ? appBridge.refreshingFederatedSources.indexOf(root.authority) !== -1
        : false

    signal manageRepoRequested(string repoId, string url)

    title: qsTr("源详情")
    modal: true
    standardButtons: Dialog.Close
    // ADR-442（R4 第三遍，J7）：H9 同款 Esc 关窗——RinUI Dialog 默认
    // closePolicy 是 NoAutoClose，Esc 不关窗；Dialog 是 Popup 不是
    // Item，不能直接挂 Keys；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    focus: true
    closePolicy: QQC.Popup.CloseOnEscape
    // Popup 非 Item 派生，Window.window 附加属性不可用；Overlay.overlay 支持附加到
    // Popup 且尺寸等于窗口内容区（RinUI Dialog 的 Overlay.modal 同款机制）
    // ADR-822：宽高随文字倍率封顶 overlay（100% 440×460 不变）。
    width: Math.min(440 * Utils.textScale, Math.max(280, (QQC.Overlay.overlay ? QQC.Overlay.overlay.width : 464) - 24))
    height: Math.min(460 * Utils.textScale, Math.max(240, (QQC.Overlay.overlay ? QQC.Overlay.overlay.height : 484) - 24))

    // tier 标签统一走 helpers/SourceBadges.js（单一事实源）

    function _isObject(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }

    function _intervalMode(seconds) {
        if (typeof seconds !== "number" || !isFinite(seconds) || seconds <= 0)
            return ""
        if (seconds <= 3600) return "hourly"
        if (seconds <= 86400) return "daily"
        return "weekly"
    }

    function _policyMode(status) {
        var policy = (root._isObject(status) && root._isObject(status.refresh_policy))
            ? status.refresh_policy : {}
        if (policy.mode === "interval") {
            var mode = root._intervalMode(policy.interval_seconds)
            return mode !== "" ? mode : "default"
        }
        if (policy.mode === "on_demand") return "manual"
        if (policy.mode === "static") return "static"
        return "default"
    }

    // 时间戳只认有限正数；毒化值（字符串/NaN/Inf/负数）不格式化，
    // 避免显示 Invalid Date。
    function _formatTimestamp(value) {
        if (typeof value !== "number" || !isFinite(value) || value <= 0)
            return ""
        var date = new Date(value * 1000)
        return isNaN(date.getTime()) ? "" : date.toLocaleString(Qt.locale())
    }

    function _applyOverride(index) {
        if (!Number.isInteger(index) || index < 0 || index > 4) return
        if (root._syncingOverride || !appBridge || !root.authority) return
        if (index === 0) {
            appBridge.clearSourceRefreshOverride(root.authority)
            return
        }
        var mode = "on_demand", seconds = 0
        if (index === 2) { mode = "interval"; seconds = 3600 }
        else if (index === 3) { mode = "interval"; seconds = 86400 }
        else if (index === 4) { mode = "interval"; seconds = 604800 }
        appBridge.setSourceRefreshOverride(root.authority, mode, seconds)
    }

    onOpened: {
        root._overrideErrorText = ""
        root._status = null
        root._repo = null
        root._overrides = {}
        root._syncingOverride = true
        try {
            if (appBridge) {
                var statuses = appBridge.getFederatedSourceStatuses()
                if (!root._isObject(statuses)) statuses = {}
                root._status = Object.prototype.hasOwnProperty.call(statuses, root.authority)
                    && root._isObject(statuses[root.authority])
                    ? statuses[root.authority] : null
                var overrides = appBridge.getSourceRefreshOverrides()
                root._overrides = root._isObject(overrides) ? overrides : {}
                var repos = appBridge.getRepos()
                if ((Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) {
                    for (var i = 0; i < repos.length; i++) {
                        if (root._isObject(repos[i]) && typeof repos[i].url === "string"
                                && repos[i].url === root.repoUrl) { root._repo = repos[i]; break }
                    }
                }
                appBridge.refreshRepos()
            }
        } finally {
            root._syncOverrideCombo()
        }
    }

    // ADR-637：下拉按实际覆盖/来源策略定位（打开与写失败回滚共用；
    // _syncingOverride 锁防回滚触发 _applyOverride 重写）。
    function _syncOverrideCombo() {
        root._syncingOverride = true
        try {
            var overrides = root._isObject(root._overrides) ? root._overrides : {}
            var override = Object.prototype.hasOwnProperty.call(overrides, root.authority)
                ? overrides[root.authority] : null
            var index = -1
            if (root._isObject(override)) {
                if (override.mode === "on_demand" || override.mode === "static") index = 1
                else if (override.mode === "interval") {
                    var intervalMode = root._intervalMode(override.interval_seconds)
                    index = intervalMode === "hourly" ? 2 :
                            intervalMode === "daily" ? 3 :
                            intervalMode === "weekly" ? 4 : -1
                }
            }
            if (index < 0) {
                var mode = root._policyMode(root._status)
                index = mode === "manual" ? 1 :
                        mode === "hourly" ? 2 :
                        mode === "daily" ? 3 :
                        mode === "weekly" ? 4 : 0
            }
            refreshModeCombo.currentIndex = index
        } finally {
            root._syncingOverride = false
        }
    }

    Connections {
        target: appBridge
        function onReposChanged(repos) {
            if (!(Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) return
            for (var i = 0; i < repos.length; i++) {
                if (root._isObject(repos[i]) && typeof repos[i].url === "string"
                        && repos[i].url === root.repoUrl) { root._repo = repos[i]; break }
            }
        }
        // 「立即刷新这个源」完成后健康状态经此信号回流，弹窗实时更新
        // （Bridge 信号名为 federatedSourceStatusChanged）
        function onFederatedSourceStatusChanged(authority, status) {
            if (authority === root.authority)
                root._status = root._isObject(status) ? status : null
        }
        // ADR-637：覆盖写失败——错误行 + 下拉回滚（只承接本弹窗打开时
        // 自己发起的写；关窗后失败不写进已关弹窗）。
        function onSourceRefreshOverrideChangeFailed(message) {
            if (!root.opened) return
            root._overrideErrorText = typeof message === "string" && message.length > 0
                ? message : qsTr("刷新频率设置失败")
            if (appBridge) {
                var overrides = appBridge.getSourceRefreshOverrides()
                root._overrides = root._isObject(overrides) ? overrides : {}
            }
            root._syncOverrideCombo()
        }
    }

    ColumnLayout {
        id: contentColumn
        objectName: "sourceInfoContentColumn"
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.margins: 4
        spacing: 10
        // ADR-442（R4 第三遍，J7）：Esc 关窗兜底——closePolicy 只在
        // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
        // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }
        // ADR-830：正文翻页键（口径见 FocusScroll.handleScrollKey）。
        Keys.onPressed: function(event) {
            FocusScroll.handleScrollKey(bodyScrollView.contentItem, event)
        }

        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: root.sourceLabel || root.authority || qsTr("未知源")
                typography: Typography.BodyStrong
                color: Theme.currentTheme.colors.textColor
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                HoverHandler { id: sourceLabelHover }
                ToolTip {
                    id: sourceLabelTip
                    text: root.sourceLabel || root.authority || qsTr("未知源")
                    visible: sourceLabelHover.hovered || sourceLabelTip.hovered
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 6

                Rectangle {
                    Layout.preferredWidth: tierText.implicitWidth + 12
                    Layout.preferredHeight: 20 * Utils.textScale
                    radius: Utils.radiusCard
                    color: Theme.currentTheme.colors.controlColor
                    Text {
                        id: tierText
                        anchors.centerIn: parent
                        text: Badges.tierLabel(root.sourceType)
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textAccentColor
                    }
                }

                Text {
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0
                    text: root.authority
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    wrapMode: Text.NoWrap
                    elide: Text.ElideMiddle
                    HoverHandler { id: authorityHover }
                    ToolTip {
                        id: authorityTip
                        text: root.authority
                        visible: authorityHover.hovered || authorityTip.hovered
                    }
                }
            }
        }

        Rectangle { Layout.fillWidth: true; Layout.preferredHeight: 1; color: Theme.currentTheme.colors.cardBorderColor }

        // ADR-443：中间信息区进滚动区——内容超高时在区内滚，
        // 操作行钉在底部、永远可见；460 px 高度上限不动。
        QQC.ScrollView {
            id: bodyScrollView
            objectName: "sourceInfoBodyScrollView"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true

            // ADR-791：焦点跟随滚动——ScrollView 不会把 Tab 获焦
            // 的后代滚回视口，内容超高时刷新频率下拉框可以落在
            // 视口外获焦（探针实证同类形态 contentY 不动）。
            // 滚动走内部 Flickable（ScrollView 本身无 contentY），
            // 几何走 FocusScroll 单点最小滚动。
            function ensureItemVisible(item) {
                var flick = bodyScrollView.contentItem
                if (!item || !flick || !flick.contentItem)
                    return
                var p = item.mapToItem(flick.contentItem, 0, 0)
                flick.contentY = FocusScroll.ensureVisibleY(
                    p.y, item.height, flick.contentY,
                    flick.height, flick.contentHeight)
            }

            ColumnLayout {
                width: bodyScrollView.availableWidth
                // ADR-822：高取内容与视口较大者——此前内列被视口
                // 高压缩，200%×520 信息行互相重叠（截图实证）。
                height: Math.max(implicitHeight, bodyScrollView.availableHeight)
                spacing: 10

                // 权利信息（D6）：源级 rights；disputed / taken-down /
                // unmaintained 显示状态文案（active 时该行隐藏）
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    rowSpacing: 4
                    columnSpacing: 12

                    Text { typography: Typography.Caption; color: Theme.currentTheme.colors.textSecondaryColor; text: qsTr("内容许可") }
                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textColor
                        text: root.rightsLicense.length > 0 ? root.rightsLicense : qsTr("未知")
                    }

                    Text {
                        visible: root.rightsProvenance.length > 0
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("内容来源")
                    }
                    Text {
                        visible: root.rightsProvenance.length > 0
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textColor
                        wrapMode: Text.Wrap
                        text: root.rightsProvenance
                    }

                    Text {
                        visible: root._rightsStatusText.length > 0
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("权利状态")
                    }
                    Text {
                        objectName: "sourceInfoRightsStatusText"
                        visible: root._rightsStatusText.length > 0
                        Layout.fillWidth: true
                        typography: Typography.Caption
                        color: Badges.rightsStatusColor(root.rightsStatus, Theme.currentTheme.colors)
                        wrapMode: Text.Wrap
                        text: root._rightsStatusText
                    }
                }

                // 健康状态
                GridLayout {
                    Layout.fillWidth: true
                    columns: 2
                    rowSpacing: 4
                    columnSpacing: 12

                    Text { typography: Typography.Caption; color: Theme.currentTheme.colors.textSecondaryColor; text: qsTr("最近检查") }
                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textColor
                        text: root._formatTimestamp(root._status ? root._status.last_checked_at : null) !== ""
                              ? root._formatTimestamp(root._status.last_checked_at)
                              : qsTr("尚未检查")
                    }

                    Text { typography: Typography.Caption; color: Theme.currentTheme.colors.textSecondaryColor; text: qsTr("最近成功") }
                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textColor
                        text: root._formatTimestamp(root._status ? root._status.last_success_at : null) !== ""
                              ? root._formatTimestamp(root._status.last_success_at)
                              : qsTr("无记录")
                    }

                    Text { typography: Typography.Caption; color: Theme.currentTheme.colors.textSecondaryColor; text: qsTr("最近错误") }
                    Text {
                        typography: Typography.Caption
                        color: root._status && root._status.state === "failed"
                              ? Theme.currentTheme.colors.systemCautionColor
                              : Theme.currentTheme.colors.textColor
                        wrapMode: Text.Wrap
                        Layout.fillWidth: true
                        text: root._status && typeof root._status.last_error === "string" && root._status.last_error
                              ? (root._status.last_error + (root._formatTimestamp(root._status.last_error_at) !== "" ? " · " + root._formatTimestamp(root._status.last_error_at) : ""))
                              : qsTr("无")
                    }
                }

                // 刷新频率覆盖
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        typography: Typography.Body
                        color: Theme.currentTheme.colors.textColor
                        text: qsTr("刷新频率")
                    }

                    ComboBox {
                        Accessible.name: qsTr("刷新频率")
                        id: refreshModeCombo
                        objectName: "sourceInfoRefreshModeCombo"
                        Layout.preferredWidth: 150
                        // ADR-791：获焦把下拉框滚回视口。
                        onActiveFocusChanged: {
                            if (activeFocus)
                                bodyScrollView.ensureItemVisible(refreshModeCombo)
                        }
                        model: [
                            // HCI H8（ADR-432）：“跟随来源声明”是行话，换成人话；
                            // ADR-441：下方说明文字已删，选项文案自明（“仅手动”
                            // “每小时”即含义），作用范围由单源弹窗上下文表达。
                            qsTr("按这个源自己定的频率"),
                            qsTr("仅手动"),
                            qsTr("每小时"),
                            qsTr("每天"),
                            qsTr("每周")
                        ]
                        onCurrentIndexChanged: {
                            if (root._syncingOverride) return
                            root._applyOverride(currentIndex)
                        }
                    }
                }

                // ADR-637：覆盖写失败错误行（无错误时收起不占位）。
                Text {
                    objectName: "sourceInfoOverrideErrorText"
                    Layout.fillWidth: true
                    visible: text.length > 0
                    announceOnChange: true
                    announcePriority: Accessible.Assertive
                    text: root._overrideErrorText
                    color: Theme.currentTheme.colors.systemCriticalColor
                    typography: Typography.Caption
                    wrapMode: Text.WordWrap
                }

                // ADR-441：刷新频率说明句已删——选项文案自明（“仅手动”
                // “每小时”即含义）；作用范围由单源弹窗上下文（标题“源详情”
                // + 单源数据）表达。
                // 所属订阅源
                ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    visible: root._repo !== null

                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("所属订阅源")
                    }

                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Body
                        color: Theme.currentTheme.colors.textColor
                        text: root._repo && typeof root._repo.name === "string" && root._repo.name ? root._repo.name : root.repoUrl
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                        HoverHandler { id: repoNameHover }
                        ToolTip {
                            id: repoNameTip
                            text: root._repo && typeof root._repo.name === "string" && root._repo.name ? root._repo.name : root.repoUrl
                            visible: repoNameHover.hovered || repoNameTip.hovered
                        }
                    }

                    Text {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        visible: text.length > 0
                        text: root._repo && typeof root._repo.description === "string" ? root._repo.description : ""
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        wrapMode: Text.Wrap
                    }

                    Text {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: root._repo && typeof root._repo.license === "string" && root._repo.license
                              ? qsTr("License：%1").arg(root._repo.license) : ""
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                    }

                    Text {
                        Layout.fillWidth: true
                        visible: text.length > 0
                        text: root._repo && typeof root._repo.incompatible_reason === "string" && root._repo.incompatible_reason
                              ? qsTr("不兼容：%1").arg(root._repo.incompatible_reason) : ""
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.systemCriticalColor
                        wrapMode: Text.Wrap
                    }
                }

            }
        }

        RowLayout {
            Layout.alignment: Qt.AlignHCenter
            spacing: 8

            // ADR-442：刷新进行中转圈占位 20 px（出现/消失不推挤
            // 后面的按钮，ADR-439 添加订阅预览转圈同款）。
            Item {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20 * Utils.textScale
                BusyIndicator {
                    Accessible.name: qsTr("正在刷新这个源…")
                    objectName: "sourceInfoRefreshSpinner"
                    anchors.centerIn: parent
                    width: 16
                    height: 16
                    running: root._refreshing
                    visible: running
                }
            }

            Button {
                id: refreshSourceButton
                objectName: "sourceInfoRefreshButton"
                text: qsTr("立即刷新这个源")
                icon.name: "ic_fluent_arrow_sync_20_regular"
                flat: true
                // ADR-442：刷新进行中禁用，防重复点（状态由后端
                // refreshingFederatedSources 派生，完成即恢复）。
                enabled: !root._refreshing
                onClicked: {
                    if (appBridge) appBridge.refreshFederatedSource(root.authority)
                }
            }

            // 订阅级操作（启用/信任/删除）统一在 RepoConfigDialog
            Button {
                objectName: "sourceInfoManageRepoButton"
                visible: root.repoUrl.length > 0
                text: qsTr("管理所属订阅")
                icon.name: "ic_fluent_settings_20_regular"
                flat: true
                onClicked: {
                    root.manageRepoRequested(root.repoId, root.repoUrl)
                    root.close()
                }
            }
        }
    }
}
