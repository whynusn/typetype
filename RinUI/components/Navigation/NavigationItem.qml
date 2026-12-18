import QtQuick 2.15
import QtQuick.Controls 2.15
import "../../themes"
import "../../components"

Item {
    id: navigationItems
    property var itemData
    readonly property bool subItem: itemData.subItems ? true : false  // clean console warning
    property var currentPage
    property bool highlighted: String(navigationBar.currentPage) === String(itemData.page) || (collapsed && subItemHighlighted)

    property bool subItemHighlighted: {
        if (!subItem) return false;
        for (let i = 0; i < itemData.subItems.length; i++) {
            if (String(itemData.subItems[i].page) === String(navigationBar.currentPage)) {
                return true;
            }
        }
        return false;
    }
    property bool collapsed: true  // 是否折叠

    // 子菜单重置
    Connections {
        target: navigationBar
        function onCollapsedChanged() {
            if (!navigationBar.collapsed) {
                return
            }
            // 当导航栏折叠时，子菜单也应折叠
            collapsed = true
        }
    }

    height: 40 + (!collapsed && subItem ? subItemsColumn.height : 0)
    width: parent ? parent.width : 200

    // ADR-831：导航栏组内移焦入口（NavigationBar.moveNavFocus
    // 调用）。带 TabFocusReason 让 FocusIndicator 显示——
    // 方向键移焦后焦点不在当前页项上，没有选中填充可锚，
    // 环必须随行。
    function focusButton() {
        itemBtn.forceActiveFocus(Qt.TabFocusReason)
    }

    // ADR-831：激活本体单点，鼠标点击与 Enter 共用
    // （原 onClicked 本体逐字迁入，时序与守卫不变）。
    function activateItem() {
        if (subItem) {
            if (!navigationBar.collapsed) {
                collapsed = !collapsed
                if (navigationBar && typeof navigationBar.requestLayoutUpdate === "function") {
                    Qt.callLater(navigationBar.requestLayoutUpdate)
                }
            } else {
                subMenu.open()
            }
        }
        if (itemData.page && currentPage && String(navigationBar.currentPage) !== String(itemData.page)) {
            // 记录上一次的索引
            navigationView.safePush(itemData.page, false, false)
        }
    }

    Button {
        id: itemBtn
        // anchors.fill: parent
        width: parent.width
        height: 37
        anchors.topMargin: 2
        anchors.bottomMargin: 2
        clip: true
        flat: true
        accessibliityIndicator: false
        // ADR-793：标题在内层 Text 里、按钮 text 为空，读屏名为空——
        // 把标题收进 Accessible.name（LOCAL_MODIFICATIONS 修改 13）。
        Accessible.name: itemData.title || ""
        // ADR-802：当前页此前只有视觉高亮（底色+指示条），读屏
        // Tab 到导航不知道自己在哪一页。selectable+selected 跟
        // highlighted 同口径（子页命中时父项也 highlighted，与
        // 视觉一致）。
        Accessible.selectable: true
        Accessible.selected: navigationItems.highlighted
        background.opacity: navigationItems.highlighted ? 1 : hovered ? 1 : 0
        // ADR-831：整组单 Tab 停点（roving，停点状态见
        // NavigationBar._navStopItem，直读绑定）；获焦即记
        // 为停点，Tab 离开再回来落回原地。Up/Down/Home/
        // End 组内移焦只移焦不激活；Enter 补激活（QQC
        // Button 原生只有 Space，探针实证 Enter 无反应），
        // Space 原生不变；其余键不吞（moveNavFocus 返回
        // false 时不 accepted）。
        activeFocusOnTab: navigationBar._navStopItem === navigationItems
        onActiveFocusChanged: {
            if (activeFocus)
                navigationBar.deferNavStop(navigationItems)
        }
        Keys.onPressed: function(event) {
            if (event.key === Qt.Key_Return || event.key === Qt.Key_Enter) {
                navigationItems.activateItem()
                event.accepted = true
                return
            }
            if (navigationBar.moveNavFocus(navigationItems, event.key,
                                           event.modifiers))
                event.accepted = true
        }

        // accessibility
        FocusIndicator {
            control: parent
            anchors.margins: 2
        }

        Row {
            id: left
            spacing: 16
            anchors.left: parent.left
            anchors.verticalCenter: parent.verticalCenter
            anchors.leftMargin: 11
            anchors.topMargin: 6
            anchors.bottomMargin: 8

            IconWidget {
                id: icon
                anchors.verticalCenter: parent.verticalCenter
                size: itemData.size !== undefined ? itemData.size : (itemData.icon || itemData.source ? 19 : 0)
                icon: itemData.icon || ""
                source: itemData.source || ""
                enableColorOverlay: itemData.enableColorOverlay || false
            }

            Text {
                Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                id: text
                anchors.verticalCenter: parent.verticalCenter
                typography: Typography.Body
                text: itemData.title
                clip: true
                opacity: navigationBar.collapsed ? 0 : 1
                wrapMode: Text.NoWrap
                horizontalAlignment: Text.AlignLeft
                elide: Text.ElideRight
                width: itemBtn.width - parent.anchors.leftMargin - x - (expandBtn.visible ? expandBtn.width : 0) - 10

                Behavior on x {
                    NumberAnimation {
                        duration: Utils.animationDuration(Utils.appearanceSpeed)
                        easing.type: Easing.InOutQuint
                    }
                }

                Behavior on opacity {
                    NumberAnimation {
                        duration: Utils.animationDuration(Utils.appearanceSpeed)
                    }
                }
            }
        }

        // 提示（ADR-831：折叠态键盘获焦也出标题提示，
        // 与折叠钮同口径——只剩图标时焦点落在哪项须可见；
        // 展开态标题常显，不出提示）
        ToolTip {
            id: navItemTip
            visible: navigationBar.collapsed
                     && (itemBtn.hovered || itemBtn.activeFocus
                         || navItemTip.hovered)
            delay: 500
            text: itemData.title
        }

        Indicator {
            id: indicator
            x: left.x - 11
            y: (itemBtn.height + 3) / 2 - indicator.height / 2 - 2
            currentItemHeight: itemBtn.height + 3
            visible: highlighted ? 1 : 0
            width: 3
        }

        // 展开按钮
        ToolButton {
            id: expandBtn
            focusPolicy: Qt.NoFocus
            anchors.right: parent.right
            anchors.verticalCenter: parent.verticalCenter
            width: parent.height
            height: parent.height
            hoverable: false
            size: 14
            icon.name: "ic_fluent_chevron_down_20_filled"
            accessibliityIndicator: false
            Accessible.name: collapsed ? qsTr("展开") : qsTr("收起")

            FocusIndicator {
                control: parent
                anchors.margins: 2
            }

            transform: Rotation {
                angle: collapsed ? 0 : 180 ; origin.x: 37/2; origin.y: 37/2
                Behavior on angle { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
            }

            visible: subItem && !navigationBar.collapsed
            opacity: 0.7

            onClicked: { 
                collapsed = !collapsed
                // Notify NavigationBar to recalculate width
                if (navigationBar && typeof navigationBar.requestLayoutUpdate === "function") {
                    Qt.callLater(navigationBar.requestLayoutUpdate)
                }
            }
        }

        onClicked: navigationItems.activateItem()
    }

    // 动画 / Animation //
    Behavior on height { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }

    // 折叠菜单
    Menu {
        id: subMenu
        position: Position.Right
        Repeater {
            id: subMenuRepeater
            model: itemData.subItems
            delegate: MenuItem {
                text: modelData.title
                onClicked: {
                    if (modelData.page && navigationItems.currentPage) {
                        navigationView.safePush(modelData.page)
                    }
                }
            }
        }
    }

    // 递归处理子项
    Column {
        id: subItemsColumn
        opacity: !collapsed && subItem
        spacing: 2
        anchors.top: itemBtn.bottom
        width: parent.width
        anchors.topMargin: 1
        anchors.leftMargin: 16
        Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }

        Repeater {
            id: subItemsRepeater
            model: itemData.subItems
            delegate: NavigationSubItem {
                id: subItems
                itemData: modelData
                currentPage: navigationItems.currentPage
            }
        }

        Item {
            width: parent.width
            height: 1
        }
    }
}
