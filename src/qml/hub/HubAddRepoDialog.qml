// HubAddRepoDialog.qml — 载文中心添加订阅对话框子系统（Phase 4-part19）
// 从 TextLoadHubPage.qml 抽出：添加订阅 Dialog 本体整体迁入，含订阅
// Connections 三路（reposLoadFailed / reposChanged /
// repoManifestPreviewed）与 URL 输入、预览、目录仓库列表、错误提示
// 全部 UI，行为逐字保留。页面只留实例与信号接线，仍以
// addRepoDialog.open() 打开（RepoEntriesPanel 的 onAddRepoRequested 与
// HubRepoDialogs 转发的 SubscriptionsDialog onAddRequested 入口不变）。
//
// 信号与原内联实现一一对应（页面接线同步执行）：
//   subscriptionAddedRequested：订阅添加成功（原写页面 statusMessage
//     并发成功通知；_awaitingAdd 守卫仍在组件内，目录直加不置
//     _awaitingAdd、故不发成功信号的原语义保留）。
//   previewStartedRequested / previewFinishedRequested：预览请求发出 /
//     结果到达（原置页面 repoManifestPreviewLoading 真 / 假；结果到达
//     的信号先于 _error / _preview 回写发射，与原先置标志的顺序一致）。
// 约定说明：对话框自身的 addRepo / previewRepoManifest 调用走 bridge
// 属性（页面供给 appBridge），这是对话框的本职操作，与 components/ 下
// RepoConfigDialog 直接走 appBridge 的惯例一致；页面级副作用一律走
// 信号，不直写页面属性、不调页面函数。失败重开（onReposLoadFailed 内
// root.open()）是对话框自身行为，留在组件内。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Dialog {
    id: root
    title: qsTr("添加订阅")
    modal: true
    standardButtons: Dialog.Ok | Dialog.Cancel
    property string _error: ""
    property bool _awaitingAdd: false
    property var _preview: null
    property var _directoryRepos: []

    // 桥接（页面以 bridge: appBridge 供给；订阅 Connections 的 target，
    // 也是对话框自身 addRepo / previewRepoManifest 调用的接收方）。
    property var bridge: null

    // 订阅添加成功（原写页面 statusMessage 并发成功通知，页面接线执行）。
    signal subscriptionAddedRequested()
    // 浏览注册表（页面接线打开 HubRegistryDiscoveryDialog）。
    signal discoveryRequested()
    // 预览请求发出 / 预览结果到达（原置页面 repoManifestPreviewLoading
    // 真 / 假，页面接线执行；本组件内只维护 _error / _preview /
    // _directoryRepos 三项自身状态）。
    signal previewStartedRequested()
    signal previewFinishedRequested()

    onOpened: {
        addRepoUrlField.text = ""
        root._error = ""
        root._preview = null
        root._directoryRepos = []
        addRepoUrlField.forceActiveFocus()
    }
    onAccepted: {
        var u = addRepoUrlField.text.trim()
        if (u.length > 0 && root.bridge) {
            root._awaitingAdd = true
            root.bridge.addRepo(u)
        }
    }

    // 添加失败（网络/校验）→ 弹窗内提示，不关闭
    Connections {
        target: root.bridge
        function onReposLoadFailed(message) {
            root._awaitingAdd = false
            root._error = message
            root.open()
        }
        function onReposChanged(repos) {
            if (!root._awaitingAdd) return
            root._awaitingAdd = false
            root.subscriptionAddedRequested()
        }
        function onRepoManifestPreviewed(result) {
            root.previewFinishedRequested()
            if (result && result.error) {
                root._error = result.error
            } else {
                root._preview = result
                if (result && result.type === "directory" && result.repositories)
                    root._directoryRepos = result.repositories
            }
        }
    }

    ColumnLayout {
        width: 420
        spacing: 8

        Text {
            Layout.fillWidth: true
            typography: Typography.Body
            color: Theme.currentTheme.colors.textColor
            text: qsTr("粘贴源仓库订阅 URL（ott-repo.json）：")
        }

        TextField {
            id: addRepoUrlField
            Layout.fillWidth: true
            placeholderText: "https://example.com/ott-repo.json"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Button {
                text: qsTr("预览")
                flat: true
                enabled: addRepoUrlField.text.trim().length > 0 && root.bridge !== null
                onClicked: {
                    root._error = ""
                    root._preview = null
                    root._directoryRepos = []
                    root.previewStartedRequested()
                    root.bridge.previewRepoManifest(addRepoUrlField.text.trim())
                }
            }

            Button {
                text: qsTr("浏览注册表")
                flat: true
                onClicked: root.discoveryRequested()
            }

            Text {
                Layout.fillWidth: true
                visible: root._preview !== null
                text: root._preview
                      ? (root._preview.name + (root._preview.description ? " — " + root._preview.description : ""))
                      : ""
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                elide: Text.ElideRight
            }
        }

        // 目录 manifest：列出可添加的仓库引用（不自动订阅）
        ColumnLayout {
            visible: root._directoryRepos.length > 0
            Layout.fillWidth: true
            spacing: 4

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("该地址是一个目录，选择要添加的仓库：")
            }

            Repeater {
                model: root._directoryRepos
                delegate: Button {
                    Layout.fillWidth: true
                    text: modelData.label || modelData.url
                    flat: true
                    onClicked: {
                        if (root.bridge) root.bridge.addRepo(modelData.url)
                        root.close()
                    }
                }
            }
        }

        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            text: root._error
            wrapMode: Text.Wrap
            visible: text.length > 0
        }
    }
}
