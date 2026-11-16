// HubAddRepoDialog.qml — 载文中心添加订阅对话框子系统（Phase 4-part19）
// 从 TextLoadHubPage.qml 抽出：添加订阅 Dialog 本体整体迁入，含订阅
// Connections 三路（reposLoadFailed / reposChanged /
// repoManifestPreviewed）与 URL 输入、预览、目录仓库列表、错误提示
// 全部 UI，行为逐字保留。页面只留实例与信号接线，仍以
// addRepoDialog.open() 打开（RepoEntriesPanel 的 onAddRepoRequested 与
// HubRepoDialogs 转发的 SubscriptionsDialog onAddRequested 入口不变）。
//
// 信号与原内联实现一一对应（页面接线同步执行）：
//   subscriptionAddedRequested(url, name)：订阅添加成功（原写页面
//     statusMessage 并发成功通知；_awaitingAdd 守卫仍在组件内；目录直加行
//     自 HCI H1 起经 _markDirSubscribed 同样发此信号，见 ADR-425；
//     HCI H2（ADR-426）起带 url/name：页面据此查新订阅 trust_state，
//     pending 时改发信任引导 toast。URL 输入路径的 name 为 ""，页面
//     以 getRepos() 摘要的 name 回退）。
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
    property string _awaitingUrl: ""  // HCI H2：URL 输入路径待确认的订阅地址
    property var _preview: null
    property var _directoryRepos: []

    // 桥接（页面以 bridge: appBridge 供给；对话框自身 addRepo /
    // previewRepoManifest 调用的接收方；订阅 Connections 的 target
    // 直接走 appBridge，见下）。
    property var bridge: null

    // 订阅添加成功（原写页面 statusMessage 并发成功通知，页面接线执行；
    // HCI H2 起带 url/name，见文件头信号说明）。
    signal subscriptionAddedRequested(string url, string name)
    // 浏览注册表（页面接线打开 HubRegistryDiscoveryDialog）。
    signal discoveryRequested()
    // 预览请求发出 / 预览结果到达（原置页面 repoManifestPreviewLoading
    // 真 / 假，页面接线执行；本组件内只维护 _error / _preview /
    // _directoryRepos 三项自身状态）。
    signal previewStartedRequested()
    signal previewFinishedRequested()

    // 目录行订阅状态机（HCI H1，见 ADR-425）：url → "subscribing" |
    // "subscribed" | "failed"；_dirSubErrors 存失败行展示文案；var 对象
    // 改写时整体克隆重赋（见 HubRegistryDiscoveryDialog 同款约定）。
    property var _dirSubStates: ({})
    property var _dirSubErrors: ({})

    function _dirSubState(url) {
        return (url && root._dirSubStates[url]) || ""
    }

    function _dirSubError(url) {
        return (url && root._dirSubErrors[url]) || ""
    }

    function _setDirSubState(url, state) {
        if (!url) return
        var m = JSON.parse(JSON.stringify(root._dirSubStates))
        if (state === "") delete m[url]
        else m[url] = state
        root._dirSubStates = m
    }

    function _setDirSubError(url, message) {
        if (!url) return
        var m = JSON.parse(JSON.stringify(root._dirSubErrors))
        if (message === "") delete m[url]
        else m[url] = message
        root._dirSubErrors = m
    }

    function _dirSubscribeButtonText(entry) {
        var label = (entry && (entry.label || entry.url)) || ""
        var s = root._dirSubState(entry && entry.url)
        if (s === "subscribing") return label + qsTr("（正在订阅…）")
        if (s === "subscribed") return label + qsTr("（已订阅）")
        return label
    }

    function _subscribeDirRepo(url) {
        if (!root.bridge || !url) return
        root._setDirSubError(url, "")
        root._setDirSubState(url, "subscribing")
        root.bridge.addRepo(url)
    }

    function _markDirSubscribed(url) {
        if (root._dirSubState(url) === "subscribing") {
            root._setDirSubState(url, "subscribed")
            root.subscriptionAddedRequested(url, root._dirRepoName(url))
        }
    }

    // 目录行展示名（HCI H2）：按 URL 在预览目录里找 label，找不到回 ""。
    function _dirRepoName(url) {
        for (var i = 0; i < root._directoryRepos.length; i++) {
            if ((root._directoryRepos[i].url || "") === url)
                return root._directoryRepos[i].label || ""
        }
        return ""
    }

    onOpened: {
        addRepoUrlField.text = ""
        root._error = ""
        root._preview = null
        root._directoryRepos = []
        root._dirSubStates = ({})
        root._dirSubErrors = ({})
        addRepoUrlField.forceActiveFocus()
    }
    onAccepted: {
        var u = addRepoUrlField.text.trim()
        if (u.length > 0 && root.bridge) {
            root._awaitingAdd = true
            root._awaitingUrl = u
            root.bridge.addRepo(u)
        }
    }

    // 添加失败（网络/校验）→ 弹窗内提示，不关闭
    // 目录直加反馈闭环（HCI H1，ADR-425）：reposChanged 含某目录 URL →
    // 该行已订阅并请页面发成功通知；reposLoadFailed → 正在订阅的目录行
    // 转失败（同时保留原 _error 弹窗内提示与重开）；物化失败 →
    // 对应行转失败；物化成功（registryFederatedEntriesLoaded 带该 URL
    // 的 _repo_url）→ 正在订阅的行转已订阅（并发刷新顶掉 reposChanged
    // 时的补位）。
    // 订阅 Connections 的 target 直接走 appBridge 上下文属性（与
    // RepoConfigDialog / SubscriptionsDialog 的惯例一致）。不要写
    // target: root.bridge：离屏真机验证（HCI H2）表明，经 bridge var
    // 属性间接指向的 Connections 收不到任何桥接信号（预览结果、
    // reposLoadFailed、reposChanged 均不到达），而直接指向 appBridge
    // 的同款 Connections 正常触发；bridge 属性只留给对话框自身的
    // addRepo / previewRepoManifest 调用。
    Connections {
        target: appBridge
        function onReposLoadFailed(message) {
            root._awaitingAdd = false
            root._awaitingUrl = ""
            root._error = message
            var urls = Object.keys(root._dirSubStates)
            for (var i = 0; i < urls.length; i++) {
                if (root._dirSubState(urls[i]) === "subscribing") {
                    root._setDirSubError(urls[i], message || qsTr("订阅失败"))
                    root._setDirSubState(urls[i], "failed")
                }
            }
            root.open()
        }
        function onReposChanged(repos) {
            for (var i = 0; i < (repos || []).length; i++)
                root._markDirSubscribed(repos[i].url || "")
            if (!root._awaitingAdd) return
            root._awaitingAdd = false
            var u = root._awaitingUrl
            root._awaitingUrl = ""
            root.subscriptionAddedRequested(u, "")
        }
        function onRepoMaterializeFailed(url, message) {
            var s = root._dirSubState(url)
            if (s !== "subscribing" && s !== "subscribed") return
            root._setDirSubError(
                url,
                qsTr("订阅失败：未能拉取到该源的文本，请检查网络后点「重试」"))
            root._setDirSubState(url, "failed")
        }
        function onRegistryFederatedEntriesLoaded(entries) {
            for (var i = 0; i < (entries || []).length; i++)
                root._markDirSubscribed(entries[i]._repo_url || "")
        }
        function onRepoManifestPreviewed(result) {
            root.previewFinishedRequested()
            if (result && result.error) {
                root._error = result.error
            } else {
                root._preview = result
                if (result && result.type === "directory" && result.repositories) {
                    root._directoryRepos = result.repositories
                    root._dirSubStates = ({})
                    root._dirSubErrors = ({})
                }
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
            objectName: "addRepoUrlField"
            Layout.fillWidth: true
            placeholderText: "https://example.com/ott-repo.json"
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Button {
                objectName: "previewRepoButton"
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

            // 目录 manifest：列出可添加的仓库引用（不自动订阅）。
            // 每行订阅状态机（H1）：点后行内转圈、不关对话框，成功变
            // 「已订阅」、失败行内恢复按钮 + 行下红字 + 「重试」。
            Repeater {
                model: root._directoryRepos
                delegate: ColumnLayout {
                    Layout.fillWidth: true
                    spacing: 2
                    property string repoUrl: modelData.url || ""
                    objectName: "directoryRepoRow"

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8

                        Button {
                            Layout.fillWidth: true
                            objectName: "directorySubscribeButton"
                            property string repoUrl: modelData.url || ""
                            text: root._dirSubscribeButtonText(modelData)
                            flat: true
                            enabled: root.bridge !== null
                                     && root._dirSubState(modelData.url) !== "subscribing"
                                     && root._dirSubState(modelData.url) !== "subscribed"
                            onClicked: root._subscribeDirRepo(modelData.url)
                        }

                        BusyIndicator {
                            Layout.preferredWidth: 20
                            Layout.preferredHeight: 20
                            running: root._dirSubState(modelData.url) === "subscribing"
                            visible: running
                        }
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: 8
                        visible: root._dirSubState(modelData.url) === "failed"

                        Text {
                            Layout.fillWidth: true
                            objectName: "directorySubscribeError"
                            property string repoUrl: modelData.url || ""
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.systemCriticalColor
                            wrapMode: Text.Wrap
                            text: root._dirSubError(modelData.url)
                        }

                        Button {
                            objectName: "directorySubscribeRetryButton"
                            property string repoUrl: modelData.url || ""
                            text: qsTr("重试")
                            flat: true
                            onClicked: root._subscribeDirRepo(modelData.url)
                        }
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
