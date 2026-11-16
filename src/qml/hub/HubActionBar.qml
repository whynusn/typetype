// HubActionBar.qml — 载文中心右栏操作区子系统（Phase 4-part22）
// 从 TextLoadHubPage.qml 抽出：右栏底部状态文案 + 操作按钮行（刷新 /
// 继续上次进度 / 联邦载文 Busy / 载入跟打）整体迁入，行为逐字保留。
// 页面只留实例、输入供给与信号接线，右栏不再有内联状态文案与按钮行。
//
// 输入（页面以绑定供给，能力布尔值由页面查 SrcBehav 后传入，组件内
// 不读 TextSourceBehaviors、不调页面函数、不直引桥接与启动器）：
//   errorMessage / statusMessage：状态文案两路（有错误时显示错误，
//     否则显示状态，与原内联 Text 的三元逻辑一致）；
//   validationMessage：分片达标校验文案（页面经 HubRightPanel 别名
//     从 SliceCriteriaPanel 透传；非空即校验不通过，是 readyForLoad
//     为假的原因之一，见下 loadHint）；
//   currentSource：当前来源（仅用于刷新按钮的 repos 排除，与原
//     visible 条件一致：开源文库左栏自带刷新，右栏不再重复；
//     以及 loadHint 在 custom 来源时换一句“输入框”说法）；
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
// 未就绪原因文案 loadHint（HCI H4，S-04 判定表，组件内由上述输入
//   直接派生，不读页面函数）：按钮灰掉时状态文案区显示它，优先级为
//   错误 > 原因 > 状态——错误仍最优先；成功状态（如「已订阅 X」）
//   另有 toast 承载（H1/H2），故未就绪时原因优先于状态，否则订阅
//   完刚好没选中的旅程里按钮灰着却无原因，H-04 等于没修。
//   判定：联邦载文进行中 →「正在载入文本，请稍候…」；校验不通过 →
//   校验文案本身；来源加载中 →「正在加载条目，请稍候」；其余未就绪
//   即未选中（custom 来源是自定义文本为空）→ 按来源一句人话；
//   就绪时为空。HCI H11（ADR-435，H-21）：状态文案从单行截断改为
//   最多 2 行（wrap + maximumLineCount），超长时悬停提示看全文，
//   错误文案旁加「复制」按钮（调页面 appBridge.copyToClipboard，
//   见 copyStatusRequested 信号链）。
//
// 联邦载文等待计时（HCI H11，ADR-435，H-20）：Busy 旁加「已等 N 秒」
//   文案——45 秒超时前用户知道在等什么。计时只在 federatedContentLoading
//   为真时走（1 秒 Timer），结束即清零归位，不留陈旧秒数。
//
// 「载入跟打」按钮的悬停说明（HCI H4，S-04）：禁用态的按钮收不到
//   hover（Qt：禁用控件不产 hover 事件），故 tooltip 不挂在按钮上，
//   改由覆盖在按钮上的 MouseArea 提供（仅按钮禁用时可见，启用时
//   隐藏，按钮正常收点击）；文案即 loadHint，与状态文案区同一句话。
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
    objectName: "hubActionBar"
    spacing: 10

    // 状态文案输入（页面以 root.errorMessage / root.statusMessage 供给）。
    property string errorMessage: ""
    property string statusMessage: ""
    // 分片达标校验文案（页面经 HubRightPanel 别名从 SliceCriteriaPanel
    // 透传；非空即校验不通过，见下 loadHint）。
    property string validationMessage: ""
    // 未就绪原因文案（HCI H4，S-04 判定表）：联邦载文进行中 → 载入中；
    // 校验不通过 → 校验文案本身；来源加载中 → 加载中；其余未就绪即
    // 未选中（custom 来源是自定义文本为空）；就绪时为空。注意派生关系：
    // !readyForLoad 且三路进行态/校验皆无时必为 !canLoad()，故最后一支
    // 用 !readyForLoad 兜底即可，无需再传 canLoad。
    readonly property string loadHint: root.federatedContentLoading
            ? qsTr("正在载入文本，请稍候…")
            : root.validationMessage.length > 0
            ? root.validationMessage
            : root.currentSourceLoading
            ? qsTr("正在加载条目，请稍候")
            : !root.readyForLoad
            ? (root.currentSource === "custom"
                ? qsTr("先在左侧输入框里输入或粘贴文本，再点「载入跟打」。")
                : qsTr("先在左侧列表里点一条文本，再点「载入跟打」。"))
            : ""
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
    // 状态文案复制（HCI H11，H-21）：组件不直引桥接，页面接线调
    // appBridge.copyToClipboard(text)；链路见 HubRightPanel /
    // HubMainLayout 的同名信号转发。
    signal copyStatusRequested(string text)

    // 联邦载文等待秒数（HCI H11，H-20）：只在载入进行中累计。
    property int _federatedWaitSeconds: 0
    Timer {
        id: federatedWaitTimer
        interval: 1000
        repeat: true
        running: root.federatedContentLoading
        onTriggered: root._federatedWaitSeconds += 1
    }
    onFederatedContentLoadingChanged: {
        if (!root.federatedContentLoading) root._federatedWaitSeconds = 0
    }

    // HCI H11（ADR-435，H-21）：状态文案区——单行截断改最多 2 行
    //（wrap + maximumLineCount，固定高 24 px 随之取消）；超长截断时
    //悬停提示看全文（Text.truncated 判定，只在被截断时弹）；错误文案
    //旁加「复制」按钮（只在有错误时出现，平时不占位）。
    RowLayout {
        Layout.fillWidth: true
        spacing: 8
        visible: statusText.text.length > 0

        Text {
            id: statusText
            objectName: "actionBarStatusText"
            Layout.fillWidth: true
            typography: Typography.Caption
            color: root.errorMessage.length > 0 ? Theme.currentTheme.colors.systemCriticalColor : Theme.currentTheme.colors.textSecondaryColor
            // HCI H4：错误 > 未就绪原因 > 状态。按钮灰掉时这里永远有一句
            // 人话（loadHint），不再留空白；成功状态另有 toast 承载。
            text: root.errorMessage.length > 0 ? root.errorMessage : root.loadHint.length > 0 ? root.loadHint : root.statusMessage
            wrapMode: Text.Wrap
            maximumLineCount: 2
            elide: Text.ElideRight
            // ToolTip 挂在行 MouseArea 下会吞点击（AGENTS.md 陷阱）——
            // 这里挂在 Text 本身，可见条件走 HoverHandler（只跟鼠标
            // 移动），与组头标题提示同款。
            HoverHandler { id: statusHover }
            ToolTip {
                text: statusText.text
                visible: statusHover.hovered && statusText.truncated
            }
        }

        ToolButton {
            objectName: "actionBarCopyStatusButton"
            icon.name: "ic_fluent_copy_20_regular"
            flat: true
            visible: root.errorMessage.length > 0
            onClicked: root.copyStatusRequested(statusText.text)
            ToolTip { text: qsTr("复制"); visible: parent.hovered }
        }
    }

    // HCI H10（ADR-434）：双击载入是隐藏手势（H-12），条目行悬停
    // 有提示；选中后这里再补一句，键盘用户（H9 的 Enter 二次载入）
    // 与鼠标用户都能在载入前看到。只在开源文库已选中时出现，其余
    // 来源不占这行。
    Text {
        objectName: "actionBarDoubleClickHint"
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
        text: qsTr("双击条目可直接载入")
        visible: root.readyForLoad && root.currentSource === "repos"
    }

    RowLayout {
        Layout.fillWidth: true
        Layout.preferredHeight: 36
        spacing: 8

        Item { Layout.fillWidth: true }

        Button {
            Layout.preferredHeight: 34
            text: qsTr("刷新")
            // 开源文库左栏自带「刷新全部源」与源级刷新，右栏不再重复。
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

        // HCI H11（ADR-435，H-20）：联邦载文进行中，Busy 旁报已等秒数
        //（45 秒超时前用户知道在等什么）；平时隐藏，不占位。
        Text {
            objectName: "federatedWaitText"
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: qsTr("已等 %1 秒").arg(root._federatedWaitSeconds)
            visible: root.federatedContentLoading
        }

        Item {
            Layout.preferredWidth: loadButton.implicitWidth
            Layout.preferredHeight: 34

            Button {
                id: loadButton
                objectName: "actionBarLoadButton"
                anchors.fill: parent
                text: qsTr("载入跟打")
                highlighted: root.readyForLoad && !root.federatedContentLoading
                enabled: root.readyForLoad && !root.federatedContentLoading
                onClicked: root.launchRequested()
            }

            // HCI H4：禁用态的按钮收不到 hover，悬停说明改由覆盖层提供。
            // 仅按钮禁用时可见（此时 loadHint 非空，见上），启用时隐藏。
            MouseArea {
                objectName: "loadButtonHoverArea"
                anchors.fill: parent
                visible: !loadButton.enabled
                hoverEnabled: true
                ToolTip {
                    objectName: "loadButtonToolTip"
                    text: root.loadHint
                    visible: parent.containsMouse
                }
            }
        }
    }
}
