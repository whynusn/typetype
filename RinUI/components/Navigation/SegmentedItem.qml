import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import Qt5Compat.GraphicalEffects
import "../../components"
import "../../themes"

TabButton {
    id: root

    implicitWidth: Math.max(row.implicitWidth + 26 , 40)
    // ADR-820：行高随文字倍率——固定 32 在 150%/200% 时把 tab
    // 文字上下裁切（载文来源条/趋势指标条实测）；100% 时 row
    // 高约 21+11=32，仍为 32 不变。
    implicitHeight: Math.max(32, row.implicitHeight + 11)

    // ADR-792：整组只留一个 Tab 停点（当前选中项），组内靠方向键
    // 移动（TabBar 原生 Left/Right 移焦并选中）。此前每项都进 Tab
    // 链：六来源切换要 Tab 六次才穿过，且焦点落在未选中项时背景
    // 只有 checked/hovered 两态、毫无指示，键盘用户看不见焦点在哪。
    // 焦点环与 Button/CheckBox 同款 FocusIndicator（仅 Tab/Backtab
    // 获焦时显示；方向键获焦时选中态随焦点走，选中填充即锚点）。
    activeFocusOnTab: checked

    FocusIndicator {
        control: root
        radius: Theme.currentTheme.appearance.smallRadius
    }

    // ADR-792：Home/End 直达首/末项（ARIA tabs 惯例；TabBar 原生
    // 只处理 Left/Right，六项组从首项到末项要按五次方向键）。
    Keys.onPressed: function(event) {
        // ADR-835：TabBar 原生 Left/Right 与 TabButton Space
        // 无视修饰键——Ctrl/Alt+Right 直接切页（探针实证
        // 载文来源条逐项右移），Home/End 处理器此前也不查
        // 修饰（Ctrl+Home 直达首项）。切页是改状态，只认
        // 无修饰，带修饰吞键。
        if (event.modifiers !== Qt.NoModifier
                && event.modifiers !== Qt.KeypadModifier) {
            if (event.key === Qt.Key_Left || event.key === Qt.Key_Right
                    || event.key === Qt.Key_Home || event.key === Qt.Key_End
                    || event.key === Qt.Key_Space)
                event.accepted = true
            return
        }
        if (event.key !== Qt.Key_Home && event.key !== Qt.Key_End)
            return
        var bar = root.TabBar.tabBar
        if (!bar || bar.count <= 0)
            return
        var index = event.key === Qt.Key_Home ? 0 : bar.count - 1
        var item = bar.itemAt(index)
        if (!item)
            return
        bar.currentIndex = index
        item.forceActiveFocus()
        event.accepted = true
    }

    background: Rectangle {
        id: background
        anchors.fill: parent

        color: checked ? Theme.currentTheme.colors.controlFillColor :
            hovered ? Theme.currentTheme.colors.subtleSecondaryColor : "transparent"
        radius: Theme.currentTheme.appearance.smallRadius

        border.width: Theme.currentTheme.appearance.borderWidth  // 边框宽度 / Border Width
        border.color: checked ? Theme.currentTheme.colors.dividerBorderColor : "transparent"

        Behavior on scale {
            NumberAnimation {
                duration: Utils.animationDuration(Utils.animationSpeed)
                easing.type: Easing.OutQuart
            }
        }
    }

    Behavior on opacity {
        NumberAnimation {
            duration: Utils.animationDuration(Utils.animationSpeed)
            easing.type: Easing.InOutQuint
        }
    }

    contentItem: Item {
        clip: true
        anchors.fill: parent

        Row {
            id: row
            spacing: 8
            anchors.centerIn: parent
            IconWidget {
                id: iconWidget
                size: icon || source ? text.font.pixelSize * 1.3 : 0  // 图标大小 / Icon Size
                icon: root.icon.name
                source: root.icon.source
                y: 0.25
            }

            Text {
                Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                id: text
                typography: Typography.Body
                text: root.text
                color: Theme.currentTheme.colors.textColor
            }
        }

        Indicator {
            anchors {
                bottom: parent.bottom
                bottomMargin: Theme.currentTheme.appearance.borderWidth
                horizontalCenter: parent.horizontalCenter
            }
            visible: root.checked
            orientation: Qt.Horizontal
        }
    }

    // 状态变化
    states: [
        State {
        name: "disabled"
            when: !enabled
            PropertyChanges {
                target: root
                opacity: 0.65
            }
        },
        State {
            name: "pressed"
            when: pressed
            PropertyChanges {
                target: root;
                opacity: 0.67
            }
            PropertyChanges {
                target: background;
                scale: 0.95
            }
        },
        State {
            name: "hovered"
            when: hovered
            PropertyChanges {
                target: root;
                opacity: 0.875
            }
        }
    ]
}
