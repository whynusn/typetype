import QtQuick 2.15
import Qt5Compat.GraphicalEffects
import QtQuick.Controls.Basic 2.15
import "../../themes"
import "../../components"

TextField {
    id: root

    property bool frameless: false
    property bool editable: true
    property color primaryColor: Theme.currentTheme.colors.primaryColor
    property bool clearEnabled: true
    // ADR-834：Esc 清空 opt-in（默认关）。搜索框开启后，有词时
    // Esc 清空并吞键（与清除钮同路、去抖随 onTextChanged 恢复
    // 全表），空框时不接管、Esc 继续上行（弹窗里关窗）。表单
    // 字段默认不开，Esc 语义不变。
    property bool escapeClearEnabled: false

    // 用通用 onPressed 而非 onEscapePressed：特定键处理器默认
    // 吞键且 accepted=false 也放行不了（探针实证空框 Esc 关不
    // 了窗）；通用处理器不设 accepted 即继续冒泡。
    Keys.onPressed: function(event) {
        if (event.key === Qt.Key_Escape
                && root.escapeClearEnabled && root.text.length > 0) {
            root.text = ""
            event.accepted = true
            return
        }
        // ADR-840：编辑菜单键盘打开（Shift+F10 / Menu
        // 键，Windows/Linux 上下文菜单惯例）；此前菜单
        // 只有右键一条路且右键还被内层文本盖住打不开。
        // 组合须恰为 Shift+F10 或无修饰 Menu 键。
        if ((event.key === Qt.Key_Menu
                && (event.modifiers === Qt.NoModifier
                    || event.modifiers === Qt.KeypadModifier))
            || (event.key === Qt.Key_F10
                && event.modifiers === Qt.ShiftModifier)) {
            event.accepted = true
            if (!event.isAutoRepeat)
                contextMenu.popupAtCursor()
        }
    }

    selectByMouse: true
    enabled: editable

    // ADR-813（WCAG 2.4.13 焦点外观，AAA）：此前键盘焦点
    // 只有 2px 高的底部主色条，面积远小于 2px 周长带；
    // 与同族 ComboBox 对齐加周长焦点环（仅 Tab/Backtab
    // 显示，鼠标获焦仍只有底边）。frameless 内层框关环，
    // 由外层控件（ComboBox）承载，避免双环。
    FocusIndicator {
        control: root
        active: !root.frameless
    }

    // Menu
    TextInputMenu {
        id: contextMenu
    }

    MouseArea {
        anchors.fill: parent
        // ADR-840：z 抬到内层文本之上——此前 MouseArea
        // 被 contentItem 盖住，右键永远到不了，编辑菜单
        // 鼠标也打不开。只接右键，左键点选/拖选/清除钮
        // 不受影响；坐标用父项相对 mouse.x/y（popup
        // 坐标系），scenePosition 会再叠一层父项偏移。
        z: 1
        acceptedButtons: Qt.RightButton
        propagateComposedEvents: false
        onPressed: (mouse) => {
            if (mouse.button === Qt.RightButton)
                contextMenu.popup(mouse.x, mouse.y)
            mouse.accepted = true
        }

        // 鼠标
        cursorShape: Qt.IBeamCursor
    }

    // 背景 / Background //
    background: Rectangle {
        id: background
        anchors.fill: parent
        radius: Theme.currentTheme.appearance.buttonRadius
        color: frameless ? "transparent" : Theme.currentTheme.colors.controlColor
        clip: true
        border.width: Theme.currentTheme.appearance.borderWidth
        border.color: frameless ? root.activeFocus ? Theme.currentTheme.colors.controlBorderColor : "transparent" :
            Theme.currentTheme.colors.controlBorderColor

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
            color: root.activeFocus ? primaryColor : frameless ? "transparent" : Theme.currentTheme.colors.textControlBorderColor

            Behavior on color { ColorAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
            Behavior on height { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
        }
    }

    Behavior on opacity { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }


    // 字体 / Font //
    font.pixelSize: Theme.currentTheme.typography.bodySize
    font.family: Utils.fontFamily

    selectionColor: Theme.currentTheme.colors.primaryColor
    color: Theme.currentTheme.colors.textColor
    placeholderTextColor: Theme.currentTheme.colors.textSecondaryColor

    leftPadding: 12
    rightPadding: (clearEnabled && clearBtn.visible ? 28 : 12)
    topPadding: 4
    bottomPadding: 7

    // 清空按钮
    Button {
        id: clearBtn
        // ADR-794：纯图标清除钮补读屏名（LOCAL_MODIFICATIONS 14）。
        Accessible.name: qsTr("清除")
        anchors.right: parent.right
        anchors.margins: 4
        anchors.rightMargin: root.rightPadding - width + 2
        anchors.verticalCenter: parent.verticalCenter
        implicitWidth: 26
        // ADR-810：清除钮高 22 < 24 下限，提到 26（框高 31 内）
        implicitHeight: 26
        focusPolicy: Qt.NoFocus
        flat: true
        highlighted: true
        visible: clearEnabled && root.text && root.text.length > 0 && root.activeFocus
        onClicked: parent.text = ""
        contentItem: Icon {
            name: "ic_fluent_dismiss_20_regular"
            size: 14
            color: Theme.currentTheme.colors.textTertialyColor
        }
        radius: Theme.currentTheme.appearance.smallRadius
    }

    // 状态变化
    states: [
        State {
        name: "disabled"
            when: !enabled
            PropertyChanges {  // 禁用时禁止改变属性
                target: background;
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
