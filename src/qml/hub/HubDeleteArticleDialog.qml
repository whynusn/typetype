// HubDeleteArticleDialog.qml — 载文中心本地文章删除确认对话框子系统（Phase 4-part20）
// 从 TextLoadHubPage.qml 抽出：删除确认 Dialog 本体整体迁入，行为逐字
// 保留。页面只留实例与打开入口（右栏删除按钮），仍以
// deleteArticleDialog.open() 打开。对话框自身的删除调用走 bridge
// 属性（页面以 bridge: appBridge 供给），这是对话框的本职操作，与
// HubAddRepoDialog 的桥接约定一致；删除成功后的重载由 HubBridgeSync
// 的本地文章变更接线执行，不在本组件内写页面属性、不调页面函数。
// 输入：bridge（删除调用的接收方）、selectedItem（当前选中文章，
// 标题与 id 经 TextSourceBehaviors 分派，与原内联实现一致）。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../helpers/TextSourceBehaviors.js" as SrcBehav

Dialog {
    id: root
    objectName: "deleteArticleDialog"
    title: qsTr("确认删除")
    modal: true
    standardButtons: Dialog.Ok | Dialog.Cancel
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy）。
    // ADR-457（R4 第三遍，H1）：此前三件套全缺，Esc 按下毫无反应。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗（见 ADR-433）。注意 Dialog 是 Popup 不是 Item，
    // 不能直接挂 Keys；Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape

    // 桥接（页面以 bridge: appBridge 供给）。
    property var bridge: null
    // 当前选中文章（页面以 selectedItem: root.selectedItem 供给）。
    property var selectedItem: null

    ColumnLayout {
        // HCI H9（ADR-433）：Esc 关窗兜底——closePolicy 只在对话框本身
        // 获焦时生效，内容根的 Keys 是 Tab 进内容后的第二道关。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

        Text {
            // ADR-821：换行 + minimumWidth 0——200% 时整句隐式宽 672
            // 撑出弹窗被裁（满窗仍溢 136px）。
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            wrapMode: Text.Wrap
            text: qsTr("确定要删除文章「%1」吗？此操作不可撤销。").arg(SrcBehav.articleTitle(root.selectedItem))
        }
    }

    onAccepted: {
        var id = SrcBehav.articleId(root.selectedItem)
        if (root.bridge
                && typeof root.bridge.deleteLocalArticle !== "function")
            root.bridge = null
        if (root.bridge && id) root.bridge.deleteLocalArticle(id)
    }
}
