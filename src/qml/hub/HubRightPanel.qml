// HubRightPanel.qml — 载文中心右侧面板子系统（Phase 4-part26）
// 从 TextLoadHubPage.qml 抽出：右侧 Frame 整体（标题行 HubHeaderBar +
// 分隔线 + 信息卡 TextInfoCard + 分片设置 SliceSettingsPanel +
// 达标设置 SliceCriteriaPanel + 底部撑满 + 操作区 HubActionBar）
// 整体迁入，行为逐字保留。页面只留实例、输入供给与信号接线，
// 不再持有右栏任何内联块与面板实例；右栏至此全部组件化。
//
// 输入（页面以绑定供给，组件内不读 TextSourceBehaviors、不调页面
//   函数、不直引桥接与对话框；能力位与选中状态由页面查 SrcBehav /
//   selectedItem 后以布尔值传入，与 part22/part23 的约定一致）：
//   title：展示标题（页面以 hubSelection.cardTitle() 供给，标题行与
//     信息卡同取此值，与原内联一致）；
//   infoTextId / infoCharCount / infoContent：信息卡三路（页面以
//     hubSelection.cardId() / cardCharCount() /
//     cardContent() 供给）；
//   infoVisible：信息卡可见性（页面按原内联条件供给：
//     supportsPreview 且 custom 靠自定义字数、其余靠是否选中）；
//   supportsEdit / hasSelected / selectedIsBundled：标题行编辑能力；
//   errorMessage / statusMessage / validationMessage / currentSource /
//     supportsRefresh / supportsProgress / currentSourceLoading /
//     canContinue / federatedContentLoading / readyForLoad：操作区输入
//     （与 part22 的 HubActionBar 输入一一对应，原样转发；
//     validationMessage 是 HCI H4 新增：分片达标校验文案，供操作区
//     派生「载入跟打」未就绪原因 loadHint）。
//
// 输出（页面原先直读的面板属性，面板迁入组件后 id 不再对外可见，
//   故以属性别名转发，绑定链仍为直接 QML 属性读取，不经 JS 库
//   函数指针——见 AGENTS.md「QML 绑定的依赖不能经由 .pragma
//   library 的函数指针读取」陷阱）：
//   sliceSize / startSlice / totalSlices / fullShuffleChecked：
//     SliceSettingsPanel 的分片设置（totalSlices 为只读别名）；
//   conditionChecked / keyStrokeMinValue / speedMinValue /
//     accuracyMinValue / passCountMinValue / onFailActionValue /
//     autoDecreaseEnabled / keyStrokeDecreaseValue /
//     speedDecreaseValue / accuracyDecreaseValue / advanceModeValue：
//     SliceCriteriaPanel 的达标设置（conditionChecked 与
//     advanceModeValue 本身已是面板内的别名，别名链再转一层）；
//   validationMessage：SliceCriteriaPanel 的只读校验文案（页面
//     readyForLoad 取反用，见下）。
//
// 分片开关的特殊处理（不用别名，见陷阱说明）：
//   sliceModeChecked 为组件自有属性（默认 true，与页面原默认值
//     一致），内层 SliceSettingsPanel 以原页面模式双向同步：
//     sliceModeChecked: root.sliceModeChecked，
//     onSliceModeCheckedChanged: root.sliceModeChecked = ...
//   页面侧只用 onSliceModeCheckedChanged 处理器把组件值镜像回
//   页面 root.sliceModeChecked，绝不能再写
//   sliceModeChecked: root.sliceModeChecked 绑定——内层复选框改值
//   时对别名/绑定属性的赋值会打断页面供给的绑定，组件值与页面值
//   此后分叉，HubLaunchHandler 读到的页面开关将是陈旧值。
//   页面 root.sliceModeChecked 除本镜像外无其他写入方，故镜像
//   不构成回路；readyForLoad 的 validationMessage 别名也不依赖
//   readyForLoad 输入，无绑定环。
//
// 信号（页面接线执行原内联 onClicked 本体，时序与守卫不变）：
//   renameRequested / deleteRequested：标题行编辑按钮（页面接线
//     打开对应文章管理对话框）；
//   refreshRequested / continueRequested / launchRequested：操作区
//     三按钮（页面接线：刷新按来源分派、继续走
//     continueLastProgress、载入走 hubLaunchHandler.launch()）。
// 布局约定：根 Frame 的 radius / hoverable / padding 与原内联
//   Frame 一致（6 / false / 12）；内层 ColumnLayout 的 spacing
//   取 10，与原右栏一致；页面侧实例以原内联 Frame 的 Layout.*
//   （fillWidth / fillHeight）与 visible（isListSource）承接
//   GridLayout 外层布局。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../typing"

Frame {
    id: root
    radius: 6
    hoverable: false
    padding: 12

    // ---- 展示输入 ----
    property string title: ""
    property var infoTextId: null
    property int infoCharCount: 0
    property string infoContent: ""
    property bool infoVisible: false
    // ---- 标题行能力输入 ----
    property bool supportsEdit: false
    property bool hasSelected: false
    property bool selectedIsBundled: false
    // ---- 操作区输入 ----
    property string errorMessage: ""
    property string statusMessage: ""
    property string currentSource: ""
    property bool supportsRefresh: false
    property bool supportsProgress: false
    property bool currentSourceLoading: false
    property bool canContinue: false
    property bool federatedContentLoading: false
    property bool readyForLoad: false

    // ---- 分片开关（自有属性，见文件头陷阱说明，不用别名）----
    property bool sliceModeChecked: true

    // ---- 面板属性转发（别名，见文件头）----
    property alias sliceSize: sliceSettingsPanel.sliceSize
    property alias startSlice: sliceSettingsPanel.startSlice
    readonly property alias totalSlices: sliceSettingsPanel.totalSlices
    property alias fullShuffleChecked: sliceSettingsPanel.fullShuffleChecked
    property alias conditionChecked: sliceCriteriaPanel.conditionChecked
    property alias keyStrokeMinValue: sliceCriteriaPanel.keyStrokeMinValue
    property alias speedMinValue: sliceCriteriaPanel.speedMinValue
    property alias accuracyMinValue: sliceCriteriaPanel.accuracyMinValue
    property alias passCountMinValue: sliceCriteriaPanel.passCountMinValue
    property alias onFailActionValue: sliceCriteriaPanel.onFailActionValue
    property alias autoDecreaseEnabled: sliceCriteriaPanel.autoDecreaseEnabled
    property alias keyStrokeDecreaseValue: sliceCriteriaPanel.keyStrokeDecreaseValue
    property alias speedDecreaseValue: sliceCriteriaPanel.speedDecreaseValue
    property alias accuracyDecreaseValue: sliceCriteriaPanel.accuracyDecreaseValue
    property alias advanceModeValue: sliceCriteriaPanel.advanceModeValue
    readonly property alias validationMessage: sliceCriteriaPanel.validationMessage

    // ---- 分发信号 ----
    signal renameRequested()
    signal deleteRequested()
    signal refreshRequested()
    signal continueRequested()
    signal launchRequested()
    // 状态文案复制（HCI H11，ADR-435，H-21）：HubActionBar 的
    // copyStatusRequested 原样转发，页面接线调 appBridge.copyToClipboard。
    signal copyStatusRequested(string text)

    ColumnLayout {
        anchors.fill: parent
        spacing: 10

        HubHeaderBar {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            title: root.title
            supportsEdit: root.supportsEdit
            hasSelected: root.hasSelected
            selectedIsBundled: root.selectedIsBundled
            onRenameRequested: root.renameRequested()
            onDeleteRequested: root.deleteRequested()
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        TextInfoCard {
            Layout.fillWidth: true
            title: root.title
            textId: root.infoTextId
            charCount: root.infoCharCount
            content: root.infoContent
            visible: root.infoVisible
        }

        SliceSettingsPanel {
            id: sliceSettingsPanel
            Layout.fillWidth: true
            contentLength: root.infoCharCount
            sliceSize: 100
            startSlice: 1
            sliceModeChecked: root.sliceModeChecked
            onSliceModeCheckedChanged: root.sliceModeChecked = sliceModeChecked
        }

        SliceCriteriaPanel {
            id: sliceCriteriaPanel
            Layout.fillWidth: true
            visible: root.sliceModeChecked
        }

        Item { Layout.fillHeight: true }

        HubActionBar {
            Layout.fillWidth: true
            errorMessage: root.errorMessage
            statusMessage: root.statusMessage
            validationMessage: root.validationMessage
            currentSource: root.currentSource
            supportsRefresh: root.supportsRefresh
            supportsProgress: root.supportsProgress
            currentSourceLoading: root.currentSourceLoading
            canContinue: root.canContinue
            federatedContentLoading: root.federatedContentLoading
            readyForLoad: root.readyForLoad
            onRefreshRequested: root.refreshRequested()
            onContinueRequested: root.continueRequested()
            onLaunchRequested: root.launchRequested()
            onCopyStatusRequested: function(text) { root.copyStatusRequested(text) }
        }
    }
}
