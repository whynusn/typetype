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
    objectName: "repoConfigDialog"

    property string repoId: ""    // 由入口设置（组头 key）
    property string repoUrl: ""   // 由入口设置（组头 url）
    property bool focusTrust: false  // HCI H2：为真时打开后定位到信任行
    property bool focusTakenDown: false  // HCI H10：为真时打开后高亮「已下架的源」一节
    property var _repo: null      // getRepos() 匹配到的摘要
    property bool _syncingSwitch: false  // 摘要回写时抑制 Switch 的 onCheckedChanged
    // HCI H10（ADR-434）：本次打开内用户点过「拒绝」且状态仍是
    // unverified——拒绝说明小字的显示条件。unverified 同时也是无
    // 签名订阅的常态（与“刚拒绝”无法从摘要区分），故只用会话内
    // 标志，不靠状态本身判断；关窗或状态回到 pending/verified 即清。
    property bool _trustRejected: false
    property string _pinError: ""  // 钉扎失败文案（reposLoadFailed 回写）
    property string _pinFormatError: ""  // 钉扎格式即时校验文案（输入时重算）
    // Releases 页：raw.githubusercontent.com/<owner>/<repo>/<ref>/…
    // → https://github.com/<owner>/<repo>/releases（不知道 tag 时去看）。
    readonly property string _releasesUrl: {
        var parts = (root.repoUrl || "").split("/")
        if (parts.length >= 5 && parts[2] === "raw.githubusercontent.com")
            return "https://github.com/" + parts[3] + "/" + parts[4] + "/releases"
        return ""
    }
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
        // HCI H10：信任回到 pending/verified/failed，说明拒绝已是过去
        // 的事（下次刷新重新评估又回到待确认），拒绝小字随之消失；
        // 仍是 unverified 时保留本次会话的拒绝标志，小字继续显示。
        if (repo && (repo.trust_state || "") !== "unverified")
            root._trustRejected = false
        if (pinRefInput && !pinRefInput.activeFocus)
            pinRefInput.text = repo ? (repo.pinned_ref || "") : ""
        root._pinError = ""
    }

    // 钉扎格式即时校验（HCI H7，ADR-431）：与后端 ott_sdk.pinning
    // is_valid_repo_ref 同口径（单段 git ref），只在前端提前拦住、
    // 给人话提示；控制字符一类输不进来的检查仍留给后端。
    // 返回 "" = 格式通过；否则返回人话错误文案。
    function _pinFormatErrorFor(ref) {
        ref = (ref || "").trim()
        if (ref === "")
            return ""
        if (ref.length > 128)
            return qsTr("tag 太长了，最多 128 个字符")
        if (ref[0] === "-" || ref[0] === "." || ref[0] === "/")
            return qsTr("tag 不能以 - 或 . 开头")
        if (ref[ref.length - 1] === "." || ref.slice(-5) === ".lock")
            return qsTr("tag 不能以 . 或 .lock 结尾")
        if (ref.indexOf("/") !== -1)
            return qsTr("tag 是一段名字，不能含 /；分支名里有 / 的，请直接用完整地址订阅")
        if (/\s/.test(ref))
            return qsTr("tag 里不能有空格")
        var bad = ["..", "~", "^", ":", "?", "*", "[", "\\", "@{"]
        for (var i = 0; i < bad.length; i++)
            if (ref.indexOf(bad[i]) !== -1)
                return qsTr("tag 里不能含 .. ~ ^ : ? * [ \\ @{ 这些字符")
        return ""
    }

    // 钉扎到输入框的 tag（“更新到新 tag”入口：已钉扎时改钉即更新）。
    // 格式先在前端拦：非法格式写红字、不调后端（HCI H7）。
    function _applyPin() {
        var ref = pinRefInput.text.trim()
        if (!ref) {
            root._pinError = qsTr("请输入要钉扎的 tag（如 v1.2.3）")
            return
        }
        root._pinFormatError = root._pinFormatErrorFor(ref)
        if (root._pinFormatError !== "") {
            root._pinError = root._pinFormatError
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
    // HCI H10：focusTakenDown 与 _trustRejected 同款处理。
    onClosed: {
        root.focusTrust = false
        root.focusTakenDown = false
        root._trustRejected = false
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
            Layout.preferredHeight: trustColumn.implicitHeight + 8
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

            // HCI H10（ADR-434）：信任行改 ColumnLayout——拒绝说明
            // 小字挂在按钮行下方，与信任行同框；无小字时高度与原来一致。
            ColumnLayout {
                id: trustColumn
                anchors.fill: parent
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                anchors.topMargin: 4
                anchors.bottomMargin: 4
                spacing: 2

            RowLayout {
                id: trustRow
                Layout.fillWidth: true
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
                    // HCI H10（ADR-434）：按钮后果说明——点之前就
                    // 知道点了会怎样（H-19 的另一半）。
                    ToolTip {
                        text: qsTr("确认后，这个订阅里的脚本类文本就能启用")
                        visible: parent.hovered
                    }
                }
                Button {
                    objectName: "trustRejectButton"
                    text: qsTr("拒绝")
                    onClicked: {
                        // HCI H10：先立拒绝标志再调后端——拒绝说明
                        // 小字不依赖后端回包的时序。
                        root._trustRejected = true
                        if (appBridge) appBridge.rejectRepoTrust(root.repoUrl)
                    }
                    ToolTip {
                        text: qsTr("拒绝后，脚本类文本保持不启用；下次刷新时会重新问你")
                        visible: parent.hovered
                    }
                }
            }
            }

            // HCI H10（ADR-434）：拒绝后果说明（H-19）。只在本次
            // 打开内刚拒绝、状态仍是 unverified 时出现；文案按设计
            // 文档 S-10 原文。回头路是真实存在的：拒绝只清固定公钥，
            // 下次刷新重新评估又回到待确认，到时再点「信任」即可
            // （见 ott_sdk.trust：拒绝仅对 pending 生效）。
            Text {
                objectName: "trustRejectedNote"
                Layout.fillWidth: true
                visible: root._trustRejected && root._repo
                         && (root._repo.trust_state || "") === "unverified"
                text: qsTr("已拒绝信任：脚本类文本不会启用，想改主意可随时点「信任」")
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCautionColor
                wrapMode: Text.Wrap
            }
            }
        }

        // ---- 已下架的源（HCI H10，ADR-434；H-15）----
        // 数据源：摘要 taken_down_sources（federation.taken_down_sources，
        // 每项只有 {label, authority}）。下架原因取不到——manifest 源级
        // rights 只含 license / provenance / status 三个字段
        // （ott_sdk.manifest._normalize_source_rights），没有原因字段，
        // 故清单只列源名 + 「已下架」状态，不编造原因（附录项 6 闭环）。
        // focusTakenDown 打开时本节亮起临界色边框（与 H2 的信任引导同款）。
        Rectangle {
            id: takenDownHighlight
            objectName: "takenDownSection"
            // 测试锚点（与 SubscriptionsDialog 行的 takenDownCount 同款）：
            // 组件模式下 Dialog 未打开，有效可见性恒为假，场景改断言它。
            readonly property int takenDownCount:
                root._repo && root._repo.taken_down_sources
                ? root._repo.taken_down_sources.length : 0
            Layout.fillWidth: true
            Layout.preferredHeight: takenDownColumn.implicitHeight + 8
            radius: Utils.radiusCard
            readonly property color _critical:
                Theme.currentTheme.colors.systemCriticalColor
            readonly property bool _highlight: root.focusTakenDown
            color: _highlight
                   ? Qt.rgba(_critical.r, _critical.g, _critical.b, 0.08)
                   : "transparent"
            border.color: _highlight ? _critical : "transparent"
            border.width: _highlight ? 1 : 0
            visible: root._repo && root._repo.taken_down_sources
                     && root._repo.taken_down_sources.length > 0

            ColumnLayout {
                id: takenDownColumn
                anchors.fill: parent
                anchors.leftMargin: 6
                anchors.rightMargin: 6
                anchors.topMargin: 4
                anchors.bottomMargin: 4
                spacing: 2

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.textColor
                    text: qsTr("已下架的源（%1）").arg(
                        root._repo && root._repo.taken_down_sources
                        ? root._repo.taken_down_sources.length : 0)
                }

                Repeater {
                    model: root._repo && root._repo.taken_down_sources
                           ? root._repo.taken_down_sources : []
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: modelData.label || modelData.authority || ""
                            typography: Typography.Body
                            color: Theme.currentTheme.colors.textColor
                            wrapMode: Text.NoWrap
                            elide: Text.ElideRight
                        }

                        Text {
                            text: Badges.rightsStatusLabel("taken-down")
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.systemCriticalColor
                        }
                    }
                }

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    wrapMode: Text.Wrap
                    text: qsTr("这些源已被下架，不再提供新内容；订阅本身保留，其余源不受影响。")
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
                    // 输入即校验：格式红字立刻出现/消失；换了输入，
                    // 上次的后端失败红字即失效（与 H3 同款“改到合法即清”）。
                    onTextChanged: {
                        root._pinFormatError = root._pinFormatErrorFor(pinRefInput.text.trim())
                        if (root._pinError !== "")
                            root._pinError = ""
                    }
                }

                Button {
                    objectName: "pinRefApplyButton"
                    text: root._pinnedRef !== "" ? qsTr("更新到该 tag") : qsTr("钉扎到该 tag")
                    onClicked: root._applyPin()
                }
            }

            // 即时格式红字：输入框下方，非法立刻出现、改对立刻消失。
            Text {
                objectName: "pinRefFormatErrorText"
                Layout.fillWidth: true
                visible: root._pinnable && root._pinFormatError !== ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCriticalColor
                wrapMode: Text.Wrap
                text: root._pinFormatError
            }

            // 不知道 tag：去仓库 Releases 页看已发布的版本号。
            Text {
                objectName: "pinRefReleasesHint"
                Layout.fillWidth: true
                visible: root._pinnable && root._releasesUrl !== ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                wrapMode: Text.Wrap
                textFormat: Text.RichText
                text: qsTr("不知道该填哪个 tag？<a href=\"%1\">打开这个仓库的 Releases 页面看看</a>，里面列出了可用的版本号").arg(root._releasesUrl)
                onLinkActivated: function(link) { Qt.openUrlExternally(link) }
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
                text: qsTr("钉住后，这个订阅只用你钉住的版本的内容；对方发了新版也不会自己变，想换版再来这里改。")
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
                // HCI H8（ADR-432）：“仅 raw.githubusercontent.com 地址可钉扎”
                // 是行话，换成人话：讲清“什么地址能钉、你这个为什么不能”。
                text: qsTr("只有地址是 raw.githubusercontent.com 开头的订阅才能钉版本，你这个订阅的地址不是这种，所以钉不了。")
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
