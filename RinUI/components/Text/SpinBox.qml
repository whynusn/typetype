import QtQuick 2.15
import Qt5Compat.GraphicalEffects
import QtQuick.Controls.Basic 2.15
import "../../themes"
import "../../components"


SpinBox {
    id: root
    editable: true

    property color primaryColor: Theme.currentTheme.colors.primaryColor

    // ADR-833：QQC SpinBox 原生只有上下单步，PageUp/PageDown
    // 无反应（探针实证：100..100000 步长 1000 的框按 PageUp
    // 值纹丝不动），大范围只能逐格按或打字。翻页键十步
    // （Qt Widgets SpinBox 同口径），两端钳制，值变才发
    // valueModified 与滚轮/增减钮同路。只认无修饰，Alt/Meta
    // 组合不吞留上层；长按连发与上下键同口径。焦点在内层
    // TextInput 时未接受的翻页键冒泡到本体。
    Keys.onPressed: function(event) { _pageStep(event) }

    // ADR-835：QQC SpinBox 原生 Up/Down 无视修饰键——
    // Alt/Ctrl/Shift/Meta+Up 照样步进改值（探针实证），
    // 改值键只认无修饰，带修饰吞键。内层输入框的
    // Ctrl+Left/Right/Home/End 文本导航不碰。
    function _pageStep(event) {
        if (event.key === Qt.Key_Up || event.key === Qt.Key_Down) {
            if (event.modifiers !== Qt.NoModifier
                    && event.modifiers !== Qt.KeypadModifier)
                event.accepted = true
            return
        }
        if (event.key !== Qt.Key_PageUp && event.key !== Qt.Key_PageDown)
            return
        if (event.modifiers !== Qt.NoModifier
                && event.modifiers !== Qt.KeypadModifier)
            return
        event.accepted = true
        if (!root.enabled)
            return
        var delta = (event.key === Qt.Key_PageUp ? 10 : -10) * root.stepSize
        var next = Math.max(root.from, Math.min(root.to, root.value + delta))
        if (next !== root.value) {
            root.value = next
            root.valueModified()
        }
    }

    // ADR-813（WCAG 2.4.13 焦点外观，AAA）：同 TextField——
    // 底部主色条之外补周长焦点环（仅 Tab/Backtab 显示）。
    // 只在数值输入区获焦时亮：增减钮点击获焦时自带
    // Button 焦点环，本体环同亮会成双环。
    FocusIndicator {
        control: root
        active: spinInput.activeFocus
    }

    contentItem: TextInput {
        id: spinInput
        selectByMouse: true
        text: root.textFromValue(root.value, root.locale)
        horizontalAlignment: Qt.AlignLeft
        verticalAlignment: Qt.AlignVCenter

        readOnly: !root.editable
        validator: root.validator
        inputMethodHints: Qt.ImhFormattedNumbersOnly
    }

    implicitWidth: Math.max(contentItem.implicitWidth + upBtn.width + downBtn.width + 8, 124)

    // 背景 / Background //
    background: Rectangle {
        id: background
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.buttonRadius
        color: Theme.currentTheme.colors.controlColor
        clip: true
        border.width: Theme.currentTheme.appearance.borderWidth
        border.color: Theme.currentTheme.colors.controlBorderColor

        layer.enabled: true
        layer.smooth: true
        layer.effect: OpacityMask {
            maskSource: Rectangle {
                width: background.width
                height: background.height
                radius: background.radius
            }
        }

        // 底部指示器 / indicator //
        Rectangle {
            id: indicator
            width: parent.width
            anchors.horizontalCenter: parent.horizontalCenter
            anchors.bottom: parent.bottom
            radius: 999
            height: root.activeFocus ? Theme.currentTheme.appearance.borderWidth * 2 : Theme.currentTheme.appearance.borderWidth
            color: root.activeFocus ? primaryColor : Theme.currentTheme.colors.textControlBorderColor

            Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
            Behavior on height { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
        }
    }

    up.indicator: ToolButton {
        id: upBtn
        // ADR-794：纯图标增减钮补读屏名（LOCAL_MODIFICATIONS 14）。
        Accessible.name: qsTr("增加")
        flat: true
        z: 9
        // ADR-836（本地修改 43）：增减钮不进 Tab 链——一个
        // SpinBox 此前占 3 个停点（内层文本+增加+减少，设置页
        // 实测），键盘步进在内层文本上已有 Up/Down 与翻页键
        // （ADR-833/835）。只去 Tab 停靠，点击步进与读屏名不变。
        activeFocusOnTab: false
        focusPolicy: editable ? Qt.StrongFocus : Qt.NoFocus
        implicitWidth: 32
        implicitHeight: 24
        anchors.top: parent.top
        anchors.right: downBtn.left
        anchors.bottom: parent.bottom
        // ADR-810：锚定后实际高 = 框高32-4-6=22 < 24 下限，
        // 边距收 2/4 后实际高 26（implicitHeight 24 被锚定覆盖，
        // 此前是假达标）。
        anchors.margins: 2
        anchors.bottomMargin: 4
        icon.name: "ic_fluent_chevron_up_20_regular"
        size: 16
        color: Theme.currentTheme.colors.textSecondaryColor
        hoverable: editable
        onClicked: {
            valueModified()
            increase()
        }
    }

    down.indicator: ToolButton {
        id: downBtn
        Accessible.name: qsTr("减少")
        z: 9
        flat: true
        activeFocusOnTab: false
        focusPolicy: editable ? Qt.StrongFocus : Qt.NoFocus
        implicitWidth: 32
        implicitHeight: 24
        anchors.top: parent.top
        anchors.right: parent.right
        anchors.bottom: parent.bottom
        anchors.margins: 2
        anchors.bottomMargin: 4
        icon.name: "ic_fluent_chevron_down_20_regular"
        size: 16
        color: Theme.currentTheme.colors.textSecondaryColor
        hoverable: editable
        onClicked: {
            decrease()
            valueModified()
        }
    }

    leftPadding: 12
    rightPadding: 12
    topPadding: 5
    bottomPadding: 7

    Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }

    // 恢复滚轮调整数值
    WheelHandler {
        id: wheelHandler
        target: root
        onWheel: (event) => {
            if (!root.focus) {
                return; // 如果没有焦点，则不处理滚轮事件
            }
            if (event.angleDelta.y > 0) {
                root.value += root.stepSize;
                valueModified()
            } else if (event.angleDelta.y < 0) {
                root.value -= root.stepSize;
                valueModified()
            }
            event.accepted = true; // 阻止事件继续冒泡
        }
    }

    // 状态变化
    states: [
        State {
        name: "disabled"
            when: !enabled
            PropertyChanges {  // 禁用时禁止改变属性
                target: root;
                opacity: !editable ? 1 : 0.4
            }
        },
        State {
            name: "pressed&focused"
            when: activeFocus
            PropertyChanges {
                target: background;
                color: Theme.currentTheme.colors.controlInputActiveColor
            }
        },
        State {
            name: "hovered"
            when: hovered
            PropertyChanges {
                target: background;
                color: Theme.currentTheme.colors.controlSecondaryColor
            }
        }
    ]
}
