import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SourceBadges.js" as Badges
import "../helpers/FocusScroll.js" as FocusScroll

/**
 * 「我的订阅」：订阅（repo）级列表，与条目快照无关。
 *
 * 为什么需要（2026-10-18 review）：开源文库按源分组展示**快照**，订阅的
 * 管理入口只挂在组头上——首次拉取失败、空源、待信任、已禁用的订阅没有
 * 快照也就没有组头，用户找不到它。这里直接列出配置中的全部订阅，每行给
 * 出健康状态 + 启用开关 + 「管理」（打开 RepoConfigDialog）。
 *
 * 数据源：appBridge.getRepos()（后台加载的摘要）+ reposChanged 信号；
 * 状态文案由 statusText() 统一给出（单一事实源，ui-probe 断言同一属性）。
 * 已下架源由摘要 taken_down_sources 透传（D6 后续，ADR-424）：状态行
 * 报已下架数，行内亮红徽章；订阅行本身仍在，只是不再有对应条目组。
 */
Dialog {
    id: root
    objectName: "subscriptionsDialog"

    signal manageRequested(string repoId, string url, bool focusTrust, bool focusTakenDown)
    signal addRequested()

    property var _repos: []
    property bool _syncing: false  // 摘要回写时抑制 Switch 的 onCheckedChanged
    // ADR-636：订阅操作/刷新失败文案（reposLoadFailed 回写）；成功刷新即清。
    property string _error: ""

    title: qsTr("我的订阅")
    modal: true
    standardButtons: Dialog.Close
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy）。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗（附录项 5 已核实，见 ADR-433）。注意 Dialog 是 Popup
    // 不是 Item，不能直接挂 Keys（会报 "Could not attach Keys property
    // ... is not an Item"）；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape
    // ADR-822：宽高随文字倍率封顶 overlay（100% 520×480 不变），
    // 行高随倍率防 200% 两行文字溢出行框。
    width: Math.min(520 * Utils.textScale, Math.max(300, (QQC.Overlay.overlay ? QQC.Overlay.overlay.width : 544) - 24))
    height: Math.min(480 * Utils.textScale, Math.max(260, (QQC.Overlay.overlay ? QQC.Overlay.overlay.height : 504) - 24))

    function _isObject(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }

    // 计数只认真数组：字符串不逐字符数、数字不读出 undefined。
    function _listCount(value) {
        return (Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]") ? value.length : 0
    }

    // 订阅健康状态（按严重度取第一个命中）
    function statusText(repo) {
        if (!root._isObject(repo)) return ""
        if (repo.enabled !== true) return qsTr("已禁用")
        if (typeof repo.incompatible_reason === "string" && repo.incompatible_reason)
            return qsTr("不兼容：%1").arg(repo.incompatible_reason)
        if (repo.error) return qsTr("清单拉取失败，请检查网络或地址")
        // ADR-438（R4 第二遍，B2）：pending 长句缩短为状态短句——
        // “去哪确认”由行内「去确认」按钮表达，不靠文字。
        if ((repo.trust_state || "") === "pending") return qsTr("还没确认信任")
        var n = root._listCount(repo.authorities)
        if (n === 0) return qsTr("清单里没有可用的源")
        // D6 后续（ADR-424）：authorities 按 manifest 全量计数（含已下架
        // 源），这里把已下架数单独报出来，否则用户只看到条目组消失、
        // 看不到原因；全部下架时直接报“全部已下架”。
        var td = root._listCount(repo.taken_down_sources)
        if (td >= n) return qsTr("全部 %1 个源已下架").arg(n)
        if (td > 0) return qsTr("%1 个源 · %2 个已下架").arg(n).arg(td)
        return qsTr("%1 个源").arg(n)
    }

    function statusLevel(repo) {
        if (!root._isObject(repo) || repo.enabled !== true) return "muted"
        if ((typeof repo.incompatible_reason === "string" && repo.incompatible_reason)
                || repo.error) return "critical"
        var n = root._listCount(repo.authorities)
        if ((repo.trust_state || "") === "pending" || n === 0) return "caution"
        var td = root._listCount(repo.taken_down_sources)
        if (td > 0) return td >= n ? "critical" : "caution"
        return "ok"
    }

    function _setRepos(repos) {
        // 只认对象数组：null/字符串不逐字成行，含 null 元素先滤掉。
        var rows = []
        if ((Array.isArray(repos) || Object.prototype.toString.call(repos) === "[object V4Sequence]")) {
            for (var i = 0; i < repos.length; i++)
                if (root._isObject(repos[i])) rows.push(repos[i])
        }
        root._syncing = true
        try {
            root._repos = rows
        } finally {
            root._syncing = false
        }
    }

    // ADR-439（R4 第三遍）：键盘操作当前行——Enter 打开管理；pending 行
    // 直达信任确认（即行内「去确认」按钮的键盘等价）；其余行打开管理。
    // ADR-805：有已下架源的行 Enter 直达已下架一节——徽章点按是
    // 鼠标专属入口，键盘此前只能进管理再自己找那一节；与 pending
    // 直达信任同口径（行点按仍是普通管理，Enter 落最相关一节，
    // pending 优先于已下架）。
    function _activateCurrentRow() {
        if (!(Array.isArray(root._repos) || Object.prototype.toString.call(root._repos) === "[object V4Sequence]")) return
        var row = root._repos[repoList.currentIndex]
        if (!root._isObject(row)) return
        // ADR-442：manageRequested 是 4 参信号（H10 加 focusTakenDown），
        // 少传一参 QML 报 "Insufficient arguments"、信号根本不发——
        // 键盘 Enter 进管理自 H10 起就是断的，此处补齐第 4 参。
        var pending = (row.trust_state || "") === "pending"
        root.manageRequested(typeof row.repo_id === "string" ? row.repo_id : "",
                             typeof row.url === "string" ? row.url : "",
                             pending,
                             !pending && root._listCount(row.taken_down_sources) > 0)
    }

    // ADR-439（R4 第三遍）：Space 切换当前行的启用开关——Switch 本身
    // 不在 Tab 链里，键盘用户否则够不到它；调用与 Switch 同款
    // setRepoEnabled（_syncing 守卫在 Switch 侧，本函数只读当前态）。
    function _toggleCurrentRowEnabled() {
        if (!(Array.isArray(root._repos) || Object.prototype.toString.call(root._repos) === "[object V4Sequence]")) return
        var row = root._repos[repoList.currentIndex]
        if (!root._isObject(row) || !appBridge) return
        if (typeof row.url !== "string" || row.url === "") return
        appBridge.setRepoEnabled(row.url, row.enabled !== true)
    }

    onOpened: {
        root._error = ""
        if (!appBridge) return
        root._setRepos(appBridge.getRepos())
        appBridge.refreshRepos()
    }

    Connections {
        target: appBridge
        function onReposChanged(repos) {
            root._error = ""
            root._setRepos(repos)
        }
        // ADR-636：失败进对话框内错误行（此前无承接，刷新/启停失败
        // 静默，开关停在假状态）；只在对话框打开时承接，关窗后的
        // 失败归当时打开的弹窗。开关回滚：重发当前摘要副本重建行，
        // checked 回到实际值（_syncing 抑制回写触发）。
        function onReposLoadFailed(message) {
            if (!root.visible) return
            root._error = typeof message === "string" ? message : ""

            root._setRepos(root._repos.slice())
        }
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 8
        // HCI H9（ADR-433）：Esc 关窗兜底（见发现页同款注释）。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("共 %1 个订阅").arg(root._repos.length)
            }
            Button {
                id: subscriptionAddButton
                objectName: "subscriptionAddButton"
                text: qsTr("添加订阅")
                icon.name: "ic_fluent_add_20_regular"
                flat: true
                // ADR-439（R4 第三遍）：Tab 链 pin 住——添加订阅 → 列表 →
                // 关闭（默认顺序本就如此，显式写死防后续改版滑走）。
                KeyNavigation.tab: repoList
                onClicked: root.addRequested()
            }
        }

        // ADR-636：失败错误行——位置在计数行与列表之间，出现时不挤压
        // 行内控件（列表高度让出这一行）。
        Text {
            objectName: "subscriptionsErrorText"
            Layout.fillWidth: true
            visible: root._error !== ""
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            wrapMode: Text.Wrap
            announceOnChange: true
            announcePriority: Accessible.Assertive
            text: root._error
        }

        ListView {
            id: repoList
            objectName: "subscriptionList"
            Layout.fillWidth: true
            Layout.fillHeight: true
            Layout.minimumHeight: 120
            clip: true
            spacing: 4
            model: root._repos
            QQC.ScrollBar.vertical: QQC.ScrollBar { policy: QQC.ScrollBar.AsNeeded }

            // ADR-439（R4 第三遍）：列表键盘可达——方向键浏览（此前列表
            // 只能鼠标点行内开关/按钮）；Tab 链添加订阅 → 列表；焦点行
            // 从首行起。
            keyNavigationEnabled: true
            activeFocusOnTab: true
            KeyNavigation.backtab: subscriptionAddButton
            Accessible.name: qsTr("我的订阅列表")
            // ADR-797：键盘移行播报行名——焦点在列表本体、行内
            // Text 不在无障碍树，不播报读屏用户不知道移到了哪行；
            // 鼠标点行先设 currentIndex 后 forceActiveFocus，未获焦
            // 时不播。获焦时已有焦点行也播一次（Tab 进列表定位）。
            onCurrentIndexChanged: {
                if (activeFocus && currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            onActiveFocusChanged: {
                if (!activeFocus) return
                if (repoList.currentIndex < 0 && repoList.count > 0)
                    repoList.currentIndex = 0
                else if (currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            // ADR-789：模型在获焦后才到/重建时同样补焦点行（只靠获焦
            // 事件会在 count 为 0 时错过，之后焦点环一直缺席）。
            onCountChanged: {
                if (activeFocus && repoList.currentIndex < 0 && repoList.count > 0)
                    repoList.currentIndex = 0
            }
            // Enter：打开管理（pending 行直达信任确认）；Space：切换启用
            // 开关；上下键留给 keyNavigationEnabled，不另接 onUp/onDown。
            // ADR-838：激活/切换只认无修饰（Ctrl/Alt/Shift+Space 此前
            // 照样切换启用，口径与 ADR-832/835 按钮族一致）。
            Keys.onReturnPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                root._activateCurrentRow()
                event.accepted = true
            }
            Keys.onEnterPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                root._activateCurrentRow()
                event.accepted = true
            }
            Keys.onSpacePressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                root._toggleCurrentRowEnabled()
                event.accepted = true
            }
            // ADR-829：PageUp/PageDown 翻页、Home/End 首末行
            // （keyNavigationEnabled 只接上下单步）。
            Keys.onPressed: function(event) {
                FocusScroll.handleListNavKey(repoList, event, ListView.Contain)
            }

            delegate: Rectangle {
                id: row
                objectName: "subscriptionRow"
                required property var modelData
                // ADR-442（J8）：Qt 6 里 delegate 一旦声明 required
                // property，隐式的 index 上下文属性即被收回、必须显式
                // 声明——否则行点按 onClicked 里的 `index` 抛
                // ReferenceError、整行点按自 ADR-439 起就是断的（ui_probe
                // 实测：点行只报 212 行错、管理弹窗打不开）。
                required property int index
                readonly property string url:
                    typeof modelData.url === "string" ? modelData.url : ""
                readonly property string pinnedRef:
                    typeof modelData.pinned_ref === "string" ? modelData.pinned_ref : ""
                readonly property string statusText: root.statusText(modelData)
                readonly property string statusLevel: root.statusLevel(modelData)
                // HCI H2：pending 行是状态短句，单行截断；「去哪确认」
                // 由行内「去确认」按钮表达（ADR-438 删引导小字）。
                readonly property bool isPending: (modelData.trust_state || "") === "pending"
                // ADR-439（R4 第三遍）：键盘焦点态（H9 面板列表同款）。
                readonly property bool rowFocused:
                    ListView.isCurrentItem && repoList.activeFocus
                readonly property int takenDownCount:
                    root._listCount(modelData.taken_down_sources)
                width: repoList.width
                height: 56 * Utils.textScale
                // ADR-797：Rectangle 行此前无无障碍接口，行名取可见
                // 名称 + 状态短句（与 statusText 单一事实源一致）。
                Accessible.role: Accessible.ListItem
                Accessible.name: ((typeof row.modelData.name === "string" && row.modelData.name) || row.url)
                    + (row.statusText.length > 0 ? "，" + row.statusText : "")
                Accessible.selectable: true
                Accessible.selected: ListView.isCurrentItem
                // ADR-839：读屏 Press 与 Enter 同义（打开管理）；
                // 先同步焦点行再激活，免得读屏停在非当前行时
                // 打开的是另一行（鼠标点行同款同步，不抢键盘焦点，
                // 焦点归属由读屏 SetFocus 决定）。
                Accessible.onPressAction: {
                    repoList.currentIndex = index
                    root._activateCurrentRow()
                }
                radius: Utils.radiusCard
                // HCI H10（ADR-434）：整行可点——点行空白处与点「管理」
                // 同一入口（打开 RepoConfigDialog）。MouseArea 垫在最
                // 底层（RowLayout 的子项开关/按钮在上层，优先响应），
                // 悬停时行底色微变，提示“这行能点”。
                color: rowMouse.containsMouse
                       ? Theme.currentTheme.colors.subtleSecondaryColor
                       : Theme.currentTheme.colors.cardColor
                border.color: Theme.currentTheme.colors.cardBorderColor

                MouseArea {
                    id: rowMouse
                    anchors.fill: parent
                    cursorShape: Qt.PointingHandCursor
                    hoverEnabled: true
                    // ADR-439（R4 第三遍）：鼠标点行同步键盘焦点行，点后
                    // 方向键从该行继续走（H9 面板列表同款）。
                    onClicked: {
                        repoList.currentIndex = index
                        repoList.forceActiveFocus()
                        // ADR-442：补齐 manageRequested 第 4 参（见
                        // _activateCurrentRow），否则行点按打不开管理弹窗。
                        root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, false)
                    }
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 10
                    anchors.rightMargin: 6
                    spacing: 8

                    ColumnLayout {
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                        spacing: 2

                        RowLayout {
                            Layout.fillWidth: true
                            spacing: 6
                            Text {
                                Layout.fillWidth: true
                                Layout.minimumWidth: 0
                                text: (typeof row.modelData.name === "string" && row.modelData.name) || row.url
                                typography: Typography.BodyStrong
                                color: row.modelData.enabled === true
                                       ? Theme.currentTheme.colors.textColor
                                       : Theme.currentTheme.colors.textSecondaryColor
                                elide: Text.ElideRight
                                wrapMode: Text.NoWrap
                            }
                            Rectangle {
                                visible: (row.modelData.trust_state || "") !== ""
                                Layout.preferredWidth: trustText.implicitWidth + 10
                                Layout.preferredHeight: 18
                                radius: Utils.radiusCard
                                readonly property color badgeColor:
                                    Badges.trustColor(row.modelData.trust_state || "", Theme.currentTheme.colors)
                                color: Qt.rgba(badgeColor.r, badgeColor.g, badgeColor.b, 0.18)
                                Text {
                                    id: trustText
                                    anchors.centerIn: parent
                                    text: Badges.trustLabel(row.modelData.trust_state || "")
                                    typography: Typography.Caption
                                    color: parent.badgeColor
                                }
                            }
                            // 钉扎徽章（D2，ADR-417）：摘要 pinned_ref 透传，
                            // 钉扎的订阅在列表里一眼可见；改钉走「管理」弹窗。
                            Rectangle {
                                objectName: "subscriptionPinBadge"
                                visible: row.pinnedRef !== ""
                                Layout.preferredWidth: pinText.implicitWidth + 10
                                Layout.preferredHeight: 18
                                radius: Utils.radiusCard
                                color: Theme.currentTheme.colors.cardColor
                                border.color: Theme.currentTheme.colors.cardBorderColor
                                Text {
                                    id: pinText
                                    anchors.centerIn: parent
                                    text: qsTr("钉扎 @%1").arg(row.pinnedRef)
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                }
                            }
                            // 已下架徽章（D6 后续，ADR-424）：订阅里有源被
                            // 下架时亮红徽章；1 个只显示「已下架」，多个
                            // 显示个数。文案/配色走 SourceBadges.js。
                            // HCI H10（ADR-434）：徽章本身可点，点开直达
                            // 管理弹窗里的「已下架的源」清单（带
                            // focusTakenDown，见 RepoConfigDialog）。
                            Rectangle {
                                objectName: "subscriptionTakenDownBadge"
                                visible: row.takenDownCount > 0
                                Layout.preferredWidth: takenDownText.implicitWidth + 10
                                Layout.preferredHeight: 18
                                radius: Utils.radiusCard
                                readonly property color badgeColor:
                                    Badges.rightsStatusColor("taken-down", Theme.currentTheme.colors)
                                color: Qt.rgba(badgeColor.r, badgeColor.g, badgeColor.b, 0.18)
                                Text {
                                    id: takenDownText
                                    anchors.centerIn: parent
                                    text: row.takenDownCount > 1
                                          ? qsTr("已下架 ×%1").arg(row.takenDownCount)
                                          : Badges.rightsStatusLabel("taken-down")
                                    typography: Typography.Caption
                                    color: parent.badgeColor
                                }
                                MouseArea {
                                    anchors.fill: parent
                                    cursorShape: Qt.PointingHandCursor
                                    onClicked: root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, true)
                                }
                            }
                        }

                        Text {
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            text: row.statusText
                            typography: Typography.Caption
                            color: row.statusLevel === "critical"
                                   ? Theme.currentTheme.colors.systemCriticalColor
                                   : row.statusLevel === "caution"
                                     ? Theme.currentTheme.colors.systemCautionColor
                                     : Theme.currentTheme.colors.textSecondaryColor
                            wrapMode: Text.NoWrap
                            maximumLineCount: 1
                            elide: Text.ElideRight
                        }
                    }

                    Switch {
                        Accessible.name: qsTr("启用订阅 %1").arg((typeof row.modelData.name === "string" && row.modelData.name) || row.url)
                        objectName: "subscriptionEnabledSwitch"
                        checked: row.modelData.enabled === true
                        onCheckedChanged: {
                            if (!root._syncing && appBridge
                                    && checked !== (row.modelData.enabled === true))
                                appBridge.setRepoEnabled(row.url, checked)
                        }
                    }

                    // HCI H2（ADR-426）：pending 行「去确认」快捷按钮，
                    // 直达该订阅的信任行（经 manageRequested 带 focusTrust）。
                    Button {
                        objectName: "subscriptionConfirmTrustButton"
                        visible: row.isPending
                        text: qsTr("去确认")
                        // ADR-442：补齐 manageRequested 第 4 参（见
                        // _activateCurrentRow），否则「去确认」点按无反应。
                        onClicked: root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, true, false)
                    }

                    Button {
                        objectName: "subscriptionManageButton"
                        text: qsTr("管理")
                        flat: true
                        // ADR-442：补齐 manageRequested 第 4 参（见
                        // _activateCurrentRow），否则「管理」点按无反应。
                        onClicked: root.manageRequested(typeof row.modelData.repo_id === "string" ? row.modelData.repo_id : "", row.url, false, false)
                    }
                }

                // ADR-439（R4 第三遍）：键盘焦点环——焦点行描边（H9 面板
                // 列表同款）；纯 Rectangle 不拦截鼠标，点按仍落在下方 MouseArea。
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    color: "transparent"
                    border.width: 2
                    border.color: Theme.currentTheme.colors.primaryColor
                    radius: 6
                    visible: row.rowFocused
                }
            }

            // ADR-438（R4 第二遍，B5）：空态说明句删了——头行「添加订阅」
            // 按钮已在；空态本身由列表为空表达（repoList.count === 0
            // 时无行可显示）。
        }
    }
}
