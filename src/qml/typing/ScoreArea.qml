// qml/ScoreArea.qml
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

QQC.Pane {
    id: root

    padding: 0
    // ADR-819：胶囊行按可用宽换行（100%×560 用时溢窗 69px、
    // 200%×1024 溢 140px）；高度随行数长，不再钉死 36。
    implicitHeight: Math.max(36, gridLayout.implicitHeight + 8)

    background: Rectangle {
        color: Theme.currentTheme ? Theme.currentTheme.colors.cardColor : Utils.fallbackSurfaceColor
        // 仅上下边线，作为区块分隔
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.top: parent.top
            height: 1
            color: Theme.currentTheme ? Theme.currentTheme.colors.dividerBorderColor : Utils.fallbackSecondaryTextColor
        }
        Rectangle {
            anchors.left: parent.left
            anchors.right: parent.right
            anchors.bottom: parent.bottom
            height: 1
            color: Theme.currentTheme ? Theme.currentTheme.colors.dividerBorderColor : Utils.fallbackSecondaryTextColor
        }
    }

    GridLayout {  // ADR-819
        id: gridLayout
        anchors.fill: parent
        anchors.leftMargin: 20
        anchors.rightMargin: 8
        anchors.topMargin: 4
        anchors.bottomMargin: 4
        columnSpacing: 5
        rowSpacing: 5
        // 每枚胶囊约 102×倍率宽；宽窗 100% 仍 6 列单行不变。
        columns: Math.max(2, Math.min(6,
            Math.floor((root.width - 28) / (102 * Utils.textScale))))

        // ADR-449（R4 第三遍，I8）：6 个成绩 pill 是纯展示——此前是可勾选
        // 的 RoundButton，默认进 Tab 链，每次 Tab 白停 6 次，Space/Enter
        // 还会翻转 checked → highlighted 高亮，无功能、无反馈、无恢复；
        // 现不进 Tab 链、不可勾选。ADR-805：高亮改 highlighted 直给
        // （不再借 checked，读屏不再报「已勾选的按钮」假动作），角色
        // 改 StaticText、名取可见文字，focusPolicy NoFocus 鼠标点
        // 也不抢焦点——纯展示就只报数值。
        PillButton {
            id: typeSpeed
            text: qsTr("速度: %1").arg(appBridge ? appBridge.typeSpeed.toFixed(2) : "0.00")
            highlighted: true
            activeFocusOnTab: false
            checkable: false
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            Layout.alignment: Qt.AlignVCenter
        }
        PillButton {
            id: keyStroke
            text: qsTr("击键: %1").arg(appBridge ? appBridge.keyStroke.toFixed(2) : "0.00")
            highlighted: true
            activeFocusOnTab: false
            checkable: false
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            Layout.alignment: Qt.AlignVCenter
        }
        PillButton {
            id: codeLength
            text: qsTr("码长: %1").arg(appBridge ? appBridge.codeLength.toFixed(2) : "0.00")
            highlighted: true
            activeFocusOnTab: false
            checkable: false
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            Layout.alignment: Qt.AlignVCenter
        }
        PillButton {
            id: keyAccuracy
            text: qsTr("键准: %1").arg(appBridge ? appBridge.keyAccuracy.toFixed(1) : "0.0")
            highlighted: true
            activeFocusOnTab: false
            checkable: false
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            Layout.alignment: Qt.AlignVCenter
        }
        PillButton {
            id: charNum
            text: qsTr("字数: %1").arg(appBridge ? appBridge.charNum : 0)
            highlighted: true
            activeFocusOnTab: false
            checkable: false
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            Layout.alignment: Qt.AlignVCenter
        }
        PillButton {
            id: totalTime
            text: qsTr("用时: %1").arg(appBridge ? appBridge.totalTime.toFixed(2) : "0.00")
            highlighted: true
            activeFocusOnTab: false
            checkable: false
            focusPolicy: Qt.NoFocus
            Accessible.role: Accessible.StaticText
            Accessible.name: text
            Layout.alignment: Qt.AlignVCenter
        }
    }
}
