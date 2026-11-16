import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SourceBadges.js" as Badges

/**
 * 订阅源（repo）配置弹窗：管理单个订阅源。
 *
 * 入口：开源文库列表的源组头「管理该源」按钮（manageRepoRequested）。
 * 数据源：appBridge.getRepos()（同步摘要）按 url 匹配当前 repo；
 * 操作（启用/信任/删除）直接走 appBridge 对应 Slot，与订阅管理页同款语义。
 */
Dialog {
    id: root

    property string repoId: ""    // 由入口设置（组头 key）
    property string repoUrl: ""   // 由入口设置（组头 url）
    property bool focusTrust: false  // HCI H2：为真时打开后定位到信任行
    property var _repo: null      // getRepos() 匹配到的摘要
    property bool _syncingSwitch: false  // 摘要回写时抑制 Switch 的 onCheckedChanged
    property string _pinError: ""  // 钉扎失败文案（reposLoadFailed 回写）
    // 可钉扎地址：只有 raw.githubusercontent.com 的 URL 才有可替换的 ref 段
    // （D2，ADR-416：Pages / 其它 http(s) / file:// 均不支持钉扎）。
    readonly property bool _pinnable:
        (root.repoUrl || "").indexOf("https://raw.githubusercontent.com/") === 0
    readonly property string _pinnedRef:
        root._repo ? (root._repo.pinned_ref || "") : ""

    title: qsTr("管理订阅源")
    modal: true
    standardButtons: Dialog.Close
    // Popup 非 Item 派生，Window.window 附加属性不可用；Overlay.overlay 支持附加到
    // Popup 且尺寸等于窗口内容区（RinUI Dialog 的 Overlay.modal 同款机制）
    width: Math.min(420, Math.max(280, (QQC.Overlay.overlay ? QQC.Overlay.overlay.width : 444) - 24))
    height: Math.min(540, Math.max(300, (QQC.Overlay.overlay ? QQC.Overlay.overlay.height : 564) - 24))

    // trust 徽章文案与配色统一走 helpers/SourceBadges.js（单一事实源）

    // 摘要回写走此函数：绑定重算会触发 Switch.onCheckedChanged，必须守卫，
    // 否则每次刷新摘要都白调一次 setRepoEnabled（写配置 + refreshRepos）。
    // 钉扎输入框同理：摘要回写时把输入框同步为当前钉扎值，但用户正在输入
    // （activeFocus）时不覆盖，避免刷新打断编辑；失败文案随成功刷新清除。
    function _setRepo(repo) {
        root._syncingSwitch = true
        root._repo = repo
        root._syncingSwitch = false
        if (pinRefInput && !pinRefInput.activeFocus)
            pinRefInput.text = repo ? (repo.pinned_ref || "") : ""
        root._pinError = ""
    }

    // 钉扎到输入框的 tag（“更新到新 tag”入口：已钉扎时改钉即更新）。
    function _applyPin() {
        var ref = pinRefInput.text.trim()
        if (!ref) {
            root._pinError = qsTr("请输入要钉扎的 tag（如 v1.2.3）")
            return
        }
        root._pinError = ""
        if (appBridge) appBridge.setRepoPinnedRef(root.repoUrl, ref)
    }

    // 清除钉扎：回到跟随订阅 URL 自带的 ref。
    function _clearPin() {
        root._pinError = ""
        if (appBridge) appBridge.setRepoPinnedRef(root.repoUrl, "")
    }

    // 打开时重新匹配摘要（启用/信任/删除后摘要会变化）
    onOpened: {
        root._setRepo(null)
        if (appBridge) appBridge.refreshRepos()
    }

    // HCI H2：引导落点只对本次打开有效，关窗即清，下次普通打开不残留。
    onClosed: {
        root.focusTrust = false
    }

    Connections {
        target: appBridge
        function onReposChanged(repos) {
            for (var i = 0; i < repos.length; i++) {
                if ((repos[i].url || "") === root.repoUrl) {
                    root._setRepo(repos[i])
                    // HCI H2：信任引导落点——摘要到达且 pending 时，
                    // 把键盘焦点送到信任行的「信任」按钮。
                    if (root.focusTrust && (repos[i].trust_state || "") === "pending")
                        trustConfirmButton.forceActiveFocus()
                    break
                }
            }
        }
        // 钉扎失败（非法 ref / 地址不支持钉扎）经此信号回写本弹窗展示；
        // 成功时适配器刷新摘要，_setRepo 随之清除失败文案。
        function onReposLoadFailed(message) { root._pinError = message }
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        Layout.margins: 4
        spacing: 10

        // ---- 基本信息 ----
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: root._repo && root._repo.name ? root._repo.name : (root.repoId || qsTr("未知订阅源"))
                typography: Typography.BodyStrong
                color: Theme.currentTheme.colors.textColor
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                HoverHandler { id: repoNameHover }
                ToolTip {
                    text: root._repo && root._repo.name ? root._repo.name : (root.repoId || qsTr("未知订阅源"))
                    visible: repoNameHover.hovered
                }
            }

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: root.repoUrl || root.repoId
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.NoWrap
                elide: Text.ElideMiddle
                HoverHandler { id: repoUrlHover }
                ToolTip {
                    text: root.repoUrl || root.repoId
                    visible: repoUrlHover.hovered
                }
            }

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                visible: text.length > 0
                text: root._repo && root._repo.description ? root._repo.description : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.Wrap
            }

            Text {
                Layout.fillWidth: true
                visible: text.length > 0
                text: root._repo && root._repo.maintainer && root._repo.maintainer.name
                      ? qsTr("维护者：%1").arg(root._repo.maintainer.name) : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
            }

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                visible: text.length > 0
                text: root._repo && root._repo.license
                      ? qsTr("License：%1").arg(root._repo.license) : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
            }

            Text {
                Layout.fillWidth: true
                visible: text.length > 0
                text: root._repo && root._repo.unsupported_sources && root._repo.unsupported_sources.length > 0
                      ? qsTr("不支持源：%1").arg(root._repo.unsupported_sources.join("、")) : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCautionColor
                wrapMode: Text.Wrap
            }

            Text {
                Layout.fillWidth: true
                visible: text.length > 0
                text: root._repo && root._repo.incompatible_reason
                      ? qsTr("不兼容：%1").arg(root._repo.incompatible_reason) : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCriticalColor
                wrapMode: Text.Wrap
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        // ---- 信任状态 ----
        // HCI H2（ADR-426）：focusTrust 且 pending 时信任行亮起警示边框
        // （引导落点）；其余时候透明、无边框，布局尺寸不变。
        Rectangle {
            id: trustRowHighlight
            objectName: "trustRowHighlight"
            Layout.fillWidth: true
            Layout.preferredHeight: trustRow.implicitHeight + 8
            radius: Utils.radiusCard
            readonly property color _caution:
                Theme.currentTheme.colors.systemCautionColor
            readonly property bool _highlight:
                root.focusTrust && root._repo
                && (root._repo.trust_state || "") === "pending"
            color: _highlight
                   ? Qt.rgba(_caution.r, _caution.g, _caution.b, 0.12)
                   : "transparent"
            border.color: _highlight ? _caution : "transparent"
            border.width: _highlight ? 1 : 0

            RowLayout {
                id: trustRow
                anchors.fill: parent
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                spacing: 8

            Text {
                typography: Typography.Body
                color: Theme.currentTheme.colors.textColor
                text: qsTr("信任状态")
            }

            Rectangle {
                Layout.preferredWidth: badgeText.implicitWidth + 12
                Layout.preferredHeight: 20
                radius: Utils.radiusCard
                readonly property color badgeColor:
                    Badges.trustColor(root._repo ? root._repo.trust_state || "" : "", Theme.currentTheme.colors)
                color: Qt.rgba(badgeColor.r, badgeColor.g, badgeColor.b, 0.18)
                Text {
                    id: badgeText
                    anchors.centerIn: parent
                    text: Badges.trustLabel(root._repo ? root._repo.trust_state || "" : "")
                    typography: Typography.Caption
                    color: parent.badgeColor
                }
            }

            Item { Layout.fillWidth: true }

            // TOFU pending：信任 / 拒绝
            RowLayout {
                visible: root._repo && (root._repo.trust_state || "") === "pending"
                spacing: 6

                Button {
                    id: trustConfirmButton
                    objectName: "trustConfirmButton"
                    text: qsTr("信任")
                    highlighted: true
                    onClicked: {
                        if (appBridge) appBridge.confirmRepoTrust(root.repoUrl)
                    }
                }
                Button {
                    text: qsTr("拒绝")
                    onClicked: {
                        if (appBridge) appBridge.rejectRepoTrust(root.repoUrl)
                    }
                }
            }
            }
        }

        // ---- 启用/禁用 ----
        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                Layout.fillWidth: true
                typography: Typography.Body
                color: Theme.currentTheme.colors.textColor
                text: qsTr("启用该订阅源")
            }

            Switch {
                checked: root._repo ? root._repo.enabled === true : false
                onCheckedChanged: {
                    if (!root._syncingSwitch && appBridge && root._repo)
                        appBridge.setRepoEnabled(root.repoUrl, checked)
                }
            }
        }

        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            wrapMode: Text.Wrap
            text: qsTr("禁用后该源不再参与聚合（已缓存文本保留，可重新启用）。")
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        // ---- 版本钉扎（D2，ADR-417）----
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 6

            RowLayout {
                Layout.fillWidth: true
                spacing: 8

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("版本钉扎")
                }

                Text {
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: root._pinnedRef !== ""
                          ? qsTr("已钉扎 @%1").arg(root._pinnedRef)
                          : qsTr("跟随默认分支")
                }
            }

            // 可钉扎地址：输入 tag + 钉扎/更新按钮 + 清除钉扎。
            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                visible: root._pinnable

                QQC.TextField {
                    id: pinRefInput
                    objectName: "pinRefField"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 30
                    placeholderText: qsTr("输入 tag，如 v1.2.3")
                    onAccepted: root._applyPin()
                }

                Button {
                    objectName: "pinRefApplyButton"
                    text: root._pinnedRef !== "" ? qsTr("更新到该 tag") : qsTr("钉扎到该 tag")
                    onClicked: root._applyPin()
                }
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                visible: root._pinnable && root._pinnedRef !== ""

                Button {
                    objectName: "pinRefClearButton"
                    text: qsTr("清除钉扎")
                    flat: true
                    onClicked: root._clearPin()
                }

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    wrapMode: Text.Wrap
                    text: qsTr("清除后回到跟随订阅地址自带的分支。")
                }
            }

            Text {
                Layout.fillWidth: true
                visible: root._pinnable
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.Wrap
                text: qsTr("钉扎后该订阅只拉取指定 tag 的内容，hub 发新 tag 不会静默生效；可随时改钉新 tag 或清除钉扎。")
            }

            Text {
                Layout.fillWidth: true
                visible: root._pinError !== ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCriticalColor
                wrapMode: Text.Wrap
                text: root._pinError
            }

            // 不可钉扎地址：只说明原因，不给输入框（非法钉扎不在此拦，
            // 后端 setRepoPinnedRef 同样拒绝，见 ADR-416）。
            Text {
                Layout.fillWidth: true
                visible: !root._pinnable
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.Wrap
                text: qsTr("该订阅地址不支持 tag 钉扎（仅 raw.githubusercontent.com 地址可钉扎）。")
            }
        }

        Item { Layout.fillHeight: true }

        // ---- 危险区：删除订阅 ----
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.Wrap
                text: qsTr("删除订阅将同时清除该源的全部已缓存文本。")
            }

            Button {
                text: qsTr("删除订阅")
                icon.name: "ic_fluent_delete_20_regular"
                onClicked: removeConfirmDialog.open()
            }
        }
    }

    // ---- 删除确认 ----
    Dialog {
        id: removeConfirmDialog
        title: qsTr("确认删除订阅")
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel

        Text {
            text: qsTr("确定删除订阅源「%1」吗？该源的全部已缓存文本将一并清除，此操作不可撤销。")
                .arg(root._repo && root._repo.name ? root._repo.name : root.repoUrl)
            wrapMode: Text.Wrap
            width: 360
        }

        onAccepted: {
            if (appBridge) appBridge.removeRepo(root.repoUrl)
            root.close()
        }
    }
}
