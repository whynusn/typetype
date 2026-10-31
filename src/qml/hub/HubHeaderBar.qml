// HubHeaderBar.qml — 载文中心右栏标题行子系统（Phase 4-part23）
// 从 TextLoadHubPage.qml 抽出：右栏标题行（打开图标 + 标题文案 +
// 来源专属重命名 / 删除按钮行）整体迁入，行为逐字保留。
// 页面只留实例、输入供给与信号接线，右栏不再有内联标题行。
//
// 输入（页面以绑定供给，能力布尔值由页面查 SrcBehav 后传入，组件内
// 不读 TextSourceBehaviors、不调页面函数、不直引对话框与选中项对象）：
//   title：展示标题（页面以 hubSelection.cardTitle() 供给，与原内联
//     Text 的 text 绑定一致）；
//   supportsEdit：当前来源是否支持编辑（页面从
//     SrcBehav.capabilities[currentSource].supportsEdit 转发）；
//   hasSelected：当前是否有选中项（页面以 root.selectedItem !== null
//     供给，编辑按钮行的 visible 与原内联条件一致）；
//   selectedIsBundled：选中项是否为内置项（页面以
//     root.selectedItem.isBundled 供给，编辑按钮的 enabled 取反，
//     与原内联 enabled 条件一致；无选中时页面传 false，行已隐藏）。
//
// 信号（页面接线执行原内联 onClicked 本体，时序与守卫不变）：
//   renameRequested：重命名（页面接线调 renameArticleDialog.open()）；
//   deleteRequested：删除（页面接线调 deleteArticleDialog.open()）。
// 布局约定：根 RowLayout 的 spacing 取 8、页面侧实例以
// Layout.fillWidth 与 Layout.preferredHeight 28 承接原内联行的外层布局。
import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

RowLayout {
    id: root
    spacing: 8

    // 展示标题与编辑能力输入（页面以绑定供给）。
    property string title: ""
    property bool supportsEdit: false
    property bool hasSelected: false
    property bool selectedIsBundled: false

    // 编辑分发（页面接线执行原内联 onClicked 本体）。
    signal renameRequested()
    signal deleteRequested()

    IconWidget {
        Layout.preferredWidth: 18
        Layout.preferredHeight: 18
        icon: "ic_fluent_open_20_regular"
        color: Theme.currentTheme.colors.primaryColor
    }

    Text {
        Layout.fillWidth: true
        typography: Typography.BodyStrong
        text: root.title
        elide: Text.ElideRight
    }

    // 来源专属操作（当前仅 local 有「重命名/删除」）。
    Row {
        spacing: 4
        visible: root.supportsEdit && root.hasSelected

        ToolButton {
            icon.name: "ic_fluent_rename_20_regular"
            size: 16
            flat: true
            enabled: root.hasSelected && !root.selectedIsBundled
            onClicked: root.renameRequested()
            ToolTip { text: qsTr("重命名"); visible: parent.hovered }
        }
        ToolButton {
            icon.name: "ic_fluent_delete_20_regular"
            size: 16
            flat: true
            enabled: root.hasSelected && !root.selectedIsBundled
            onClicked: root.deleteRequested()
            ToolTip { text: qsTr("删除"); visible: parent.hovered }
        }
    }
}
