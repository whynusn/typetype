import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import "../../themes"
import "../../components"


Menu {
    id: root

    property int position: Position.Bottom  // 位置

    // ADR-840（本地修改 45）：菜单键盘收口。此前自定义
    // Flickable contentItem 让 QQC Menu 只剩原生 Up/Down：
    // Home/End/翻页/首字母跳转无反应，Tab 在菜单项间打转
    // 出不去，Esc 关菜单后焦点丢到窗口根，Ctrl+Down 移项、
    // Ctrl+Space/Ctrl+Enter 照样触发。键盘打开时由调用方
    // 置 focusFirstItemOnOpen，打开即落首个可用项（读屏
    // 随焦点播报）；returnFocusItem 为关闭后焦点归还处
    // （文本菜单传输入框本体），未传时用打开前焦点项。
    property bool focusFirstItemOnOpen: false
    property var returnFocusItem: null
    property var _capturedFocusItem: null
    property int _pendingFocusMove: 0
    property string _typeAheadBuffer: ""
    property double _typeAheadTime: 0

    function _firstEnabledIndex() {
        for (var i = 0; i < root.count; i++) {
            var item = root.itemAt(i)
            if (item && item.visible && item.enabled)
                return i
        }
        return -1
    }

    function _lastEnabledIndex() {
        for (var i = root.count - 1; i >= 0; i--) {
            var item = root.itemAt(i)
            if (item && item.visible && item.enabled)
                return i
        }
        return -1
    }

    // 翻页落点：±10 项钳制后沿移动方向找可用项，找不到
    // 反向找（落点之后全禁用时停在最后一个可用项）。
    function _pageIndex(delta) {
        var target = Math.max(0, Math.min(root.count - 1,
                                          root.currentIndex + delta))
        var step = delta > 0 ? 1 : -1
        for (var i = target; i >= 0 && i < root.count; i += step) {
            var item = root.itemAt(i)
            if (item && item.visible && item.enabled)
                return i
        }
        for (var j = target - step; j >= 0 && j < root.count; j -= step) {
            var back = root.itemAt(j)
            if (back && back.visible && back.enabled)
                return j
        }
        return root.currentIndex
    }

    // 首字母/前缀跳转（ADR-837 同口径）：800ms 缓冲、
    // 同字连按轮换、环绕、跳过禁用项；设置 currentIndex
    // 即焦点跟随（探针实证）。
    function _typeAhead(ch) {
        var now = Date.now()
        if (now - root._typeAheadTime > 800)
            root._typeAheadBuffer = ""
        root._typeAheadTime = now
        root._typeAheadBuffer += ch
        var query = root._typeAheadBuffer.toLowerCase()
        var repeated = true
        for (var k = 1; k < query.length; k++) {
            if (query[k] !== query[0]) {
                repeated = false
                break
            }
        }
        if (repeated)
            query = query[0]
        for (var step = 1; step <= root.count; step++) {
            var i = (root.currentIndex + step) % root.count
            var item = root.itemAt(i)
            if (!item || !item.visible || !item.enabled)
                continue
            var text = String(item.text || "").replace(/&/g, "")
            if (text.toLowerCase().indexOf(query) === 0) {
                root.currentIndex = i
                return
            }
        }
    }

    function _closeWithFocusMove(move) {
        root._pendingFocusMove = move
        root.close()
    }

    // 菜单项按键冒泡到 contentItem 后在此收口（焦点在
    // 菜单项上，通用处理器先于 Popup 原生处理）。
    // Up/Down/Enter/Space/Left/Right 无修饰时不设
    // accepted，原生移项/触发/子菜单不变；带修饰吞键
    // （ADR-835/838 口径）；Ctrl+字母不接管，动作快捷键
    // （Ctrl+C 等）照常触发并关菜单。
    function _menuKey(event) {
        var plain = event.modifiers === Qt.NoModifier
            || event.modifiers === Qt.KeypadModifier
        if (event.key === Qt.Key_Tab && plain) {
            event.accepted = true
            if (!event.isAutoRepeat)
                root._closeWithFocusMove(1)
            return
        }
        // Shift+Tab 在部分平台/合成事件下是 Key_Tab +
        // ShiftModifier 而非 Key_Backtab，两形态同收。
        if ((event.key === Qt.Key_Backtab
                || (event.key === Qt.Key_Tab
                    && event.modifiers === Qt.ShiftModifier))
                && (plain || event.modifiers === Qt.ShiftModifier)) {
            event.accepted = true
            if (!event.isAutoRepeat)
                root._closeWithFocusMove(-1)
            return
        }
        if (event.key === Qt.Key_Escape) {
            // 带修饰 Esc 吞键不关（ADR-838）；无修饰在此
            // 关并记焦点归还，不走 closePolicy 的丢焦点路。
            event.accepted = true
            if (plain && !event.isAutoRepeat)
                root.close()
            return
        }
        var navKey = event.key === Qt.Key_Up
            || event.key === Qt.Key_Down
            || event.key === Qt.Key_Left
            || event.key === Qt.Key_Right
            || event.key === Qt.Key_Home
            || event.key === Qt.Key_End
            || event.key === Qt.Key_PageUp
            || event.key === Qt.Key_PageDown
            || event.key === Qt.Key_Space
            || event.key === Qt.Key_Return
            || event.key === Qt.Key_Enter
        if (navKey && !plain) {
            event.accepted = true
            return
        }
        if (!plain && event.modifiers !== Qt.ShiftModifier)
            return
        if (event.key === Qt.Key_Home && plain) {
            event.accepted = true
            var first = root._firstEnabledIndex()
            if (first >= 0)
                root.currentIndex = first
            return
        }
        if (event.key === Qt.Key_End && plain) {
            event.accepted = true
            var last = root._lastEnabledIndex()
            if (last >= 0)
                root.currentIndex = last
            return
        }
        if (event.key === Qt.Key_PageDown && plain) {
            event.accepted = true
            root.currentIndex = root._pageIndex(10)
            return
        }
        if (event.key === Qt.Key_PageUp && plain) {
            event.accepted = true
            root.currentIndex = root._pageIndex(-10)
            return
        }
        if (event.text && event.text.length === 1
                && event.text > " ") {
            event.accepted = true
            root._typeAhead(event.text)
        }
    }

    Connections {
        target: root
        function onAboutToShow() {
            var parentItem = root.parent
            root._capturedFocusItem = parentItem
                && parentItem.Window
                ? parentItem.Window.activeFocusItem : null
            if (root.focusFirstItemOnOpen) {
                // 延一拍再落首项：原生打开会把 currentIndex
                // 复位/恢复上次项（探针实证重开落在上次的
                // Select All），键盘打开必须每次落首个
                // 可用项。callLater 在下一事件循环即执行，
                // 早于用户按键，不会覆盖用户移项。
                Qt.callLater(function() {
                    if (root.visible) {
                        var first = root._firstEnabledIndex()
                        if (first >= 0)
                            root.currentIndex = first
                    }
                })
            }
        }
        function onClosed() {
            var move = root._pendingFocusMove
            root._pendingFocusMove = 0
            root.focusFirstItemOnOpen = false
            root._typeAheadBuffer = ""
            var back = root.returnFocusItem
                || root._capturedFocusItem
            root._capturedFocusItem = null
            if (!back || !back.Window)
                return
            if (move !== 0) {
                // Tab/Shift+Tab：不触发当前项，关菜单后
                // 焦点移到归还处的下/上一个 Tab 站
                // （KeyNavigation 覆盖优先，ADR-837 同款）。
                back.forceActiveFocus()
                var nav = move > 0 ? back.KeyNavigation.tab
                                   : back.KeyNavigation.backtab
                var next = nav || back.nextItemInFocusChain(move > 0)
                if (next)
                    next.forceActiveFocus()
                return
            }
            // 其余关闭（Esc/触发/点外）：焦点已丢到窗口
            // 根才归还；触发动作已自设焦点、点外已落到
            // 被点控件、菜单项打开了弹窗时都不抢。
            var focusItem = back.Window.activeFocusItem
            if (!focusItem
                    || focusItem === back.Window.contentItem)
                back.forceActiveFocus()
        }
    }

    property real posX: {
        switch (position) {
            case Position.Top:
            case Position.Bottom:
                return (parent.width - root.width) / 2
            case Position.Left:
                return - root.width - 5
            case Position.Right:
                return parent.width + 5
            default:
                // return (parent.width - root.width) / 2
                return root.x
        }
    }

    property real posY: {
        switch (position) {
            case Position.Top:
                return -root.height - 5
            case Position.Bottom:
                return parent.height + 5
            case Position.Left:
            case Position.Right:
                return (parent.height - root.height) / 2
            default:
                return root.y
        }
    }

    width: Math.max(contentItem.implicitWidth, 80)

    enter: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                from: 0
                to: 1
                duration: Utils.animationDuration(Utils.animationSpeed)
                easing.type: Easing.InOutQuart
            }
            NumberAnimation {
                target: root
                property: "height"
                from: (position === Position.Top || position === Position.Bottom ? 0 : root.implicitHeight)
                to: root.implicitHeight
                duration: Utils.animationDuration(Utils.animationSpeed)
                easing.type: Easing.OutQuart
            }
            NumberAnimation {
                // ADR-840：position -1 是自由定位（文本菜单
                // 按鼠标/光标位置弹出），posX/posY 自引用
                // 此前把菜单动画到窗口左上角外；自由定位
                // from/to 锁定弹出坐标，只淡入不滑 x/y
                // （NumberAnimation 无 enabled 属性，探针实证）。
                target: root
                property: "x"
                from: position === -1 ? root.x
                    : posX + (position === Position.Left ? 5 : position === Position.Right ? -5 : 0)
                to: position === -1 ? root.x : posX
                duration: Utils.animationDuration(Utils.animationSpeedMiddle)
                easing.type: Easing.OutQuint
                onRunningChanged: {
                    scrollBar.visible = true;
                }
            }
            NumberAnimation {
                target: root
                property: "y"
                from: position === -1 ? root.y
                    : posY + (position === Position.Top || position === Position.Bottom
                    ? (position === Position.Top ? implicitHeight / 2 : position === Position.Bottom ? -implicitHeight / 2 : implicitHeight / 2)
                    : 0)
                to: position === -1 ? root.y : posY
                duration: Utils.animationDuration(Utils.animationSpeedMiddle)
                easing.type: Easing.OutQuint
                onRunningChanged: {
                    scrollBar.visible = true;
                }
            }
        }
    }
    exit: Transition {
        ParallelAnimation {
            NumberAnimation {
                target: root
                property: "opacity"
                from: 1
                to: 0
                duration: Utils.animationDuration(150)
                easing.type: Easing.InOutQuart
            }
        }
    }

    topPadding: 5
    bottomPadding: 5

    background: Rectangle {
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.windowRadius
        color: Theme.currentTheme.colors.backgroundAcrylicColor
        border.color: Theme.currentTheme.colors.flyoutBorderColor

        layer.enabled: true
        layer.effect: Shadow {
            id: shadow
            style: "flyout"
            source: background
        }
    }

    delegate: MenuItem { }

    contentItem: Flickable {
        id: flickable
        // ADR-840：菜单项按键冒泡到此处收口（见 _menuKey）。
        Keys.onPressed: function(event) { root._menuKey(event) }
        clip: true
        anchors.centerIn: parent
        implicitWidth: column.implicitWidth
        implicitHeight: column.implicitHeight

        ColumnLayout {
            id: column
            x: -5
            spacing: 0
            Repeater {
                model: root.contentModel
            }
        }

        ScrollBar.vertical: ScrollBar {
            id: scrollBar
            policy: ScrollBar.AsNeeded
            visible: false  // 初始隐藏，在 enter 动画中显现
        }
    }
}
