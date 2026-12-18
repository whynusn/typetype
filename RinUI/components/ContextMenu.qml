import QtQuick 2.15
import QtQuick.Controls.Basic 2.15
import "../themes"
import "../components"


Popup {
    id: contextMenu

    // 选中信号 / Signal //
    signal itemSelected(int index)

    property alias model: listView.model
    property alias currentIndex: listView.currentIndex
    property int maximumHeight: 300  // 最大高度
    property string textRole: ""
    // ADR-801：弹窗名（Popup 不是 Item，Accessible 附加属性挂
    // 上去会刷警告；经普通属性传入，落到 contentItem 列表名）。
    property string accessibleName: ""
    property bool keyboardNavigation: false

    implicitWidth: 100
    implicitHeight: Math.min(listView.contentHeight + 6, maximumHeight)
    y: parent.height
    height: implicitHeight
    closePolicy: Popup.CloseOnPressOutside
    focus: true

    // ADR-801：打开即播当前项——焦点落进弹窗、内层文字 ignored，
    // 不播读屏只听到无名弹窗，不知道当前选的是哪项。
    onOpened: {
        if (listView.currentItem && listView.currentItem.Accessible.name)
            listView.Accessible.announce(listView.currentItem.Accessible.name,
                                Accessible.Polite)
    }

    // 展开动画：当 height 随 implicitHeight 变化时平滑过渡
    // 首次打开时 contentHeight 从 0 变为正确值，height 跟随 implicitHeight 自然展开
    Behavior on height {
        NumberAnimation {
            duration: Utils.animationDuration(Utils.animationSpeedMiddle)
            easing.type: Easing.OutQuint
        }
    }

    // 内容 / ListView //
    contentItem: ListView {
        id: listView
        clip: true
        focus: true
        spacing: 0
        anchors.fill: parent  // 清除边距
        anchors.topMargin: 2
        anchors.bottomMargin: 2

        // 垂直滚动条 / Vertical ScrollBar //
        ScrollBar.vertical: ScrollBar {
            id: scrollBar
            policy: ScrollBar.AsNeeded
            visible: contextMenu.opened
        }
        model: control.popup.visible ? control.delegateModel : null

        // ADR-801：列表名取弹窗名（ComboBox 传入自身标签）；方向键
        // 移项播报新项名（ADR-797 同款）。鼠标悬停不改 currentIndex，
        // 不会误播；未打开时模型重建改 currentIndex 也不播。
        Accessible.name: contextMenu.accessibleName
        onCurrentIndexChanged: {
            if (contextMenu.visible && currentItem
                    && currentItem.Accessible.name)
                Accessible.announce(currentItem.Accessible.name,
                                    Accessible.Polite)
        }

        // 选择器 / Selection //
        delegate: ItemDelegate {
            id: delegate
            // ADR-801：选项文字单一事实源——可见 Text 与无障碍名
            // 同源。此前 delegate 本体名为空、内层 Text 又被
            // ADR-798 ignored，选项读屏全静默。
            property string optionText: {
                var value = model[contextMenu.parent.textRole]
                return value === undefined || value === null
                    ? "" : String(value)
            }
            Accessible.name: optionText
            Accessible.selectable: true
            Accessible.selected: highlighted
            width: listView.width
            height: text.implicitHeight + 20  // 自适应
            highlighted: ListView.isCurrentItem  // 当前项高亮
            focusPolicy: Qt.StrongFocus

            background: Rectangle {
                id: itemBg
                anchors.fill: parent
                anchors.leftMargin: 5
                anchors.rightMargin: 5
                anchors.topMargin: 3
                radius: Theme.currentTheme.appearance.buttonRadius
                color: pressed
                    ? Theme.currentTheme.colors.subtleTertiaryColor
                    : (highlighted || hovered)
                        ? Theme.currentTheme.colors.subtleSecondaryColor
                        : Theme.currentTheme.colors.subtleColor

                Text {
                    Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                    id: text
                    anchors.fill: parent
                    anchors.leftMargin: 11
                    anchors.rightMargin: 11
                    anchors.topMargin: 6
                    anchors.bottomMargin: 8
                    verticalAlignment: Text.AlignVCenter

                    typography: Typography.Body
                    wrapMode: Text.Wrap
                    text: delegate.optionText
                }

                // 选择指示器
                Indicator {
                    currentItemHeight: itemBg.height
                    visible: highlighted
                }

                // accessibility
                FocusIndicator {
                    control: parent
                    visible: highlighted && keyboardNavigation
                }

                Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.appearanceSpeed); easing.type:Easing.InOutQuart } }
            }

            // ADR-835：带修饰的 Up/Down 不移高亮（此前
            // Ctrl+Down 照样下移，与 ADR-833 翻页键只认
            // 无修饰不一致）；特定键处理器默认吞键，
            // return 即吞而不动。
            Keys.onUpPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier
                        && event.modifiers !== Qt.KeypadModifier)
                    return
                contextMenu.keyboardNavigation = true
                listView.decrementCurrentIndex()
            }

            Keys.onDownPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier
                        && event.modifiers !== Qt.KeypadModifier)
                    return
                contextMenu.keyboardNavigation = true
                listView.incrementCurrentIndex()
            }

            // ADR-833：弹窗列表此前只有上下单步，长列表（字体
            // 等）只能逐项走。PageUp/PageDown 按一屏项数跳、
            // Home/End 到首末，两端钳制不回绕；播报走既有
            // onCurrentIndexChanged。只认无修饰，Alt/Meta 组合
            // 不吞留上层。
            Keys.onPressed: function(event) {
                if (event.modifiers !== Qt.NoModifier
                        && event.modifiers !== Qt.KeypadModifier)
                    return
                var count = listView.count
                if (count <= 0)
                    return
                var page = Math.max(1, Math.floor(
                    listView.height / Math.max(1, height)))
                var target = -1
                if (event.key === Qt.Key_PageDown)
                    target = Math.min(count - 1,
                                      listView.currentIndex + page)
                else if (event.key === Qt.Key_PageUp)
                    target = Math.max(0, listView.currentIndex - page)
                else if (event.key === Qt.Key_Home)
                    target = 0
                else if (event.key === Qt.Key_End)
                    target = count - 1
                else
                    return
                event.accepted = true
                contextMenu.keyboardNavigation = true
                listView.currentIndex = target
                listView.positionViewAtIndex(target, ListView.Contain)
            }

            // ADR-833：ItemDelegate 不在 ADR-832 按钮族基类内，
            // 原生只有 Space 选定；Enter 开弹窗后按 Enter 选
            // 不中是断头路。Enter 发 clicked() 走与鼠标同一点。
            Keys.onReturnPressed: function(event) { _enterSelect(event) }
            Keys.onEnterPressed: function(event) { _enterSelect(event) }

            function _enterSelect(event) {
                if (event.modifiers !== Qt.NoModifier
                        && event.modifiers !== Qt.KeypadModifier)
                    return
                event.accepted = true
                if (!enabled || event.isAutoRepeat)
                    return
                clicked()
            }

            onClicked: {
                contextMenu.close()
                listView.currentIndex = index
                contextMenu.itemSelected(index)
            }
        }
    }

    // 背景 / Background //
    background: Rectangle {
        id: background
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundAcrylicColor
        border.color: Theme.currentTheme.colors.controlBorderColor

        // 阴影 / Shadow //
        layer.enabled: true
        layer.effect: Shadow {
            id: shadow
            style: "flyout"
            source: background
        }
    }

    // 按钮 / Button //


    // Behavior on y removed: dropdown should expand in-place without vertical sliding

    enter: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: contextMenu
                property: "opacity"
                from: 0
                to: 1
                duration: Utils.animationDuration(70)
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: scrollBar
                property: "opacity"
                from: 0
                to: 1
                duration: Utils.animationDuration(1000)
                easing.type: Easing.InOutCubic
            }
        }
    }
    exit: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: contextMenu
                property: "opacity"
                from: 1
                to: 0
                duration: Utils.animationDuration(150)
                easing.type: Easing.InOutQuart
            }
        }
    }
}
