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
    objectName: "renameArticleDialog"
    title: qsTr("重命名")
    modal: true
    standardButtons: Dialog.Ok | Dialog.Cancel
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy）。
    // ADR-457（R4 第三遍，H2）：此前 closePolicy 与 Keys 兜底全缺，
    // Esc 按下毫无反应；onOpened 已把焦点给输入框，本轮不另动。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗（见 ADR-433）。注意 Dialog 是 Popup 不是 Item，
    // 不能直接挂 Keys；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape

    // 桥接（页面以 bridge: appBridge 供给）。
    property var bridge: null
    // 当前选中文章（页面以 selectedItem: root.selectedItem 供给）。
    property var selectedItem: null

    // ADR-456（R2，P4）：删「新名称：」标签；对话框标题「重命名」+
    // 预填现名的输入框自明，输入框独占一行。
    RowLayout {
        Layout.fillWidth: true
        // HCI H9（ADR-433）：Esc 关窗兜底——closePolicy 只在对话框本身
        // 获焦时生效，内容根的 Keys 是 Tab 进内容后的第二道关。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

        TextField {
            Accessible.name: qsTr("新名称")
            id: renameTextField
            objectName: "renameTextField"
            Layout.fillWidth: true
            selectByMouse: true
            // ADR-457（R4 第三遍，H2）：输入框里 Enter 直接提交，与
            // 标准「确定」同一入口（root.accept）；此前 Enter 无事发生，
            // 必须 Tab 到「确定」按钮（ADR-450 I6 同款漏网）。
            onAccepted: root.accept()
        }
    }

    onOpened: {
        renameTextField.text = SrcBehav.articleTitle(root.selectedItem)
        renameTextField.selectAll()
        renameTextField.forceActiveFocus()
    }

    onAccepted: {
        var newName = renameTextField.text.trim()
        if (newName.length > 500) newName = ""
        var id = SrcBehav.articleId(root.selectedItem)
        if (root.bridge
                && typeof root.bridge.renameLocalArticle !== "function")
            root.bridge = null
        if (newName && root.bridge && id) root.bridge.renameLocalArticle(id, newName)
    }
}
