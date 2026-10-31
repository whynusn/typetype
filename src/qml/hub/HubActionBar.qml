// HubActionBar.qml — 载文中心右栏操作区子系统（Phase 4-part22）
// 从 TextLoadHubPage.qml 抽出：右栏底部状态文案 + 操作按钮行（刷新 /
// 继续上次进度 / 联邦载文 Busy / 载入跟打）整体迁入，行为逐字保留。
// 页面只留实例、输入供给与信号接线，右栏不再有内联状态文案与按钮行。
//
// 输入（页面以绑定供给，能力布尔值由页面查 SrcBehav 后传入，组件内
// 不读 TextSourceBehaviors、不调页面函数、不直引桥接与启动器）：
//   errorMessage / statusMessage：状态文案两路（有错误时显示错误，
//     否则显示状态，与原内联 Text 的三元逻辑一致）；
//   currentSource：当前来源（仅用于刷新按钮的 repos 排除，与原
//     visible 条件一致：开源文库左栏自带刷新，右栏不再重复）；
//   supportsRefresh / supportsProgress：当前来源的能力位（页面从
//     SrcBehav.capabilities[currentSource] 转发）；
//   currentSourceLoading：当前来源加载中（页面以
//     hubLoadDispatcher.currentSourceLoading() 供给，刷新按钮的 enabled 取反）；
//   canContinue：可继续上次进度（页面以 hubLoadDispatcher.canContinue() 供给，
//     继续按钮的 visible 与 enabled 同取此值）；
//   federatedContentLoading：联邦条目载文进行中（Busy 的 running /
//     visible 与载入跟打按钮的高亮 / enabled 取反均取此值）；
//   readyForLoad：统一就绪表达（页面以 root.readyForLoad 供给，
//     载入跟打按钮的高亮与 enabled 同取 readyForLoad &&
//     !federatedContentLoading）。
//
// 信号（页面接线执行原内联 onClicked 本体，时序与守卫不变）：
//   refreshRequested：刷新（页面接线：无桥接直接返回；repos 走
//     refreshFederatedAll，其余走 hubLoadDispatcher.loadCurrentSource；原 visible 已
//     排除 repos，该分支在页面侧原样保留，仅作防卫）；
//   continueRequested：继续上次进度（页面接线调 hubSelection.continueLastProgress）；
//   launchRequested：载入跟打（页面接线调 hubLaunchHandler.launch()）。
// 间距约定：根 ColumnLayout 的 spacing 取 10，与原右栏 ColumnLayout
// 的 spacing 一致，状态文案与按钮行的间距与抽取前相同。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

ColumnLayout {
    id: root
    spacing: 10

    // 状态文案输入（页面以 root.errorMessage / root.statusMessage 供给）。
    property string errorMessage: ""
    property string statusMessage: ""
    // 当前来源与能力位（页面查 SrcBehav 后以布尔值供给）。
    property string currentSource: ""
    property bool supportsRefresh: false
    property bool supportsProgress: false
    // 加载 / 就绪状态（页面以函数结果或属性供给，组件内只读不算）。
    property bool currentSourceLoading: false
    property bool canContinue: false
    property bool federatedContentLoading: false
    property bool readyForLoad: false

    // 操作分发（页面接线执行原内联 onClicked 本体）。
    signal refreshRequested()
    signal continueRequested()
    signal launchRequested()

    Text {
        Layout.fillWidth: true
        Layout.preferredHeight: 24
        typography: Typography.Caption
        color: root.errorMessage.length > 0 ? Theme.currentTheme.colors.systemCriticalColor : Theme.currentTheme.colors.textSecondaryColor
        text: root.errorMessage.length > 0 ? root.errorMessage : root.statusMessage
        elide: Text.ElideRight
        visible: text.length > 0
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.preferredHeight: 36
        spacing: 8

        Item { Layout.fillWidth: true }

        Button {
            Layout.preferredHeight: 34
            text: qsTr("刷新")
            // 开源文库左栏自带「刷新全部」与源级刷新，右栏不再重复。
            visible: root.supportsRefresh && root.currentSource !== "repos"
            enabled: !root.currentSourceLoading
            onClicked: root.refreshRequested()
        }

        Button {
            Layout.preferredHeight: 34
            text: qsTr("继续上次进度")
            visible: root.supportsProgress && root.canContinue
            enabled: root.canContinue
            onClicked: root.continueRequested()
        }

        BusyIndicator {
            Layout.preferredWidth: 18
            Layout.preferredHeight: 18
            running: root.federatedContentLoading
            visible: running
        }

        Button {
            Layout.preferredHeight: 34
            text: qsTr("载入跟打")
            highlighted: root.readyForLoad && !root.federatedContentLoading
            enabled: root.readyForLoad && !root.federatedContentLoading
            onClicked: root.launchRequested()
        }
    }
}
