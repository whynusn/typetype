// HubRegistryDiscoveryDialog.qml — 联邦注册表发现页对话框（D1-part2，
// HCI H1 订阅反馈闭环，见 ADR-425）
// 客户端发现页只读展示：打开时经 bridge.refreshRegistryIndex() 拉取
// 注册表索引（ott_sdk.registry 校验 + 验签口径），列出 hub（名称 /
// 状态 / 描述 / 标签 / 背书数 / 背书人 / 无效背书提示 / manifest 地址），
// 不自动订阅任何东西。背书数与背书人只取验签通过的（D3-part1 后端已验，
// D3-part2 本页展示）；无效背书只显示计数、不列名单。
//
// 订阅反馈闭环（H1）：点「订阅」后对话框不再静默关闭，行内进入
// 「正在订阅…」（BusyIndicator + 按钮禁用防重复点）→ 后端确认
// （reposChanged 含该 URL，或物化成功时条目信号带该 URL 的
// _repo_url）→ 行内变「已订阅 ✓」（禁用态）并经
// subscriptionAddedRequested 信号请页面发 4 秒成功 toast；物化失败
// （repoMaterializeFailed）或订阅确认失败（reposLoadFailed）→ 行内
// 恢复「订阅」按钮 + 行下红字 + 「重试」按钮。订阅本身仍走既有
// bridge.addRepo（拉 manifest → 验该 hub 自己的签名 → TOFU → 用户
// 显式确认），与目录 manifest 直加按钮的语义相同。
//
// 只读保证：本组件不调用 removeRepo / setRepoEnabled / confirmRepoTrust
// 等任何写操作；suspended 的 hub 由后端 list_hubs 默认过滤，不到本页。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Dialog {
    id: root
    objectName: "discoveryDialog"
    title: qsTr("发现 Hub")
    modal: true
    standardButtons: Dialog.Close
    property var _hubs: []
    property string _registryName: ""
    property string _signatureStatus: ""
    property bool _loading: false
    property string _error: ""
    // 每行订阅状态机（manifest_url → "subscribing" | "subscribed" |
    // "failed"，缺键 = 未订阅）；_subErrors 存失败行展示文案。
    // var 对象原地改写不触发绑定，改写时整体克隆重赋。
    property var _subStates: ({})
    property var _subErrors: ({})

    // 桥接（页面以 bridge: appBridge 供给；拉取与订阅调用的接收方）。
    property var bridge: null

    // 订阅确认成功（页面接线发 4 秒成功 toast，见 ADR-425）。
    signal subscriptionAddedRequested(string url, string name)

    function _subState(url) {
        return (url && root._subStates[url]) || ""
    }

    function _subError(url) {
        return (url && root._subErrors[url]) || ""
    }

    function _setSubState(url, state) {
        if (!url) return
        var m = JSON.parse(JSON.stringify(root._subStates))
        if (state === "") delete m[url]
        else m[url] = state
        root._subStates = m
    }

    function _setSubError(url, message) {
        if (!url) return
        var m = JSON.parse(JSON.stringify(root._subErrors))
        if (message === "") delete m[url]
        else m[url] = message
        root._subErrors = m
    }

    function _hubName(url) {
        for (var i = 0; i < root._hubs.length; i++) {
            if (root._hubs[i].manifest_url === url)
                return root._hubs[i].name || root._hubs[i].repo_id || url
        }
        return url
    }

    function _subscribeButtonText(url) {
        var s = root._subState(url)
        if (s === "subscribing") return qsTr("正在订阅…")
        if (s === "subscribed") return qsTr("已订阅 ✓")
        return qsTr("订阅")
    }

    function _subscribeHub(url) {
        if (!root.bridge || !url) return
        root._setSubError(url, "")
        root._setSubState(url, "subscribing")
        root.bridge.addRepo(url)
    }

    function _markSubscribed(url) {
        if (root._subState(url) === "subscribing") {
            root._setSubState(url, "subscribed")
            root.subscriptionAddedRequested(url, root._hubName(url))
        }
    }

    function _signatureText() {
        if (root._signatureStatus === "signed-valid")
            return qsTr("注册表签名：已验证")
        if (root._signatureStatus === "signed-invalid")
            return qsTr("注册表签名：无效（内容不可信，仅作参考）")
        if (root._signatureStatus === "unsigned")
            return qsTr("注册表签名：未签名（仅作发现参考）")
        return qsTr("注册表签名：未知")
    }

    function _statusText(status) {
        if (status === "unmaintained")
            return qsTr("未维护")
        if (status === "suspended")
            return qsTr("已下架")
        return qsTr("正常")
    }

    onOpened: {
        root._hubs = []
        root._error = ""
        root._loading = true
        root._subStates = ({})
        root._subErrors = ({})
        if (root.bridge)
            root.bridge.refreshRegistryIndex(false)
        else
            root._loading = false
    }

    // 注册表索引到达 / 失败（HubAddRepoDialog 的 Connections 惯例）。
    // 订阅反馈闭环（H1）：reposChanged 含某 URL → 该行已订阅；
    // reposLoadFailed → 正在订阅的行转失败（对话框 modal，期间无其他
    // 订阅写操作能触发本信号，归属正在订阅的行是安全的）；物化失败
    // （repoMaterializeFailed）→ 对应行转失败；物化成功
    // （registryFederatedEntriesLoaded 带该 URL 的 _repo_url）→ 正在
    // 订阅的行转已订阅（refreshRepos 被并发刷新顶掉未发 reposChanged
    // 时的补位；空源无条目，仍以 reposChanged 为主路径）。
    Connections {
        target: root.bridge
        function onRegistryIndexLoaded(payload) {
            root._loading = false
            root._error = ""
            root._registryName = (payload && payload.name) || ""
            root._signatureStatus = (payload && payload.signature_status) || ""
            root._hubs = (payload && payload.hubs) || []
        }
        function onRegistryIndexFailed(message) {
            root._loading = false
            root._error = message || qsTr("注册表索引加载失败")
        }
        function onReposChanged(repos) {
            for (var i = 0; i < (repos || []).length; i++)
                root._markSubscribed(repos[i].url || "")
        }
        function onReposLoadFailed(message) {
            var urls = Object.keys(root._subStates)
            for (var i = 0; i < urls.length; i++) {
                if (root._subState(urls[i]) === "subscribing") {
                    root._setSubError(urls[i], message || qsTr("订阅失败"))
                    root._setSubState(urls[i], "failed")
                }
            }
        }
        function onRepoMaterializeFailed(url, message) {
            var s = root._subState(url)
            if (s !== "subscribing" && s !== "subscribed") return
            root._setSubError(
                url,
                qsTr("订阅失败：未能拉取到该源的文本，请检查网络后点「重试」"))
            root._setSubState(url, "failed")
        }
        // 注意：Bridge 转发的条目信号叫 registryFederatedEntriesLoaded
        //（adapter 的 entriesLoaded 只在后端侧），此处须用转发名。
        function onRegistryFederatedEntriesLoaded(entries) {
            for (var i = 0; i < (entries || []).length; i++)
                root._markSubscribed(entries[i]._repo_url || "")
        }
    }

    ColumnLayout {
        width: 460
        spacing: 8

        Text {
            Layout.fillWidth: true
            typography: Typography.Body
            color: Theme.currentTheme.colors.textColor
            wrapMode: Text.Wrap
            text: qsTr("注册表只做发现，不做信任：列入这里只表示有人推荐这个 Hub，订阅时仍要验该 Hub 自己的签名并由你确认。")
        }

        RowLayout {
            Layout.fillWidth: true
            spacing: 8

            Text {
                Layout.fillWidth: true
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                elide: Text.ElideRight
                text: root._registryName + " · " + root._signatureText()
                visible: root._registryName.length > 0
            }

            Button {
                text: qsTr("刷新")
                flat: true
                enabled: root.bridge !== null && !root._loading
                onClicked: {
                    root._loading = true
                    root._error = ""
                    root.bridge.refreshRegistryIndex(true)
                }
            }
        }

        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: qsTr("正在加载注册表…")
            visible: root._loading
        }

        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            text: root._error
            wrapMode: Text.Wrap
            visible: text.length > 0
        }

        Text {
            Layout.fillWidth: true
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: qsTr("注册表里暂无可展示的 Hub。")
            visible: !root._loading && root._error.length === 0 && root._hubs.length === 0
        }

        // 只读列表：每行订阅按钮只交 manifest_url 给既有订阅流程；
        // 订阅状态机（H1）：点「订阅」后行内转圈、不关对话框，成功变
        // 「已订阅 ✓」，失败行内恢复按钮 + 行下红字 + 「重试」。
        Repeater {
            model: root._hubs
            delegate: ColumnLayout {
                Layout.fillWidth: true
                spacing: 2
                property string hubUrl: modelData.manifest_url || ""
                objectName: "discoveryHubRow"

                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8

                    Text {
                        Layout.fillWidth: true
                        typography: Typography.Body
                        color: Theme.currentTheme.colors.textColor
                        elide: Text.ElideRight
                        text: modelData.name || modelData.repo_id
                    }

                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: root._statusText(modelData.status)
                    }

                    Text {
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        text: qsTr("背书 %1 个").arg(modelData.endorsements || 0)
                    }

                    BusyIndicator {
                        Layout.preferredWidth: 20
                        Layout.preferredHeight: 20
                        running: root._subState(modelData.manifest_url) === "subscribing"
                        visible: running
                    }

                    Button {
                        objectName: "discoverySubscribeButton"
                        property string hubUrl: modelData.manifest_url || ""
                        text: root._subscribeButtonText(modelData.manifest_url)
                        flat: true
                        enabled: root.bridge !== null
                                 && modelData.status !== "suspended"
                                 && root._subState(modelData.manifest_url) !== "subscribing"
                                 && root._subState(modelData.manifest_url) !== "subscribed"
                        onClicked: root._subscribeHub(modelData.manifest_url)
                    }
                }

                // 订阅失败行（H1）：红字 + 「重试」，不再把用户拽回
                // 「添加订阅」对话框；重试走同一 _subscribeHub。
                RowLayout {
                    Layout.fillWidth: true
                    spacing: 8
                    visible: root._subState(modelData.manifest_url) === "failed"

                    Text {
                        Layout.fillWidth: true
                        objectName: "discoverySubscribeError"
                        property string hubUrl: modelData.manifest_url || ""
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.systemCriticalColor
                        wrapMode: Text.Wrap
                        text: root._subError(modelData.manifest_url)
                    }

                    Button {
                        objectName: "discoverySubscribeRetryButton"
                        property string hubUrl: modelData.manifest_url || ""
                        text: qsTr("重试")
                        flat: true
                        onClicked: root._subscribeHub(modelData.manifest_url)
                    }
                }

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    elide: Text.ElideRight
                    text: modelData.description || ""
                    visible: (modelData.description || "").length > 0
                }

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    elide: Text.ElideRight
                    text: (modelData.tags || []).join(" · ")
                    visible: (modelData.tags || []).length > 0
                }

                // D3-part2：背书人明细（只列验签通过的背书人 repo_id）与无效提示。
                // 无效背书只有计数、没有名单——不给伪造者曝光位，也不让它抬高展示数。
                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    elide: Text.ElideRight
                    text: qsTr("由 %1 背书").arg((modelData.endorsed_by || []).join("、"))
                    visible: (modelData.endorsed_by || []).length > 0
                }

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.systemCriticalColor
                    wrapMode: Text.Wrap
                    text: qsTr("%1 条背书未通过验证，已忽略").arg(modelData.endorsements_invalid || 0)
                    visible: (modelData.endorsements_invalid || 0) > 0
                }

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    elide: Text.ElideRight
                    text: modelData.manifest_url || ""
                }
            }
        }
    }
}
