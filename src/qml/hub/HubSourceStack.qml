// HubSourceStack.qml — 载文中心左栏来源栈子系统（Phase 4-part25）
// 从 TextLoadHubPage.qml 抽出：左侧 StackLayout 六面板（本地文库 /
// 开源文库 / 练单器 / 晴发文 / AI 推荐 / 自定义）整体迁入，行为逐字保留。
// 页面只留实例、输入供给与信号接线，不再持有任何左栏面板实例。
//
// 输入（页面以绑定供给，组件内不读页面函数、不调桥接方法）：
//   bridge：appBridge（仅作 loading / 刷新动画状态的只读读取，
//     全部带 null 守卫；刷新调用仍是页面信号接线里的桥接调用）；
//   currentSourceIndex / currentSource：来源切换状态（前者驱动
//     StackLayout currentIndex，后者驱动各面板 loading 守卫）；
//   localItems / trainerItems / federatedEntries / selectedItem /
//     federatedSourceStatuses：三列表与联邦状态（原页面属性直传）；
//   localListError / trainerListError / reposEntriesError：三列表
//     错误文案（原页面属性直传，喂给对应面板 errorText）。
//
// 自定义面板转发（页面原先直读 textLoadPanel 的属性，面板迁入组件后
//   id 不再对外可见，故以只读属性转发，绑定链仍为直接 QML 属性读取，
//   不经 JS 库函数指针——见 AGENTS.md「QML 绑定的依赖不能经由
//   .pragma library 的函数指针读取」陷阱）：
//   customContentText / customContentLength：自定义文本与字数；
//   customSelectedSourceKey / customSelectedSourceLabel：自定义来源
//     key 与 label（原值直传，|| 回退仍在页面接线处，与原内联一致）。
//
// 即时源错误写入（晴发文 / AI 面板 errorText 原先由页面两处直接赋值：
//   本面板主操作清错、联邦接线写错；面板迁入组件后这两处都不能再直写
//   面板 id，故以方法转发，仍是直接赋值语义，不走绑定，避免清错赋值
//   冲掉绑定）：
//   setWenlaiError(message) / setAiError(message)：联邦接线写错入口；
//     本面板主操作清错仍在组件内（先清错再发信号，顺序与原内联一致）。
//
// 信号（页面接线执行原内联处理器体，时序与守卫不变；本地 / 练单器
//   的清错 + 桥接加载、开源文库的选中 / 载入、晴发文 / AI 的导航 +
//   桥接载文调用均留在页面接线里，组件只转发）：
//   localItemClicked(originalIndex) / localRefreshRequested() /
//     importRequested()（本地文库导入按钮：页面接线导航到上传页）；
//   reposEntryClicked(entry) / reposEntryActivated(entry) /
//     reposRefreshRequested() / reposRefreshSourceRequested(authority) /
//     reposAddRepoRequested() / reposSubscriptionsRequested() /
//     reposDiscoveryRequested() / reposSourceInfoRequested(authority) /
//     reposManageRepoRequested(repoId, url)；
//   trainerItemClicked(originalIndex) / trainerRefreshRequested()；
//   wenlaiLoadRequested() / aiLoadRequested()。
// 布局约定：根即 StackLayout，页面侧实例以原内联 StackLayout 的
// Layout.*（fillWidth / preferredWidth / maximumWidth / fillHeight）
// 承接 GridLayout 内的外层布局。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../typing"
import "../components"

StackLayout {
    id: root
    currentIndex: root.currentSourceIndex

    // ---- 输入 ----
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

    // ---- 自定义面板转发（只读，直接属性绑定） ----
    readonly property string customContentText: textLoadPanel.contentText
    readonly property int customContentLength: textLoadPanel.contentLength
    readonly property string customSelectedSourceKey: textLoadPanel.selectedSourceKey
    readonly property string customSelectedSourceLabel: textLoadPanel.selectedSourceLabel

    // ---- 分发信号 ----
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

    // ---- 即时源错误写入（直接赋值，不走绑定） ----
    function setWenlaiError(message) {
        if (typeof message !== "string") message = ""
        wenlaiPanel.errorText = message
    }

    function setAiError(message) {
        if (typeof message !== "string") message = ""
        aiPanel.errorText = message
    }

    // index 0: local — 本地文库
    TextSourceListPanel {
        id: localPanel
        title: qsTr("文章")
        icon: "ic_fluent_library_20_regular"
        sourceItems: root.localItems
        loading: root.currentSource === "local" && (root.bridge ? root.bridge.localArticleLoading : false) === true
        emptyText: qsTr("暂无本地文章")
        errorText: root.localListError
        onItemClicked: function(originalIndex) { root.localItemClicked(originalIndex) }
        onRefreshRequested: root.localRefreshRequested()

        ToolButton {
            Layout.preferredWidth: 28
            Layout.preferredHeight: 28
            icon.name: "ic_fluent_add_20_regular"
            flat: true
            onClicked: root.importRequested()
            Accessible.name: qsTr("导入文本")
            ToolTip { id: importTip; text: qsTr("导入文本"); delay: 600; visible: (parent.hovered || parent.activeFocus || importTip.hovered) && !parent.pressed }
        }
    }

    // index 1: repos — 开源文库（按源/规则细分分组浏览）
    RepoEntriesPanel {
        entries: root.federatedEntries
        loading: root.currentSource === "repos" && (root.bridge ? root.bridge.federatedEntriesLoading : false) === true
        errorText: root.reposEntriesError
        selectedEntry: root.selectedItem
        // 源组头刷新动画：源级刷新不置列表级 loading，只驱动对应源组；
        // refreshingSources 为并发集合（多源同时刷新各播各的动画）
        refreshingSource: typeof (root.bridge ? root.bridge.refreshingFederatedSource : "") === "string" ? (root.bridge ? root.bridge.refreshingFederatedSource : "") : ""
        refreshingSources: (Array.isArray(root.bridge ? root.bridge.refreshingFederatedSources : []) || Object.prototype.toString.call(root.bridge ? root.bridge.refreshingFederatedSources : []) === "[object V4Sequence]") ? (root.bridge ? root.bridge.refreshingFederatedSources : []).slice(0, 10000) : []
        sourceStatuses: root.federatedSourceStatuses
        onEntryClicked: function(entry) { root.reposEntryClicked(entry) }
        // 双击 = 选中 + 载入跟打（与右栏「载入跟打」同一路径与前置校验）
        onEntryActivated: function(entry) { root.reposEntryActivated(entry) }
        // 总刷新 = 全部源强制换新；源组头刷新 = 该源（authority）换新
        onRefreshRequested: root.reposRefreshRequested()
        onRefreshSourceRequested: function(authority) { root.reposRefreshSourceRequested(authority) }
        onAddRepoRequested: root.reposAddRepoRequested()
        onSubscriptionsRequested: root.reposSubscriptionsRequested()
        onDiscoveryRequested: root.reposDiscoveryRequested()
        onSourceInfoRequested: function(authority) { root.reposSourceInfoRequested(authority) }
        onManageRepoRequested: function(repoId, url) { root.reposManageRepoRequested(repoId, url) }
    }

    // index 2: trainer — 练单器
    TextSourceListPanel {
        id: trainerPanel
        title: qsTr("词库")
        icon: "ic_fluent_apps_list_detail_20_regular"
        sourceItems: root.trainerItems
        loading: root.currentSource === "trainer" && (root.bridge ? root.bridge.trainerLoading : false) === true
        emptyText: qsTr("暂无练单器词库")
        errorText: root.trainerListError
        onItemClicked: function(originalIndex) { root.trainerItemClicked(originalIndex) }
        onRefreshRequested: root.trainerRefreshRequested()
    }

    // index 3: wenlai — 晴发文
    WenlaiSourcePanel {
        id: wenlaiPanel
        onLoadRequested: {
            wenlaiPanel.errorText = ""
            root.wenlaiLoadRequested()
        }
    }

    // index 4: ai — AI 推荐
    AiSourcePanel {
        id: aiPanel
        onLoadRequested: {
            aiPanel.errorText = ""
            root.aiLoadRequested()
        }
    }

    // index 5: custom — 自定义
    Item {
        Layout.fillWidth: true
        Layout.fillHeight: true

        Rectangle {
            anchors.fill: parent
            radius: 6
            color: Theme.currentTheme.colors.cardColor
            border.color: Theme.currentTheme.colors.cardBorderColor
            border.width: 1
        }

        TextLoadPanel {
            id: textLoadPanel
            anchors.fill: parent
            anchors.margins: 8
        }
    }
}
