import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SourceBadges.js" as Badges
import "../helpers/FocusScroll.js" as FocusScroll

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
    // unverified——ADR-441 拒绝态信任行只留「信任」按钮的显示条件。
    // unverified 同时也是无签名订阅的常态（与“刚拒绝”无法从摘要
    // 区分），故只用会话内标志，不靠状态本身判断；关窗或状态回到
    // pending/verified 即清。
    property bool _trustRejected: false
    property string _pinError: ""  // 钉扎失败文案（reposLoadFailed 回写）
    // ADR-636：非钉扎操作（启用/信任/刷新）失败文案，与钉扎错误分流，
    // 不再一律写进钉扎节冒充钉扎失败。
    property string _repoError: ""
    property string _pinFormatError: ""  // 钉扎格式即时校验文案（输入时重算）
    // ADR-442（R4 第三遍）：钉扎提交进行中——钉扎/清除按钮禁用 +
    // 输入框只读（防重复提交）；信任确认点下后按钮组消失，焦点回落
    // 到启用开关（_trustFocusReturn 标志，见 _setRepo）。
    property bool _pinApplying: false
    property bool _trustFocusReturn: false
    // Releases 页：raw.githubusercontent.com/<owner>/<repo>/<ref>/…
    // → https://github.com/<owner>/<repo>/releases（不知道 tag 时去看）。
    readonly property string _releasesUrl: {
        var parts = (root.repoUrl || "").split("/")
        // owner/repo 段只认 GitHub 名字字符集：query/反斜杠/空段/点段
        // 一律不拼 URL，防段注入把链接带去别处。
        if (parts.length >= 5 && parts[2] === "raw.githubusercontent.com"
                && /^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$/.test(parts[3])
                && /^[A-Za-z0-9._-]+$/.test(parts[4])
                && parts[4] !== "." && parts[4] !== "..")
            return "https://github.com/" + parts[3] + "/" + parts[4] + "/releases"
        return ""
    }
    // 可钉扎地址：只有 raw.githubusercontent.com 的 URL 才有可替换的 ref 段
    // （D2，ADR-416：Pages / 其它 http(s) / file:// 均不支持钉扎）。
    readonly property bool _pinnable:
        (root.repoUrl || "").indexOf("https://raw.githubusercontent.com/") === 0
    readonly property string _pinnedRef:
        root._repo && typeof root._repo.pinned_ref === "string"
        ? root._repo.pinned_ref : ""

    function _isObject(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }

    // 不支持源清单只认字符串数组；字符串/数字等毒化值不逐字拆、不 join 崩。
    function _unsupportedText() {
        if (!root._repo || !(Array.isArray(root._repo.unsupported_sources) || Object.prototype.toString.call(root._repo.unsupported_sources) === "[object V4Sequence]"))
            return ""
        var names = []
        for (var i = 0; i < root._repo.unsupported_sources.length; i++) {
            var name = root._repo.unsupported_sources[i]
            if (typeof name === "string" && name !== "") names.push(name)
        }
        return names.join("、")
    }

    // 已下架清单只认对象数组；字符串按字符计数/逐字成行一律不认。
    function _takenDownSources() {
        if (!root._repo || !(Array.isArray(root._repo.taken_down_sources) || Object.prototype.toString.call(root._repo.taken_down_sources) === "[object V4Sequence]"))
            return []
        var rows = []
        for (var i = 0; i < root._repo.taken_down_sources.length; i++) {
            if (root._isObject(root._repo.taken_down_sources[i]))
                rows.push(root._repo.taken_down_sources[i])
        }
        return rows
    }

    title: qsTr("管理订阅源")
    modal: true
    standardButtons: Dialog.Close
    // ADR-442（R4 第三遍，J7）：H9 同款 Esc 关窗——RinUI Dialog 默认
    // closePolicy 是 NoAutoClose，Esc 不关窗；Dialog 是 Popup 不是
    // Item，不能直接挂 Keys；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    focus: true
    closePolicy: QQC.Popup.CloseOnEscape
    // Popup 非 Item 派生，Window.window 附加属性不可用；Overlay.overlay 支持附加到
    // Popup 且尺寸等于窗口内容区（RinUI Dialog 的 Overlay.modal 同款机制）
    // ADR-822：宽高随文字倍率封顶 overlay（100% 420×540 不变）；
    // 正文进滚动区（见下），200%×520 内容超高时区内滚、删除按钮可达。
    width: Math.min(420 * Utils.textScale, Math.max(280, (QQC.Overlay.overlay ? QQC.Overlay.overlay.width : 444) - 24))
    height: Math.min(540 * Utils.textScale, Math.max(300, (QQC.Overlay.overlay ? QQC.Overlay.overlay.height : 564) - 24))

    // trust 徽章文案与配色统一走 helpers/SourceBadges.js（单一事实源）

    // 摘要回写走此函数：绑定重算会触发 Switch.onCheckedChanged，必须守卫，
    // 否则每次刷新摘要都白调一次 setRepoEnabled（写配置 + refreshRepos）。
    // 钉扎输入框同理：摘要回写时把输入框同步为当前钉扎值，但用户正在输入
    // （activeFocus）时不覆盖，避免刷新打断编辑；失败文案随成功刷新清除。
    function _setRepo(repo) {
        if (repo !== null && !root._isObject(repo)) repo = null
        root._syncingSwitch = true
        try {
            root._repo = repo
        } finally {
            root._syncingSwitch = false
        }
        // HCI H10：信任回到 pending/verified/failed，说明拒绝已是过去
        // 的事（下次刷新重新评估又回到待确认），拒绝态的「信任」按钮
        // 随之收起；仍是 unverified 时保留本次会话的拒绝标志，按钮继续显示。
        if (repo && (repo.trust_state || "") !== "unverified")
            root._trustRejected = false
        if (pinRefInput && !pinRefInput.activeFocus)
            pinRefInput.text = repo && typeof repo.pinned_ref === "string"
                ? repo.pinned_ref : ""
        root._pinError = ""
        root._repoError = ""
        // ADR-442：钉扎提交的回包（成功）到此——摘要回写即提交完成，
        // 进行中标志清掉（失败一路见 onReposLoadFailed；并发刷新的
        // 摘要回包先到也无害：钉扎值已同步写盘，再点是幂等重设）。
        root._pinApplying = false
        // ADR-442：信任确认点下后按钮组消失，焦点回落到启用开关
        // （下一节首个控件）。两点击回路中回到 pending / 拒绝态时
        // 按钮仍在、焦点不动，标志保留到终态；关窗即清（见 onClosed）。
        if (root._trustFocusReturn) {
            var trustState = repo ? (repo.trust_state || "") : ""
            var buttonsGone = !(trustState === "pending"
                || (root._trustRejected && trustState === "unverified"))
            if (buttonsGone) {
                root._trustFocusReturn = false
                if (trustConfirmButton.activeFocus)
                    enableRepoSwitch.forceActiveFocus()
            }
        }
    }

    // 钉扎格式即时校验（HCI H7，ADR-431）：与后端 ott_sdk.pinning
    // is_valid_repo_ref 同口径（单段 git ref），只在前端提前拦住、
    // 给人话提示；控制字符一类输不进来的检查仍留给后端。
    // 返回 "" = 格式通过；否则返回人话错误文案。
    function _pinFormatErrorFor(ref) {
        if (typeof ref !== "string")
            return qsTr("tag 里不能含 .. ~ ^ : ? * [ \\ @{ # % 这些字符")
        ref = ref.trim()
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
        // 与后端 is_valid_repo_ref 同口径：单独 "@" 与控制字符/代理字符不放行。
        if (ref === "@" || /[\u0000-\u001f\u007f\ud800-\udfff]/.test(ref))
            return qsTr("tag 里不能含 .. ~ ^ : ? * [ \\ @{ # % 这些字符")
        var bad = ["..", "~", "^", ":", "?", "*", "[", "\\", "@{", "#", "%"]
        for (var i = 0; i < bad.length; i++)
            if (ref.indexOf(bad[i]) !== -1)
                return qsTr("tag 里不能含 .. ~ ^ : ? * [ \\ @{ # % 这些字符")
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
        // 无 bridge 时不置进行中标志——没有回包来清它，会永久卡死。
        if (!appBridge) return
        // ADR-442：格式通过才置进行中——非法输入不调后端，标志不置
        // （H7 守卫顺序不变）；回包两路清标志：成功见 _setRepo，
        // 失败见 onReposLoadFailed。
        root._pinApplying = true
        if (appBridge) appBridge.setRepoPinnedRef(root.repoUrl, ref)
    }

    // 清除钉扎：回到跟随订阅 URL 自带的 ref。
    function _clearPin() {
        root._pinError = ""
        if (!appBridge) return
        // ADR-442：与钉扎同一后端路径，进行中标志同款处理。
        root._pinApplying = true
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
        root._trustFocusReturn = false
    }

    Connections {
        target: appBridge
        function onReposChanged(repos) {
            if (!(Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) return
            for (var i = 0; i < repos.length; i++) {
                if (root._isObject(repos[i]) && typeof repos[i].url === "string"
                        && repos[i].url === root.repoUrl) {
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
        // ADR-442：失败也是钉扎提交的回包，进行中标志随之清掉。
        // ADR-636：按进行中状态分流——钉扎提交中归钉扎错误行；其余
        // （启用开关/信任/打开刷新）归通用错误行，开关回滚到实际值、
        // 拒绝乐观标志与焦点回落标志一并撤销。不加 visible 守卫：
        // 组件模式下对话框未 open 时 visible 为假，守卫会挡住钉扎
        // 回包；关窗后的失败（如删除）写进错误行会在下次打开时被
        // _setRepo 清掉，「我的订阅」错误行同步承接。
        function onReposLoadFailed(message) {
            if (typeof message !== "string") message = ""
            if (root._pinApplying) {
                root._pinError = message
                root._pinApplying = false
                return
            }
            root._repoError = message
            root._trustRejected = false
            root._trustFocusReturn = false
            root._syncingSwitch = true
            try {
                enableRepoSwitch.checked = root._repo ? root._repo.enabled === true : false
            } finally {
                root._syncingSwitch = false
            }
        }
    }

    // ADR-822：正文滚动区——此前 ColumnLayout 直接 fillHeight，
    // 200%×520 内容隐式高 551 > 弹窗 496，布局压缩各节、删除
    // 按钮半截压在 footer 下不可达。内列 height 钉 implicitHeight
    // 防压缩重叠（源详情同款病灶），焦点跟随滚动走 FocusScroll。
    QQC.ScrollView {
        id: bodyScrollView
        objectName: "repoConfigBodyScrollView"
        Layout.fillWidth: true
        Layout.fillHeight: true
        clip: true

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
        // 宽取视口可用宽（parent 是 Flickable contentItem，宽随
        // 内容隐式宽循环、行会被压窄）；高取内容与视口较大者，
        // 短内容时 spacer 撑满、删除区钉底（100% 几何不变），
        // 长内容时超高滚动不压缩。
        width: bodyScrollView.availableWidth
        height: Math.max(implicitHeight, bodyScrollView.availableHeight)
        spacing: 10
        property var _focusItem: Window.window ? Window.window.activeFocusItem : null
        on_FocusItemChanged: {
            if (_focusItem && FocusScroll.isDescendantOf(_focusItem, this))
                bodyScrollView.ensureItemVisible(_focusItem)
        }
        // ADR-442（R4 第三遍，J7）：Esc 关窗兜底——closePolicy 只在
        // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
        // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }
        // ADR-830：正文翻页键（口径见 FocusScroll.handleScrollKey）。
        Keys.onPressed: function(event) {
            FocusScroll.handleScrollKey(bodyScrollView.contentItem, event)
        }

        // ---- 基本信息 ----
        ColumnLayout {
            Layout.fillWidth: true
            spacing: 2

            Text {
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                text: root._repo && typeof root._repo.name === "string" && root._repo.name ? root._repo.name : (root.repoId || qsTr("未知订阅源"))
                typography: Typography.BodyStrong
                color: Theme.currentTheme.colors.textColor
                wrapMode: Text.NoWrap
                elide: Text.ElideRight
                HoverHandler { id: repoNameHover }
                ToolTip {
                    id: repoNameTip
                    text: root._repo && typeof root._repo.name === "string" && root._repo.name ? root._repo.name : (root.repoId || qsTr("未知订阅源"))
                    visible: repoNameHover.hovered || repoNameTip.hovered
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
                    id: repoUrlTip
                    text: root.repoUrl || root.repoId
                    visible: repoUrlHover.hovered || repoUrlTip.hovered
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
                text: root._repo && root._isObject(root._repo.maintainer)
                      && typeof root._repo.maintainer.name === "string" && root._repo.maintainer.name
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
                text: root._unsupportedText() !== ""
                      ? qsTr("不支持源：%1").arg(root._unsupportedText()) : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCautionColor
                wrapMode: Text.Wrap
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

            // HCI H10（ADR-434）：信任行包一层 ColumnLayout 供高亮
            // 矩形量高；ADR-441 删「信任状态」标签与拒绝说明小字后，
            // 徽章与按钮本身即是状态表达，行高与原来一致。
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

            Rectangle {
                Layout.preferredWidth: badgeText.implicitWidth + 12
                Layout.preferredHeight: 20 * Utils.textScale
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

            // TOFU pending：信任 / 拒绝；本次打开内刚拒绝且状态仍是
            // unverified 时只留「信任」按钮（ADR-441，替代 H10 的拒绝
            // 说明小字）：点「信任」触发刷新重评估回 pending，再点一次
            // 即确认；拒绝只清固定公钥，下次刷新重新评估又回到待确认，
            // 回头路由按钮本身表达，不再靠小字。
            RowLayout {
                visible: root._repo && (((root._repo.trust_state || "") === "pending")
                            || (root._trustRejected && (root._repo.trust_state || "") === "unverified"))
                spacing: 6

                Button {
                    id: trustConfirmButton
                    objectName: "trustConfirmButton"
                    text: qsTr("信任")
                    highlighted: true
                    onClicked: {
                        // ADR-442：点下即记焦点回落——确认后按钮组消失，
                        // 摘要回包到 _setRepo 时焦点回落到启用开关。
                        root._trustFocusReturn = true
                        if (appBridge) appBridge.confirmRepoTrust(root.repoUrl)
                    }
                    // HCI H10（ADR-434）：按钮后果说明——点之前就
                    // 知道点了会怎样（H-19 的另一半）。
                    // ADR-793：后果说明获焦时也显示（键盘用户点之前
                    // 同样要知道点了会怎样），并收进 Accessible.description。
                    Accessible.description: qsTr("确认后，这个订阅里的脚本类文本就能启用")
                    ToolTip {
                        id: trustConfirmTip
                        text: qsTr("确认后，这个订阅里的脚本类文本就能启用")
                        delay: 600
                        visible: (parent.hovered || parent.activeFocus || trustConfirmTip.hovered) && !parent.pressed
                    }
                }
                Button {
                    objectName: "trustRejectButton"
                    visible: root._repo && (root._repo.trust_state || "") === "pending"
                    text: qsTr("拒绝")
                    onClicked: {
                        // HCI H10：先立拒绝标志再调后端——拒绝态的
                        // 「信任」按钮不依赖后端回包的时序。
                        root._trustRejected = true
                        // ADR-442：拒绝按钮点下后即消失（只在 pending
                        // 时出现），焦点直接落到信任行剩下的「信任」
                        // 按钮——回头路本身就是焦点去向。
                        trustConfirmButton.forceActiveFocus()
                        if (appBridge) appBridge.rejectRepoTrust(root.repoUrl)
                    }
                    Accessible.description: qsTr("拒绝后，脚本类文本保持不启用；下次刷新时会重新问你")
                    ToolTip {
                        id: trustRejectTip
                        text: qsTr("拒绝后，脚本类文本保持不启用；下次刷新时会重新问你")
                        delay: 600
                        visible: (parent.hovered || parent.activeFocus || trustRejectTip.hovered) && !parent.pressed
                    }
                }
            }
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
            readonly property int takenDownCount: root._takenDownSources().length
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
                     && (Array.isArray(root._repo.taken_down_sources) || Object.prototype.toString.call(root._repo.taken_down_sources) === "[object V4Sequence]")
                     && takenDownCount > 0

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
                    text: qsTr("已下架的源（%1）").arg(takenDownHighlight.takenDownCount)
                }

                Repeater {
                    model: root._takenDownSources()
                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: (typeof modelData.label === "string" && modelData.label)
                                  || (typeof modelData.authority === "string" ? modelData.authority : "")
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

                // ADR-441：下架说明句已删——标题 + 徽章已说明“已下架”；
                // 订阅保留由弹窗其余各节（启用 / 钉扎 / 删除仍在）表达。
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
                Accessible.name: qsTr("启用该订阅源")
                id: enableRepoSwitch
                objectName: "repoConfigEnableSwitch"
                checked: root._repo ? root._repo.enabled === true : false
                onCheckedChanged: {
                    if (!root._syncingSwitch && appBridge && root._repo)
                        appBridge.setRepoEnabled(root.repoUrl, checked)
                }
            }
        }

        // ADR-441：禁用后果小字已删——开关本身就是动作；禁用后果由
        // 列表状态变化表达（截图复核：禁用后面板组态一眼可辨）。
        // ADR-636：非钉扎操作失败错误行，紧贴启用开关下方。
        Text {
            objectName: "repoConfigErrorText"
            Layout.fillWidth: true
            visible: root._repoError !== ""
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            wrapMode: Text.Wrap
            announceOnChange: true
            announcePriority: Accessible.Assertive
            text: root._repoError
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
                    Accessible.name: qsTr("钉扎 tag")
                    id: pinRefInput
                    inputMethodHints: Qt.ImhNoAutoUppercase | Qt.ImhNoPredictiveText
                    objectName: "pinRefField"
                    Layout.fillWidth: true
                    Layout.preferredHeight: 30
                    placeholderText: qsTr("输入 tag，如 v1.2.3")
                    // ADR-442：钉扎提交中只读（仍可获焦，焦点不丢；
                    // 失败重开时 _pinApplying 已清，自动恢复可编辑）。
                    readOnly: root._pinApplying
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
                    // ADR-442：钉扎提交中禁用，防重复点（回包两路清标志）。
                    enabled: !root._pinApplying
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
                announceOnChange: true
                announcePriority: Accessible.Assertive
                text: root._pinFormatError
            }

            // ADR-441：不知道 tag 时去仓库 Releases 页看已发布的版本号——
            // 问句与说明已删，链接本身做成独立行内按钮（文字只剩动作本身）；
            // 按钮可键盘聚焦，比富文本链接更易到达（R3）。
            Button {
                objectName: "pinRefReleasesButton"
                Layout.alignment: Qt.AlignLeft
                visible: root._pinnable && root._releasesUrl !== ""
                text: qsTr("查看 Releases 里的可用版本")
                flat: true
                onClicked: Qt.openUrlExternally(root._releasesUrl)
            }

            RowLayout {
                Layout.fillWidth: true
                spacing: 8
                visible: root._pinnable && root._pinnedRef !== ""

                Button {
                    objectName: "pinRefClearButton"
                    text: qsTr("清除钉扎")
                    flat: true
                    // ADR-442：清除与钉扎同一后端路径，提交中同款禁用。
                    enabled: !root._pinApplying
                    onClicked: root._clearPin()
                }

                // ADR-441：清除说明小字已删——清除后状态词回落为
                // 「跟随默认分支」即说明。
            }

            // ADR-441：钉扎语义小字已删——语义由「已钉扎 @x」状态词 +
            // 钉扎 / 更新 / 清除三按钮并存表达（截图复核状态行是否读得出“冻结”含义）。
            Text {
                Layout.fillWidth: true
                visible: root._pinError !== ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.systemCriticalColor
                wrapMode: Text.Wrap
                announceOnChange: true
                announcePriority: Accessible.Assertive
                text: root._pinError
            }

            // 不可钉扎地址：不给输入框，钉扎入口不出现即说明不可钉；
            // 状态词「跟随默认分支」说明结果（ADR-441 删 H8 人话说明句，
            // 截图复核：状态行 + 无入口一眼可辨）。
            // 非法钉扎不在此拦，后端 setRepoPinnedRef 同样拒绝，见 ADR-416。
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

            // ADR-441：删除行内后果小字已删（确认弹窗已完整说明同一后果，
            // 见 E30）；按钮右对齐，危险区由位置与删除确认表达。
            Item { Layout.fillWidth: true }

            Button {
                id: deleteRepoButton
                objectName: "repoConfigDeleteButton"
                text: qsTr("删除订阅")
                icon.name: "ic_fluent_delete_20_regular"
                onClicked: removeConfirmDialog.open()
            }
        }
    }
    }

    // ---- 删除确认 ----
    Dialog {
        id: removeConfirmDialog
        objectName: "removeConfirmDialog"
        title: qsTr("确认删除订阅")
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel
        // ADR-442（J7）：嵌套确认弹窗同款 Esc 关窗——RinUI 默认
        // NoAutoClose 时 Esc 按下毫无反应；closePolicy 只在弹窗本身
        // 获焦时生效（打开即获焦点，见探针），层叠逐层关。
        focus: true
        closePolicy: QQC.Popup.CloseOnEscape

        Text {
            text: qsTr("确定删除订阅源「%1」吗？该源的全部已缓存文本将一并清除，此操作不可撤销。")
                .arg(root._repo && typeof root._repo.name === "string" && root._repo.name ? root._repo.name : root.repoUrl)
            wrapMode: Text.Wrap
            width: Math.min(360 * Utils.textScale,
                            QQC.Overlay.overlay
                            ? QQC.Overlay.overlay.width - 72
                            : 360 * Utils.textScale)
        }

        onAccepted: {
            if (appBridge) appBridge.removeRepo(root.repoUrl)
            root.close()
        }

        // ADR-442：取消 / Esc 后焦点回到打开确认弹窗的删除按钮
        // （确认弹窗关掉后焦点无默认去向，不锁死会滑到对话框根）。
        onRejected: deleteRepoButton.forceActiveFocus()
    }
}
