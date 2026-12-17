import QtQuick 2.15
import QtQuick.Layouts 2.15
import "../../themes"
import "../../components"


Frame {
    id: infoBar
    property string title: ""
    property string text: ""
    property int severity: Severity.Info
    default property alias customContent: custom.data
    property int timeout: -1
    property int position: 0
    property bool isDynamic: false  // 动态创建
    property bool closable: true  // 显示关闭按钮
    property bool iconVisible: true  // 显示图标
    property bool showCopy: false  // 显示复制按钮（由 AppNotification 使用）
    property string copyText: ""  // 复制按钮要复制的文本
    property real startPosX: {
        switch (position) {
            case Position.TopLeft:
            case Position.BottomLeft:
                return -width / 2;
            case Position.TopRight:
            case Position.BottomRight:
                return width / 2;
            default:
                return 0;
        }
    }

    property real startPosY: 0
    readonly property real endPosX: x


    function _calculateStartPosY() {
        switch (position) {
            case Position.Top:
                return -height / 2 ;
            case Position.Bottom:
                return height / 2 ;
            default:
                return 0;
        }
    }

    function close() {
        exitAnimation.start()
    }

    color: {
        switch (severity) {
            case Severity.Info: return Theme.currentTheme.colors.systemAttentionBackgroundColor;
            case Severity.Success: return Theme.currentTheme.colors.systemSuccessBackgroundColor;
            case Severity.Warning: return Theme.currentTheme.colors.systemCautionBackgroundColor;
            case Severity.Error: return Theme.currentTheme.colors.systemCriticalBackgroundColor;
            default: return Theme.currentTheme.colors.systemNeutralBackgroundColor;
        }
    }

    // width: 200
    Layout.fillWidth: true
    padding: 5
    leftPadding: 15
    hoverable: false
    opacity: 0

    // ADR-814（WCAG 2.2.1 时限）：指针悬停或键盘焦点在通知
    // 内（正读正文 / 正要按复制、关闭、动作按钮）时暂停自动
    // 关闭，离开后重新计满整个时长——此前计时不认悬停与
    // 焦点，读到一半通知自己消失。focus 为真当且仅当本条或
    // 其后代持有键盘焦点（探针实证）。
    HoverHandler {
        id: infoHover
    }

    Timer {
        id: autoCloseTimer
        interval: timeout
        running: timeout >= 0 && !infoHover.hovered && !infoBar.focus
        repeat: false
        onTriggered: {
            // infoBar.visible = false
            // infoBar.destroy()
            exitAnimation.start()
        }
    }

    RowLayout {
        id: main
        anchors.fill: parent
        spacing: 13

        IconWidget {
            id: iconWidget
            Layout.preferredHeight: 38
            Layout.alignment: Qt.AlignTop
            size: 18
            icon: {
                switch (severity) {
                    case Severity.Info: return "ic_fluent_info_20_filled";
                    case Severity.Success: return "ic_fluent_checkmark_circle_20_filled";
                    case Severity.Warning: return "ic_fluent_error_circle_20_filled";
                    case Severity.Error: return "ic_fluent_dismiss_circle_20_filled";
                    default: return "ic_fluent_question_circle_20_filled";
                }
            }
            color: {
                switch (severity) {
                    case Severity.Info: return Theme.currentTheme.colors.systemAttentionColor;
                    case Severity.Success: return Theme.currentTheme.colors.systemSuccessColor;
                    case Severity.Warning: return Theme.currentTheme.colors.systemCautionColor;
                    case Severity.Error: return Theme.currentTheme.colors.systemCriticalColor;
                    default: return Theme.currentTheme.colors.systemNeutralColor;
                }
            }
            visible: iconVisible
        }

        Flow {
            id: flow
            Layout.alignment: Qt.AlignTop
            Layout.fillWidth: true
            Layout.topMargin: 3
            // Layout.bottomMargin: 8
            spacing: bodyText.wrap ? 0 :12

            Text {
                Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                id: titleText
                typography: Typography.BodyStrong
                text: infoBar.title
                topPadding: 6
            }
            Text {
                Accessible.ignored: true // ADR-798：控件内层标签，名字由控件本体承载，避免重复播报
                id: bodyText
                property bool wrap: (
                    (
                        infoBar.width - iconWidget.width - rights.width - custom.width
                        - main.spacing * 5 - infoBar.padding * 2
                    )
                    < implicitWidth
                )
                width: wrap ?
                    parent.width : implicitWidth
                typography: Typography.Body
                text: infoBar.text
                onLinkActivated: Qt.openUrlExternally(link)
                topPadding: wrap? 0 : 6
            }

            Item {
                width: parent.width
                height: bodyText.wrap && custom.children.length > 0 ? 16 : 0
            }
            Row {
                id: custom
                spacing: 6
            }
            Item {
                width: parent.width
                height: bodyText.wrap ? 9 : 0
            }
        }

        RowLayout {
            id: rights
            Layout.alignment: Qt.AlignTop

            ToolButton {
                id: copyButton
                Layout.alignment: Qt.AlignTop
                flat: true
                text: qsTr("复制")
                size: 18
                Layout.preferredWidth: 38
                Layout.preferredHeight: 38
                visible: infoBar.showCopy && infoBar.copyText.length > 0
                onClicked: {
                    if (infoBar.copyText.length > 0 && appBridge) {
                        appBridge.copyToClipboard(infoBar.copyText)
                        copyButton.text = qsTr("已复制")
                        copyResetTimer.start()
                    }
                }
                ToolTip {
                    id: copyTip
                    text: qsTr("Copy")
                    parent: parent
                    visible: parent.hovered || copyTip.hovered
                }
            }

            Timer {
                id: copyResetTimer
                interval: 1600
                onTriggered: copyButton.text = qsTr("复制")
            }

            ToolButton {
                Layout.alignment: Qt.AlignTop
                id: closeButton
                flat: true
                icon.name: "ic_fluent_dismiss_20_regular"
                size: 18
                Layout.preferredWidth: 38
                Layout.preferredHeight: 38
                visible: closable
                // ADR-796（LOCAL_MODIFICATIONS 15）：纯图标关闭钮此前
                // 读屏名为空；获焦也显示提示（delay+!pressed 防提示
                // 在按下/松开间弹出吃掉点击，ADR-793 同款）。
                Accessible.name: qsTr("关闭通知")
                onClicked: {
                    exitAnimation.start()
                    // if (infoBar.isDynamic) {
                    //     infoBar.destroy()
                    // } else {
                    //     infoBar.visible = false
                    // }
                }
                ToolTip {
                    id: closeTip
                    text: qsTr("关闭通知")
                    parent: parent
                    delay: 600
                    visible: (parent.hovered || parent.activeFocus || closeTip.hovered)
                             && !parent.pressed
                }
            }
        }
    }


    // Animations
    Component.onCompleted: {
        startPosY = _calculateStartPosY();
        enterAnimation.start()
    }

    // Behavior on y { NumberAnimation { duration: Utils.animationDuration(Utils.animationSpeed); easing.type: Easing.OutQuint } }
    transform: Translate {
        id: slideTransform
        y: 0
    }

    ParallelAnimation {
        id: enterAnimation

        NumberAnimation{
            target: infoBar
            property: "x"
            from: infoBar.startPosX
            to: infoBar.endPosX
            easing.type: Easing.OutQuart
            duration: Utils.animationDuration(Utils.animationSpeed)
        }
        NumberAnimation {
            target: slideTransform
            property: "y"
            from: infoBar.startPosY
            to: 0
            easing.type: Easing.OutCubic
            duration: Utils.animationDuration(Utils.animationSpeed)
        }
        NumberAnimation{
            target: infoBar
            property: "opacity"
            from: 0
            to: 1
            duration: Utils.animationDuration(Utils.appearanceSpeed)
        }
    }

    SequentialAnimation{
        id: exitAnimation

        ParallelAnimation{
            NumberAnimation{
                target: infoBar
                property: "y"
                to: infoBar.startPosY
                easing.type: Easing.OutQuart
                duration: Utils.animationDuration(Utils.animationSpeed)
                running: false
            }
            NumberAnimation{
                target: infoBar
                property: "opacity"
                from: 1
                to: 0
                duration: Utils.animationDuration(Utils.appearanceSpeed)
            }
        }
        ScriptAction{
            script: {
                if (infoBar.isDynamic) {
                    infoBar.destroy()
                } else {
                    infoBar.visible = false
                    infoBar.opacity = 1
                    infoBar.y = 0
                }
            }
        }
    }
}
