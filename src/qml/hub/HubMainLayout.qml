// HubMainLayout.qml — 载文中心主布局子系统（Phase 4-part42）
// 从 TextLoadHubPage.qml 抽出：页面最后的内联 ColumnLayout 整体迁入，
// 此后页面不再持有任何布局本体，只做组件实例化、输入供给与信号接线。
// 布局本体逐字保留：顶部来源切换（HubSourceSwitcher）+ 主体 GridLayout
// （左栏 HubSourceStack / 右栏 HubRightPanel）的顺序、断点、尺寸与
// 边距均与原内联一致；GridLayout 高度兜底仍用页面可视高度减 180。
// 根为 Item、内层 ColumnLayout 撑满父项（与 TypingMainLayout 同构）：
// 独立冒烟加载时根项不读 null 父项的 width，页面侧以 Layout.fillWidth
// 承接 FluentPage 内容区 ColumnLayout 的宽度、隐式高度承接内容高度。
//
// 输入（页面以绑定供给，组件内不读页面属性、不调页面函数、不直引
//   桥接与对话框，能力位与选中状态由页面查 SrcBehav / selectedItem
//   后以布尔值传入，与 HubRightPanel / HubSourceStack 的约定一致）：
//   bridge：appBridge（仅转给 HubSourceStack 作 loading / 刷新动画
//     状态的只读读取，刷新调用仍是页面信号接线里的桥接调用）；
//   currentSourceIndex / currentSource：来源切换状态（前者驱动切换
//     与 StackLayout，后者驱动各面板 loading 守卫与右栏能力位）；
//   localItems / trainerItems / federatedEntries / selectedItem /
//     federatedSourceStatuses：三列表与联邦状态（原页面属性直传）；
//   localListError / trainerListError / reposEntriesError：三列表
//     错误文案（原页面属性直传，喂给对应面板 errorText）；
//   pageHeight：页面可视高度（GridLayout 高度兜底用原内联的
//     root.height - 180，页面以 root.height 供给）；
//   wideMode / isListSource：响应式断点与右栏可见性（原页面只读属性）；
//   panelTitle / panelInfoTextId / panelInfoCharCount / panelInfoContent /
//     panelInfoVisible / panelSupportsEdit / panelHasSelected /
//     panelSelectedIsBundled：右栏标题行与信息卡输入（页面以
//     itemDisplay* 函数与 SrcBehav 能力位供给，与 part26 一致）；
//   panelErrorMessage / panelStatusMessage / panelSupportsRefresh /
//     panelSupportsProgress / panelCurrentSourceLoading / panelCanContinue /
//     panelFederatedContentLoading / panelReadyForLoad：右栏操作区输入
//     （与 part22 的 HubActionBar 输入一一对应，原样转发）。
//
// 输出（页面原先直引的布局内对象，id 不再对外可见，
//   故以属性别名转发，绑定链仍为直接 QML 属性读取，不经 JS 库
//   函数指针——见 AGENTS.md「QML 绑定的依赖不能经由 .pragma
//   library 的函数指针读取」陷阱）：
//   sourceKeys（只读）：六来源键的唯一定义（HubSourceSwitcher 转发）；
//     页面 currentSourceIndex 仍由此派生，定义只此一份；
//   hubSourceStack / hubRightPanel：页面其余接线（选择与展示、启动
//     编排、偏好加载、就绪判定、联邦接线、恢复对话框）仍以原名直引，
//     页面以同名别名承接，接线代码逐字不变；左栏自定义面板的只读
//     转发属性与即时源错误写入方法经别名链同样可达。
//
// 信号（页面接线执行原内联处理器体，时序与守卫不变；组件内不直调
//   桥接方法、不直引对话框与导航）：
//   sourceSelected(string key)：切源（页面接线写 root.currentSource）；
//   localItemClicked / localRefreshRequested / importRequested /
//     reposEntryClicked / reposEntryActivated / reposRefreshRequested /
//     reposRefreshSourceRequested / reposAddRepoRequested /
//     reposSubscriptionsRequested / reposDiscoveryRequested /
//     reposSourceInfoRequested /
//     reposManageRepoRequested / trainerItemClicked / trainerRefreshRequested /
//     wenlaiLoadRequested / aiLoadRequested：左栏十六路分发（与 part25
//     的 HubSourceStack 信号一一对应，原样转发）；
//   sliceModeCheckedMirrored(bool checked)：右栏分片开关镜像——
//     分片开关仍是 HubRightPanel 自有属性（不用别名，见其文件头陷阱
//     说明），内层复选框改值时组件以信号把新值送回页面镜像，页面
//     绝不写 sliceModeChecked 绑定，否则绑定会被内层赋值打断；
//   renameRequested / deleteRequested / refreshRequested /
//     continueRequested / launchRequested：右栏五路分发（与 part26 的
//     HubRightPanel 信号一一对应，原样转发）。
import QtQuick 2.15
import QtQuick.Layouts 1.15

Item {
    id: hubLayout
    implicitWidth: mainColumn.implicitWidth
    implicitHeight: mainColumn.implicitHeight

    // ---- 共享与左栏输入 ----
    property var bridge: null
    property int currentSourceIndex: 0
    property string currentSource: "local"
    property var localItems: []
    property var trainerItems: []
    property var federatedEntries: []
    property var selectedItem: null
    property var federatedSourceStatuses: ({})
    property string localListError: ""
    property string trainerListError: ""
    property string reposEntriesError: ""
    property real pageHeight: 0
    property bool wideMode: false
    property bool isListSource: false

    // ---- 右栏输入 ----
    property string panelTitle: ""
    property var panelInfoTextId: null
    property int panelInfoCharCount: 0
    property string panelInfoContent: ""
    property bool panelInfoVisible: false
    property bool panelSupportsEdit: false
    property bool panelHasSelected: false
    property bool panelSelectedIsBundled: false
    property string panelErrorMessage: ""
    property string panelStatusMessage: ""
    property bool panelSupportsRefresh: false
    property bool panelSupportsProgress: false
    property bool panelCurrentSourceLoading: false
    property bool panelCanContinue: false
    property bool panelFederatedContentLoading: false
    property bool panelReadyForLoad: false

    // ---- 布局内对象转发（别名）----
    readonly property alias sourceKeys: sourceSwitcher.sourceKeys
    property alias hubSourceStack: sourceStack
    property alias hubRightPanel: rightPanel

    // ADR-457（R4 第三遍，H7）：把键盘焦点交给顶部切换器的当前 tab
    // 项——页面激活时的焦点锚点（HubActivationHandler.focusSwitcherRequested
    // 经页面接线调本函数；调用方以 Qt.callLater 递延一帧，页面刚激活时
    // 切换器可能还没完成布局/启用，TypingActivationHandler 同款）。
    function focusCurrentSourceItem() {
        sourceSwitcher.focusCurrentItem()
    }

    // ---- 分发信号 ----
    signal sourceSelected(string key)
    signal localItemClicked(int originalIndex)
    signal localRefreshRequested()
    signal importRequested()
    signal reposEntryClicked(var entry)
    signal reposEntryActivated(var entry)
    signal reposRefreshRequested()
    signal reposRefreshSourceRequested(string authority)
    signal reposAddRepoRequested()
    signal reposSubscriptionsRequested()
    signal reposDiscoveryRequested()  // 空态「浏览注册表」直达发现页（HCI H6）
    signal reposSourceInfoRequested(string authority)
    signal reposManageRepoRequested(string repoId, string url)
    signal trainerItemClicked(int originalIndex)
    signal trainerRefreshRequested()
    signal wenlaiLoadRequested()
    signal aiLoadRequested()
    signal sliceModeCheckedMirrored(bool checked)
    signal renameRequested()
    signal deleteRequested()
    signal refreshRequested()
    signal continueRequested()
    signal launchRequested()
    // 状态文案复制（HCI H11，ADR-435，H-21）：右栏信号原样转发。
    signal copyStatusRequested(string text)

    ColumnLayout {
        id: mainColumn
        anchors.fill: parent
        spacing: 16

        // ---- 顶部来源切换（见 HubSourceSwitcher.qml，Phase 4-part30）----
        // ADR-816：六来源条隐式宽约 589px，裸放会把整页内容撑宽到
        // 视口外（窄窗时末项「自定义」被裁且够不着）；包一层横向
        // Flickable（与 ADR-466 指标条同款），宽窗条宽小于视口时
        // 逐像素不变，窄窗条内横向滚动、当前项跟随滚回视口。
        Flickable {
            id: sourceSwitcherFlickable
            objectName: "hubSourceSwitcherFlickable"
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            Layout.preferredHeight: sourceSwitcher.implicitHeight
            contentWidth: sourceSwitcher.implicitWidth
            contentHeight: sourceSwitcher.implicitHeight
            flickableDirection: Flickable.HorizontalFlick
            clip: true

            // 把当前来源项完整滚进视口：已在视口内不动；左右出界贴边；
            // 两端钳制在 [0, contentWidth - width]（ADR-467 同款口径）。
            function ensureCurrentVisible() {
                var idx = sourceSwitcher.currentIndex
                if (typeof idx !== "number" || !Number.isFinite(idx)
                        || Math.trunc(idx) !== idx || idx < 0
                        || !Number.isFinite(width)
                        || !Number.isFinite(contentWidth)
                        || width <= 0 || contentWidth <= width)
                    return
                var item = sourceSwitcher.itemAt(idx)
                if (!item || item.width <= 0)
                    return
                var maxX = Math.max(0, contentWidth - width)
                if (item.x < contentX)
                    contentX = Math.max(0, item.x)
                else if (item.x + item.width > contentX + width)
                    contentX = Math.min(maxX, item.x + item.width - width)
            }

            HubSourceSwitcher {
                id: sourceSwitcher
                currentIndex: hubLayout.currentSourceIndex
                onSourceSelected: function(key) { hubLayout.sourceSelected(key) }
                // 方向键/Home/End 切项时 currentIndex 随焦点走（ADR-792），
                // 跟随滚动保证键盘走到的项始终在视口内。
                onCurrentIndexChanged: sourceSwitcherFlickable.ensureCurrentVisible()
            }
        }

        // ---- 主体 ----
        GridLayout {
            Layout.fillWidth: true
            /* FluentPage 内容区高度由内容驱动（Flickable），fillHeight 无效；
               用页面可视高度兜底让左右栏撑满首屏，大窗不再出现底部死空间 */
            Layout.preferredHeight: Math.max(implicitHeight, hubLayout.pageHeight - 180)
            columnSpacing: 12
            rowSpacing: 12
            columns: hubLayout.wideMode ? 2 : 1

            // ---- 左侧来源栈（见 HubSourceStack.qml，Phase 4-part25）----
            HubSourceStack {
                id: sourceStack
                Layout.fillWidth: !hubLayout.wideMode || !hubLayout.isListSource
                Layout.preferredWidth: hubLayout.wideMode ? Math.max(300, parent.width * 0.38) : parent.width
                Layout.maximumWidth: hubLayout.isListSource && hubLayout.wideMode ? 480 : parent.width
                Layout.fillHeight: true
                bridge: hubLayout.bridge
                currentSourceIndex: hubLayout.currentSourceIndex
                currentSource: hubLayout.currentSource
                localItems: hubLayout.localItems
                trainerItems: hubLayout.trainerItems
                federatedEntries: hubLayout.federatedEntries
                selectedItem: hubLayout.selectedItem
                federatedSourceStatuses: hubLayout.federatedSourceStatuses
                localListError: hubLayout.localListError
                trainerListError: hubLayout.trainerListError
                reposEntriesError: hubLayout.reposEntriesError
                onLocalItemClicked: function(originalIndex) { hubLayout.localItemClicked(originalIndex) }
                onLocalRefreshRequested: hubLayout.localRefreshRequested()
                onImportRequested: hubLayout.importRequested()
                onReposEntryClicked: function(entry) { hubLayout.reposEntryClicked(entry) }
                onReposEntryActivated: function(entry) { hubLayout.reposEntryActivated(entry) }
                onReposRefreshRequested: hubLayout.reposRefreshRequested()
                onReposRefreshSourceRequested: function(authority) { hubLayout.reposRefreshSourceRequested(authority) }
                onReposAddRepoRequested: hubLayout.reposAddRepoRequested()
                onReposSubscriptionsRequested: hubLayout.reposSubscriptionsRequested()
                onReposDiscoveryRequested: hubLayout.reposDiscoveryRequested()
                onReposSourceInfoRequested: function(authority) { hubLayout.reposSourceInfoRequested(authority) }
                onReposManageRepoRequested: function(repoId, url) { hubLayout.reposManageRepoRequested(repoId, url) }
                onTrainerItemClicked: function(originalIndex) { hubLayout.trainerItemClicked(originalIndex) }
                onTrainerRefreshRequested: hubLayout.trainerRefreshRequested()
                onWenlaiLoadRequested: hubLayout.wenlaiLoadRequested()
                onAiLoadRequested: hubLayout.aiLoadRequested()
            }

            // ---- 右侧预览与设置（见 HubRightPanel.qml，Phase 4-part26）----
            HubRightPanel {
                id: rightPanel
                Layout.fillWidth: true
                Layout.fillHeight: true
                visible: hubLayout.isListSource
                title: hubLayout.panelTitle
                infoTextId: hubLayout.panelInfoTextId
                infoCharCount: hubLayout.panelInfoCharCount
                infoContent: hubLayout.panelInfoContent
                infoVisible: hubLayout.panelInfoVisible
                supportsEdit: hubLayout.panelSupportsEdit
                hasSelected: hubLayout.panelHasSelected
                selectedIsBundled: hubLayout.panelSelectedIsBundled
                errorMessage: hubLayout.panelErrorMessage
                statusMessage: hubLayout.panelStatusMessage
                currentSource: hubLayout.currentSource
                supportsRefresh: hubLayout.panelSupportsRefresh
                supportsProgress: hubLayout.panelSupportsProgress
                currentSourceLoading: hubLayout.panelCurrentSourceLoading
                canContinue: hubLayout.panelCanContinue
                federatedContentLoading: hubLayout.panelFederatedContentLoading
                readyForLoad: hubLayout.panelReadyForLoad
                onSliceModeCheckedChanged: hubLayout.sliceModeCheckedMirrored(rightPanel.sliceModeChecked)
                onRenameRequested: hubLayout.renameRequested()
                onDeleteRequested: hubLayout.deleteRequested()
                onRefreshRequested: hubLayout.refreshRequested()
                onContinueRequested: hubLayout.continueRequested()
                onLaunchRequested: hubLayout.launchRequested()
                onCopyStatusRequested: function(text) { hubLayout.copyStatusRequested(text) }
            }
        }
    }
}
