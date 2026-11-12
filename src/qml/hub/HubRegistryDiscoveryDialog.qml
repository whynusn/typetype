// HubRegistryDiscoveryDialog.qml — 联邦注册表发现页对话框（D1-part2）
// 客户端发现页只读展示：打开时经 bridge.refreshRegistryIndex() 拉取
// 注册表索引（ott_sdk.registry 校验 + 验签口径），列出 hub（名称 /
// 状态 / 描述 / 标签 / 背书数 / 背书人 / 无效背书提示 / manifest 地址），
// 不自动订阅任何东西。背书数与背书人只取验签通过的（D3-part1 后端已验，
// D3-part2 本页展示）；无效背书只显示计数、不列名单。
//
// 约定与 HubAddRepoDialog 一致：对话框自身的拉取与订阅调用走 bridge
// 属性（本职操作）；订阅只把 manifest_url 交给既有 bridge.addRepo，
// 仍走正常流程（拉 manifest → 验该 hub 自己的签名 → TOFU → 用户显
// 示确认），与目录 manifest 直加按钮的语义相同（不置 _awaitingAdd，
// 故不发订阅成功信号）。页面只做实例化与桥接供给，打开入口由
// HubAddRepoDialog 的「浏览注册表」按钮信号接线。
//
// 只读保证：本组件不调用 removeRepo / setRepoEnabled / confirmRepoTrust
// 等任何写操作；suspended 的 hub 由后端 list_hubs 默认过滤，不到本页。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

Dialog {
    id: root
    title: qsTr("发现 Hub")
    modal: true
    standardButtons: Dialog.Close
    property var _hubs: []
    property string _registryName: ""
    property string _signatureStatus: ""
    property bool _loading: false
    property string _error: ""

    // 桥接（页面以 bridge: appBridge 供给；拉取与订阅调用的接收方）。
    property var bridge: null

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
        if (root.bridge)
            root.bridge.refreshRegistryIndex(false)
        else
            root._loading = false
    }

    // 注册表索引到达 / 失败（HubAddRepoDialog 的 Connections 惯例）。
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

        // 只读列表：每行订阅按钮只交 manifest_url 给既有订阅流程。
        Repeater {
            model: root._hubs
            delegate: ColumnLayout {
                Layout.fillWidth: true
                spacing: 2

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

                    Button {
                        text: qsTr("订阅")
                        flat: true
                        enabled: root.bridge !== null && modelData.status !== "suspended"
                        onClicked: {
                            if (root.bridge)
                                root.bridge.addRepo(modelData.manifest_url)
                            root.close()
                        }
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
