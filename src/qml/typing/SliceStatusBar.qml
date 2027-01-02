// SliceStatusBar.qml — 跟打页分段状态条（分片模式下的段信息 + 段间导航）
// 从 TypingPage.qml 抽出：只负责展示与发信号，不直接碰 appBridge；
// 段切换动作由调用方（TypingPage）接信号后转发给 appBridge。
// 可见性与外层 Layout 由调用方控制（与 ScoreArea 等 typing 组件一致）。
import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI

Rectangle {
    id: root
    objectName: "sliceStatusBar"

    // 展示属性（调用方从 TypingSliceStatus 派生后传入）
    property string primaryText: ""
    property string secondaryText: ""
    property string criteriaText: ""
    property int passCount: 0
    property bool sliceMode: false
    property int sliceIndex: 0
    property int totalSliceCount: 0

    // 段间导航请求（调用方接信号后调用 appBridge 对应方法）
    signal prevSliceRequested
    signal randomSliceRequested
    signal nextSliceRequested
    // ADR-791：任一导航按钮获焦时发出，调用方据此把状态条
    // 滚回视口（根为 Rectangle，感知不到内部焦点）。
    signal focusEntered

    // ADR-448（R4 第三遍，I5）：导航按钮禁用时焦点回落——焦点正落在其上
    // 的按钮被禁用时，把焦点交给仍可用的导航按钮（顺序：下一段 → 上一段
    // → 随机段；都不行时不抢焦点，由调用方决定去向）。
    function _focusNextNavButton(fromButton) {
        if (fromButton !== nextSliceButton && nextSliceButton.enabled) {
            nextSliceButton.forceActiveFocus()
            return
        }
        if (fromButton !== prevSliceButton && prevSliceButton.enabled) {
            prevSliceButton.forceActiveFocus()
            return
        }
        if (fromButton !== randomSliceButton && randomSliceButton.enabled)
            randomSliceButton.forceActiveFocus()
    }

    // ADR-448（R4 第三遍，I5 修正）：失能瞬间 Qt 已先清掉按钮焦点——
    // onEnabledChanged 里 live 的 activeFocus 恒为 false（实测探针：
    // 点「上一段」回第 1 段，焦点先于 onEnabledChanged 被清掉），所以
    // 交接不能在失能当下看 activeFocus。改成下一帧再判：焦点若仍落在
    // 状态条的祖先上（含页面根 QQuickRootItem "Main"，即无家可归），
    // 才回落到仍可用的导航按钮；焦点已有去处（用户已走开 / 在输入区 /
    // 在对话框里）时不抢；按钮其间又恢复可用时焦点回它。
    function _refocusAfterDisable(fromButton) {
        if (fromButton.enabled) {
            fromButton.forceActiveFocus()
            return
        }
        if (!root._focusIsHomeless()) return
        root._focusNextNavButton(fromButton)
    }

    // 焦点是否无家可归：activeFocusItem 为空，或落在状态条的祖先链上
    // （页面根 / 窗口内容根等容器，不是可交互控件）。
    function _focusIsHomeless() {
        var win = Window.window
        if (!win) return false
        var item = win.activeFocusItem
        if (!item) return true
        var node = root.parent
        while (node) {
            if (node === item) return true
            node = node.parent
        }
        return false
    }

    radius: 8
    color: Theme.currentTheme ? Theme.currentTheme.colors.cardColor : Utils.fallbackSurfaceColor
    border.color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : Utils.fallbackPrimaryColor
    border.width: 1

    RowLayout {
        anchors.fill: parent
        anchors.leftMargin: 12
        anchors.rightMargin: 12
        spacing: 10

        Rectangle {
            Layout.preferredWidth: 22
            Layout.preferredHeight: 22
            radius: Utils.radiusCard
            color: Theme.currentTheme ? Theme.currentTheme.colors.primaryColor + "20" : Utils.fallbackPrimaryColor + "20"

            Text {
                anchors.centerIn: parent
                text: qsTr("段")
                typography: Typography.Caption
                font.bold: true
                color: Theme.currentTheme ? Theme.currentTheme.colors.textAccentColor : Utils.fallbackPrimaryColor
            }
        }

        Column {
            Layout.fillWidth: true
            spacing: 1

            Text {
                text: root.primaryText
                typography: Typography.BodyStrong
                font.bold: true
                color: Theme.currentTheme ? Theme.currentTheme.colors.textColor : Utils.fallbackTextColor
            }

            Text {
                text: root.secondaryText
                typography: Typography.Caption
                color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
                visible: root.secondaryText.length > 0
            }
        }

        Text {
            text: root.criteriaText
            typography: Typography.Caption
            color: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : Utils.fallbackSecondaryTextColor
            visible: root.criteriaText.length > 0
        }

        Text {
            text: "达标次数: " + root.passCount
            typography: Typography.Body
            font.bold: true
            color: Theme.currentTheme ? Theme.currentTheme.colors.textAccentColor : Utils.fallbackPrimaryColor
            visible: root.sliceMode
        }

        Item {
            Layout.fillWidth: true
        }

        // S32（ADR-447）：快捷键后缀即发现机制——手动换段说明弹窗已删，
        // Ctrl+O/P/R 的去向改由这三个按钮表达（同工具栏 [C^D] 等）。
        // ADR-448（R4 第三遍，I5）：只禁用不消失——到首段 / 末段按钮直接
        // 消失时焦点滑到页面根（ADR-439 I4 同款）；禁用态仍占位，焦点在
        // 其上的按钮被禁用时回落到仍可用的导航按钮（见 _focusNextNavButton）。
        Button {
            id: prevSliceButton
            text: "\u2190 " + qsTr("上一段[C^O]")
            enabled: root.sliceIndex > 1
            onEnabledChanged: {
                if (!enabled) Qt.callLater(function() { root._refocusAfterDisable(prevSliceButton) })
            }
            onActiveFocusChanged: {
                if (activeFocus) root.focusEntered()
            }
            onClicked: root.prevSliceRequested()
        }

        Button {
            id: randomSliceButton
            text: qsTr("随机段[C^R]")
            enabled: root.sliceMode
            onEnabledChanged: {
                if (!enabled) Qt.callLater(function() { root._refocusAfterDisable(randomSliceButton) })
            }
            onActiveFocusChanged: {
                if (activeFocus) root.focusEntered()
            }
            onClicked: root.randomSliceRequested()
        }

        Button {
            id: nextSliceButton
            text: qsTr("下一段[C^P]") + " \u2192"
            enabled: root.sliceIndex < root.totalSliceCount
            onEnabledChanged: {
                if (!enabled) Qt.callLater(function() { root._refocusAfterDisable(nextSliceButton) })
            }
            onActiveFocusChanged: {
                if (activeFocus) root.focusEntered()
            }
            onClicked: root.nextSliceRequested()
        }
    }
}
