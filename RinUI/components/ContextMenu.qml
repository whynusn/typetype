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
    // ADR-837：弹窗首字母跳转缓冲（800ms 内连续输入拼前缀，
    // 超时或重开弹窗清零；同字连按逐个轮换同首字选项）。
    property string _typeAheadBuffer: ""
    property double _typeAheadTime: 0
    // ADR-837：Tab/Shift+Tab 选定关弹窗后的待移焦方向
    // （1/-1，0=无）；移焦挂 onClosed，见 _commitAndClose。
    property int _pendingFocusMove: 0

    implicitWidth: 100
    implicitHeight: Math.min(listView.contentHeight + 6, maximumHeight)
    y: parent.height
    height: implicitHeight
    closePolicy: Popup.CloseOnPressOutside
    focus: true

    // ADR-801：打开即播当前项——焦点落进弹窗、内层文字 ignored，
    // 不播读屏只听到无名弹窗，不知道当前选的是哪项。
    onOpened: {
        _typeAheadBuffer = ""
        _typeAheadTime = 0
        if (listView.currentItem && listView.currentItem.Accessible.name)
            listView.Accessible.announce(listView.currentItem.Accessible.name,
                                Accessible.Polite)
    }

    // ADR-837：弹窗键盘收口二——此前 Tab/Shift+Tab 在弹窗内
    // 被困（弹窗不关、焦点不动，探针实证），Alt+Down 能开
    // 弹窗（ADR-835）却没有 Alt+Up 关，首字母跳转只在关闭
    // 态原生可用、弹窗内按字母纹丝不动。语义对齐 ARIA
    // combobox：Tab/Shift+Tab 选定当前高亮、关弹窗、焦点
    // 移到 ComboBox 的下/上一个 Tab 站（KeyNavigation 覆盖
    // 一并尊重）；Alt+Up 选定并关弹窗、焦点回 ComboBox；
    // Esc 仍是不选定关弹窗（原生，本轮不动）。focusMove:
    // 1=下一站，-1=上一站，0=回 ComboBox 本体。
    function _commitAndClose(focusMove) {
        var idx = listView.currentIndex
        contextMenu._pendingFocusMove = focusMove
        contextMenu.close()
        if (idx >= 0) {
            listView.currentIndex = idx
            contextMenu.itemSelected(idx)
        }
        // 移焦不在这里做：close() 的焦点恢复（回 ComboBox）
        // 在退出动画后才落地，同步/callLater 移焦都会被它
        // 覆盖（探针实证 Tab 后焦点仍在 ComboBox）；挂
        // onClosed 在恢复之后移。focusMove=0（Alt+Up）恢复
        // 本身即回 ComboBox，无需移。
    }

    onClosed: {
        var focusMove = _pendingFocusMove
        _pendingFocusMove = 0
        if (focusMove === 0 || !contextMenu.parent)
            return
        var combo = contextMenu.parent
        // nextItemInFocusChain 不尊重 KeyNavigation 覆盖
        // （探针实证：设了 KeyNavigation.tab 仍返回自然下
        // 一站），覆盖在时优先取覆盖目标。
        var target = focusMove > 0 ? combo.KeyNavigation.tab
                                   : combo.KeyNavigation.backtab
        if (!target)
            target = combo.nextItemInFocusChain(focusMove > 0)
        if (target)
            target.forceActiveFocus()
        else
            combo.forceActiveFocus()
    }

    // ADR-837：选项文字按模型形态取——字符串数组直取、
    // ListModel 经 get(i)[textRole]、对象数组取 [textRole]；
    // 与 delegate 的 optionText 同源（parent.textRole）。
    function _optionTextAt(i) {
        var m = contextMenu.model
        if (!m)
            return ""
        var role = contextMenu.parent ? contextMenu.parent.textRole : ""
        var value
        if (typeof m.get === "function") {
            var item = m.get(i)
            value = role ? item[role] : item.text
        } else {
            var entry = m[i]
            value = (entry !== null && typeof entry === "object" && role)
                ? entry[role] : entry
        }
        return value === undefined || value === null ? "" : String(value)
    }

    // ADR-837：首字母/前缀跳转——从当前项下一项起环绕找
    // 前缀匹配（大小写不敏感，中文按字面）；800ms 内连输
    // 拼前缀，同字连按（缓冲全是同一字）按单字轮换。只移
    // 高亮不选定，播报走既有 onCurrentIndexChanged；焦点
    // 跟到新当前项，否则随后 Enter 会点中旧 delegate。
    function _typeAhead(ch) {
        var count = listView.count
        if (count <= 0)
            return
        var now = Date.now()
        if (now - _typeAheadTime > 800)
            _typeAheadBuffer = ""
        _typeAheadTime = now
        _typeAheadBuffer += ch
        var query = _typeAheadBuffer.toLowerCase()
        var repeated = true
        for (var k = 1; k < query.length; k++) {
            if (query[k] !== query[0]) {
                repeated = false
                break
            }
        }
        if (repeated)
            query = query[0]
        var start = listView.currentIndex
        for (var step = 1; step <= count; step++) {
            var i = (start + step) % count
            if (_optionTextAt(i).toLowerCase().indexOf(query) === 0) {
                contextMenu.keyboardNavigation = true
                listView.currentIndex = i
                listView.positionViewAtIndex(i, ListView.Contain)
                if (listView.currentItem)
                    listView.currentItem.forceActiveFocus()
                return
            }
        }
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
                // ADR-837：Alt+Up 选定并关弹窗（与 ADR-835
                // Alt+Down 开弹窗对称）。必须写在这里——
                // 特定键处理器先于通用 onPressed 且默认吞键，
                // 写在 onPressed 里永远等不到（探针实证）。
                if (event.modifiers === Qt.AltModifier) {
                    event.accepted = true
                    if (!event.isAutoRepeat)
                        contextMenu._commitAndClose(0)
                    return
                }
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
            // ADR-837：Tab/Shift+Tab 此前在弹窗内被困（弹窗
            // 不关、焦点不动）；选定高亮、关弹窗、焦点移到
            // ComboBox 的下/上一个 Tab 站。
            Keys.onTabPressed: function(event) {
                event.accepted = true
                if (!event.isAutoRepeat)
                    contextMenu._commitAndClose(1)
            }

            Keys.onBacktabPressed: function(event) {
                event.accepted = true
                if (!event.isAutoRepeat)
                    contextMenu._commitAndClose(-1)
            }

            Keys.onPressed: function(event) {
                // ADR-837：带修饰组合不接管（ADR-835 口径，
                // Shift 只为大写/符号首字母跳转放行；Alt+Up
                // 在 onUpPressed 里处理，见上）。
                if (event.modifiers !== Qt.NoModifier
                        && event.modifiers !== Qt.KeypadModifier
                        && event.modifiers !== Qt.ShiftModifier)
                    return
                var count = listView.count
                if (count <= 0)
                    return
                var page = Math.max(1, Math.floor(
                    listView.height / Math.max(1, height)))
                var target = -1
                if (event.key === Qt.Key_PageDown
                        && event.modifiers !== Qt.ShiftModifier)
                    target = Math.min(count - 1,
                                      listView.currentIndex + page)
                else if (event.key === Qt.Key_PageUp
                        && event.modifiers !== Qt.ShiftModifier)
                    target = Math.max(0, listView.currentIndex - page)
                else if (event.key === Qt.Key_Home
                        && event.modifiers !== Qt.ShiftModifier)
                    target = 0
                else if (event.key === Qt.Key_End
                        && event.modifiers !== Qt.ShiftModifier)
                    target = count - 1
                else if (event.text && event.text.length === 1
                        && event.text > " ") {
                    // ADR-837：首字母/前缀跳转（空格是选定，
                    // 不进缓冲；控制字符 text 非单字或 <= 空格）
                    event.accepted = true
                    contextMenu._typeAhead(event.text)
                    return
                } else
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
