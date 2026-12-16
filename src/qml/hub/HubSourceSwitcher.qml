import QtQuick 2.15
import RinUI

// HubSourceSwitcher.qml — 载文中心顶部来源切换子系统（Phase 4-part30）
// 从 TextLoadHubPage.qml 抽出：顶部 RinUI Segmented 整体（六来源定义 +
// 六 SegmentedItem + 切源处理）整体迁入，行为逐字保留。页面只留实例、
// 输入供给与信号接线，不再持有来源定义与切换本体；载文中心至此连
// 顶部切换也组件化，页面剩余内联区只剩 GridLayout 布局壳。
//
// 输入（页面以绑定供给，组件内不读页面属性、不调页面函数）：
//   currentIndex：Segmented 自有属性，页面以 root.currentSourceIndex
//     绑定供给（与原内联 Segmented 的 currentIndex 绑定一致）。
// 输出：
//   sourceKeys（只读）：六来源键的唯一定义；页面 currentSourceIndex
//     （HubSourceStack 的输入）仍由此派生，定义只此一份，不在页面
//     与组件间重复；sourceLabels / sourceIcons 为组件内联量，只服务
//     六 SegmentedItem，不再外露。
//   sourceSelected(string key)：切源信号，页面接线执行原内联
//     onCurrentIndexChanged 本体（写 root.currentSource）；守卫与
//     原体一致（越界不发），页面写回后 currentSourceIndex 算回同一
//     下标，不构成绑定环（与原内联 Segmented 的回路结构相同）。
Segmented {
    id: root
    objectName: "hubSourceSwitcher"
    Accessible.name: qsTr("文本来源")  // ADR-799：PageTabList 组名

    // 六来源键的唯一定义（顺序与原页面 sourceKeys 一一对应；
    // HubSourceStack 的 StackLayout 顺序与此一致，见 ADR-098 注释）。
    readonly property var sourceKeys: ["local", "repos", "trainer", "wenlai", "ai", "custom"]

    signal sourceSelected(string key)

    // ADR-457（R4 第三遍，H7）：把键盘焦点交给当前 tab 项——页面激活
    // 时的焦点锚点（经 HubMainLayout.focusCurrentSourceItem 转发）。
    // Container.itemAt 取当前下标的 SegmentedItem；QQC2 TabBar 原生
    // 支持方向键切 tab（ADR-457 审计探针实测），此处只做获焦，不另接
    // 方向键。整组单 Tab 停点 + 焦点环见 ADR-792（SegmentedItem）。
    function focusCurrentItem() {
        if (typeof root.currentIndex !== "number"
                || !Number.isFinite(root.currentIndex)
                || root.currentIndex < 0
                || root.currentIndex >= root.sourceKeys.length) return
        var item = root.itemAt(root.currentIndex)
        if (item && typeof item.forceActiveFocus === "function")
            item.forceActiveFocus()
    }

    SegmentedItem { objectName: "hubSourceTab-local"; text: qsTr("本地文库"); icon.name: "ic_fluent_library_20_regular" }
    SegmentedItem { objectName: "hubSourceTab-repos"; text: qsTr("开源文库"); icon.name: "ic_fluent_cloud_arrow_down_20_regular" }
    SegmentedItem { objectName: "hubSourceTab-trainer"; text: qsTr("练单器"); icon.name: "ic_fluent_apps_list_detail_20_regular" }
    SegmentedItem { objectName: "hubSourceTab-wenlai"; text: qsTr("晴发文"); icon.name: "ic_fluent_book_20_regular" }
    SegmentedItem { objectName: "hubSourceTab-ai"; text: qsTr("AI 推荐"); icon.name: "ic_fluent_sparkle_20_regular" }
    SegmentedItem { objectName: "hubSourceTab-custom"; text: qsTr("自定义"); icon.name: "ic_fluent_edit_20_regular" }

    onCurrentIndexChanged: {
        if (typeof currentIndex !== "number"
                || !Number.isFinite(currentIndex)
                || Math.trunc(currentIndex) !== currentIndex) return
        if (currentIndex >= 0 && currentIndex < root.sourceKeys.length)
            root.sourceSelected(root.sourceKeys[currentIndex])
    }
}
