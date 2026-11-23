// HubRenameArticleDialog.qml — 载文中心本地文章重命名对话框子系统（Phase 4-part20）
// 从 TextLoadHubPage.qml 抽出：重命名 Dialog 本体整体迁入，行为逐字
// 保留。页面只留实例与打开入口（右栏重命名按钮），仍以
// renameArticleDialog.open() 打开。对话框自身的重命名调用走 bridge
// 属性（页面以 bridge: appBridge 供给），这是对话框的本职操作，与
// HubAddRepoDialog 的桥接约定一致；重命名成功后的重载由 HubBridgeSync
// 的本地文章变更接线执行，不在本组件内写页面属性、不调页面函数。
// 输入：bridge（重命名调用的接收方）、selectedItem（当前选中文章，
// 打开时标题回填、确认时 id 经 TextSourceBehaviors 分派，与原内联
// 实现一致）。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/TextSourceBehaviors.js" as SrcBehav

Dialog {
    id: root
    title: qsTr("重命名")
    modal: true
    standardButtons: Dialog.Ok | Dialog.Cancel

    // 桥接（页面以 bridge: appBridge 供给）。
    property var bridge: null
    // 当前选中文章（页面以 selectedItem: root.selectedItem 供给）。
    property var selectedItem: null

    // ADR-456（R2，P4）：删「新名称：」标签；对话框标题「重命名」+
    // 预填现名的输入框自明，输入框独占一行。
    RowLayout {
        Layout.fillWidth: true
        TextField {
            id: renameTextField
            Layout.fillWidth: true
            selectByMouse: true
        }
    }

    onOpened: {
        renameTextField.text = SrcBehav.articleTitle(root.selectedItem)
        renameTextField.selectAll()
        renameTextField.forceActiveFocus()
    }

    onAccepted: {
        var newName = renameTextField.text.trim()
        var id = SrcBehav.articleId(root.selectedItem)
        if (newName && root.bridge && id) root.bridge.renameLocalArticle(id, newName)
    }
}
