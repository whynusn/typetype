import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI

/**
 * 即时源面板公共骨架（晴发文 / AI 推荐共用）。
 *
 * 承载居中 560 布局、图标/标题/描述、错误行与主操作行；
 * 各来源特有内容（登录状态行、配置摘要卡、未配置引导等）经默认插槽注入。
 * 对外契约：loadRequested 信号 + errorText 属性；配置入口统一跳转设置页。
 */
Frame {
    id: root

    // ---- 输出 ----
    signal loadRequested()  // 主操作触发（由父级接入对应 appBridge 载文入口）

    // 上次加载失败信息（父级在 *LoadFailed 时写入，再次发起时清空）。
    // 载文在 TypingPage 完成，回到本面板时用户需要能看到失败原因。
    property string errorText: ""

    // ---- 骨架文案 ----
    property string icon: ""
    property string title: ""
    property string description: ""

    // ---- 主操作 ----
    // loading 驱动 BusyIndicator 与按钮禁用；actionEnabled 供来源附加前置条件
    // （如 AI 需已配置 API Key）；actionVisible 供来源整体隐藏主操作行
    property bool loading: false
    property string actionText: ""
    property bool actionEnabled: true
    property bool actionVisible: true

    // 来源特有内容插槽（登录状态行 / 配置摘要卡 / 未配置引导）
    default property alias panelContent: contentSlot.data

    // ADR-457（R4 第三遍，H3）：主操作进行中失能的焦点回落目标
    // （"" | "action"）——点下按钮即记目标；加载结束时焦点若仍无家
    // 可归（滑到页面根），才回落到发起处；用户其间已走开 / 载文成功
    // 跳打字页时不抢焦点（ADR-451 I12 同款）。
    property string _focusReturnTarget: ""

    // ADR-457（R4 第三遍，H3）：焦点是否无家可归——activeFocusItem
    // 为空，或落在面板祖先链上（页面根 / 窗口内容根等容器，不是可交互
    // 控件）。SliceStatusBar._focusIsHomeless 同款（ADR-448 I5）。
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

    // ADR-457（R4 第三遍，H3）：加载结束后的焦点回落——目标在位且
    // 按钮已恢复可用时才回按钮；焦点已有去处时不做任何事。
    function _maybeRestoreFocus() {
        if (root._focusReturnTarget === "") return
        root._focusReturnTarget = ""
        if (!root._focusIsHomeless()) return
        if (actionButton.enabled) actionButton.forceActiveFocus()
    }

    onLoadingChanged: {
        if (!root.loading) root._maybeRestoreFocus()
    }

    // 跳转设置页（相对 URL 以本文件位置解析）
    function openSettings() {
        if (Window.window && Window.window.navigationView) {
            Window.window.navigationView.push(Qt.resolvedUrl("../pages/SettingsPage.qml"))
        }
    }

    Layout.fillWidth: true
    Layout.fillHeight: true
    radius: 6
    hoverable: false

    // ---- 内容（居中，最大宽度 560） ----
    ColumnLayout {
        anchors.centerIn: parent
        width: Math.min(parent.width - 32, 560)
        spacing: 12

        IconWidget {
            Layout.alignment: Qt.AlignHCenter
            Layout.preferredWidth: 32
            Layout.preferredHeight: 32
            icon: root.icon
            color: Theme.currentTheme.colors.primaryColor
        }

        Text {
            Layout.alignment: Qt.AlignHCenter
            typography: Typography.Subtitle
            color: Theme.currentTheme.colors.textColor
            text: root.title
        }

        Text {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignHCenter
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: root.description
            // ADR-456（R2）：描述句已删（M2/N2），描述为空时整行收起，
            // 不留空行占位；标题 + 动作按钮 + 配置卡自明来源行为。
            visible: root.description.length > 0
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }

        // ---- 来源特有内容插槽区 ----
        ColumnLayout {
            id: contentSlot
            Layout.fillWidth: true
            spacing: 12
        }

        // ---- 上次失败反馈 ----
        Text {
            Layout.fillWidth: true
            visible: root.errorText.length > 0
            announceOnChange: true
            announcePriority: Accessible.Assertive
            text: root.errorText
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            wrapMode: Text.Wrap
            horizontalAlignment: Text.AlignHCenter
        }

        // ---- 主操作 ----
        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 40
            spacing: 8
            visible: root.actionVisible

            BusyIndicator {
                Accessible.name: qsTr("正在载入%1…").arg(root.title)
                Layout.preferredWidth: 18
                Layout.preferredHeight: 18
                running: root.loading
                visible: running
            }

            Button {
                id: actionButton
                Layout.fillWidth: true
                Layout.preferredHeight: 40
                text: root.actionText
                highlighted: true
                enabled: root.actionEnabled && !root.loading
                onClicked: {
                    // ADR-457（R4 第三遍，H3）：点下即记焦点回落目标；
                    // 加载结束时焦点仍无家可归才回此按钮（见上）。
                    root._focusReturnTarget = "action"
                    root.loadRequested()
                }
            }
        }
    }
}
