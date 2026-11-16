import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/SourceBadges.js" as Badges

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
    width: Math.min(520, Math.max(300, (QQC.Overlay.overlay ? QQC.Overlay.overlay.width : 544) - 24))
    height: Math.min(480, Math.max(260, (QQC.Overlay.overlay ? QQC.Overlay.overlay.height : 504) - 24))

    // 订阅健康状态（按严重度取第一个命中）
    function statusText(repo) {
        if (!repo) return ""
        if (repo.enabled !== true) return qsTr("已禁用")
        if (repo.incompatible_reason) return qsTr("不兼容：%1").arg(repo.incompatible_reason)
        if (repo.error) return qsTr("清单拉取失败，请检查网络或地址")
        if ((repo.trust_state || "") === "pending") return qsTr("还没确认信任：这个订阅里的脚本类文本暂时打不开，确认后就能用")
        var n = repo.authorities ? repo.authorities.length : 0
        if (n === 0) return qsTr("清单里没有可用的源")
        // D6 后续（ADR-424）：authorities 按 manifest 全量计数（含已下架
        // 源），这里把已下架数单独报出来，否则用户只看到条目组消失、
        // 看不到原因；全部下架时直接报“全部已下架”。
        var td = repo.taken_down_sources ? repo.taken_down_sources.length : 0
        if (td >= n) return qsTr("全部 %1 个源已下架").arg(n)
        if (td > 0) return qsTr("%1 个源 · %2 个已下架").arg(n).arg(td)
        return qsTr("%1 个源").arg(n)
    }

    function statusLevel(repo) {
        if (!repo || repo.enabled !== true) return "muted"
        if (repo.incompatible_reason || repo.error) return "critical"
        if ((repo.trust_state || "") === "pending"
                || !repo.authorities || repo.authorities.length === 0) return "caution"
        var td = repo.taken_down_sources ? repo.taken_down_sources.length : 0
        if (td > 0) return td >= repo.authorities.length ? "critical" : "caution"
        return "ok"
    }

    function _setRepos(repos) {
        root._syncing = true
        root._repos = repos || []
        root._syncing = false
    }

    onOpened: {
        if (!appBridge) return
        root._setRepos(appBridge.getRepos() || [])
        appBridge.refreshRepos()
    }

    Connections {
        target: appBridge
        function onReposChanged(repos) { root._setRepos(repos) }
    }

    ColumnLayout {
        Layout.fillWidth: true
        Layout.fillHeight: true
        spacing: 8
        // HCI H9（ADR-433）：Esc 关窗兜底（见发现页同款注释）。
        Keys.onEscapePressed: function(event) { root.close(); event.accepted = true }

        RowLayout {
            Layout.fillWidth: true
            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("共 %1 个订阅").arg(root._repos.length)
            }
            Button {
                objectName: "subscriptionAddButton"
                text: qsTr("添加订阅")
                icon.name: "ic_fluent_add_20_regular"
                flat: true
                onClicked: root.addRequested()
            }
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

            delegate: Rectangle {
                id: row
                objectName: "subscriptionRow"
                required property var modelData
                readonly property string url: modelData.url || ""
                readonly property string pinnedRef: modelData.pinned_ref || ""
                readonly property string statusText: root.statusText(modelData)
                readonly property string statusLevel: root.statusLevel(modelData)
                // HCI H2（ADR-426）：pending 行加引导小字 + 「去确认」
                // 快捷按钮，行高随之加高；非 pending 行保持原高。
                readonly property bool isPending: (modelData.trust_state || "") === "pending"
                readonly property int takenDownCount:
                    modelData.taken_down_sources ? modelData.taken_down_sources.length : 0
                width: repoList.width
                // HCI H2：pending 行状态长句可换两行 + 引导小字可换两行，
                // 最窄 300 px 时也需 96 px 才不裁切；其余行保持 56。
                height: row.isPending ? 96 : 56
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
                    onClicked: root.manageRequested(row.modelData.repo_id || "", row.url, false)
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
                                text: row.modelData.name || row.url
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
                                    onClicked: root.manageRequested(row.modelData.repo_id || "", row.url, false, true)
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
                            // HCI H2：pending 状态文案是大白话长句，允许换两行；
                            // 其余状态仍是短句，单行截断。
                            wrapMode: row.isPending ? Text.Wrap : Text.NoWrap
                            maximumLineCount: row.isPending ? 2 : 1
                            elide: Text.ElideRight
                        }

                        // HCI H2（ADR-426）：pending 行引导小字——告诉用户
                        // 去哪确认（「管理」→「信任」），不用自己找。
                        Text {
                            objectName: "subscriptionTrustGuideText"
                            Layout.fillWidth: true
                            Layout.minimumWidth: 0
                            visible: row.isPending
                            text: qsTr("脚本源暂不启用，点「管理」→「信任」后启用")
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.systemCautionColor
                            wrapMode: Text.Wrap
                            maximumLineCount: 2
                            elide: Text.ElideRight
                        }
                    }

                    Switch {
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
                        onClicked: root.manageRequested(row.modelData.repo_id || "", row.url, true)
                    }

                    Button {
                        objectName: "subscriptionManageButton"
                        text: qsTr("管理")
                        flat: true
                        onClicked: root.manageRequested(row.modelData.repo_id || "", row.url, false)
                    }
                }
            }

            Text {
                anchors.centerIn: parent
                visible: repoList.count === 0
                text: qsTr("还没有订阅，点「添加订阅」加入源仓库")
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }
}
