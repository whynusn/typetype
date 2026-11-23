import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI

// 可折叠文本信息卡（footer 模式），展示标题、ID、字数与内容预览
Frame {
    id: root
    objectName: "textInfoCard"

    property string title: ""
    property var textId: null
    property int charCount: 0
    property string content: ""
    property string sourceIcon: "ic_fluent_document_text_20_filled"

    visible: title.length > 0

    // ADR-449（R4 第三遍，I4）：卡片整体进 Tab 链——此前展开 / 折叠是
    // 整卡 MouseArea 独占，键盘打不开卡片，也就够不到「复制预览」按钮；
    // 现 Enter/Space 与鼠标同入口翻 _expanded，焦点环 2px 主色描边。
    activeFocusOnTab: true
    Keys.onReturnPressed: function(event) { _toggleExpanded(); event.accepted = true }
    Keys.onEnterPressed: function(event) { _toggleExpanded(); event.accepted = true }
    Keys.onSpacePressed: function(event) { _toggleExpanded(); event.accepted = true }

    function _toggleExpanded() {
        if (root.content.length > 0)
            root._expanded = !root._expanded
    }

    // 折叠高度 80，展开时根据内容
    property bool _expanded: false

    Layout.fillWidth: true
    Layout.preferredHeight: visible ? (_expanded && content.length > 0 ? Math.min(textContentArea.implicitHeight + 16, 350) : 80) : 0
    radius: 8
    hoverable: false

    // 点击展开/折叠
    MouseArea {
        anchors.fill: parent
        hoverEnabled: true
        cursorShape: Qt.PointingHandCursor
        onClicked: {
            // ADR-449（R4 第三遍，I4）：鼠标点卡同步键盘焦点（ADR-439 同款），
            // 点后 Enter/Space 从当前展开态继续翻。
            root.forceActiveFocus()
            root._toggleExpanded()
        }
    }

    ColumnLayout {
        id: textContentArea
        anchors.fill: parent
        anchors.leftMargin: 16
        anchors.rightMargin: 16
        anchors.topMargin: 8
        anchors.bottomMargin: 8
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 40
            spacing: 12

            IconWidget {
                Layout.preferredWidth: 24
                Layout.preferredHeight: 24
                Layout.alignment: Qt.AlignVCenter
                icon: root.sourceIcon
                color: Theme.currentTheme.colors.primaryColor
            }

            Text {
                Layout.fillWidth: true
                Layout.alignment: Qt.AlignVCenter
                typography: Typography.BodyStrong
                text: root.title
                elide: Text.ElideRight
            }

            Text {
                Layout.alignment: Qt.AlignVCenter
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: {
                    var parts = []
                    if (root.textId !== null && root.textId !== undefined && root.textId !== "")
                        parts.push("ID: " + root.textId)
                    parts.push(root.charCount + "字")
                    return parts.join(" · ")
                }
            }

            IconWidget {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20
                Layout.alignment: Qt.AlignVCenter
                icon: root._expanded ? "ic_fluent_chevron_up_20_regular" : "ic_fluent_chevron_down_20_regular"
                color: Theme.currentTheme.colors.textSecondaryColor
                visible: root.content.length > 0
            }

            ToolButton {
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                Layout.alignment: Qt.AlignVCenter
                icon.name: "ic_fluent_copy_20_regular"
                size: 16
                flat: true
                visible: root._expanded && root.content.length > 0
                onClicked: {
                    if (root.content.length > 0 && appBridge) {
                        appBridge.copyToClipboard(root.content)
                        if (Window.window && Window.window.appNotificationManager) {
                            var msg = root.content.length >= 1000
                                ? qsTr("已复制预览内容（前 1000 字），全文过长请在载文后直接跟打")
                                : qsTr("已复制到剪贴板")
                            Window.window.appNotificationManager.show(
                                Severity.Success, "", msg, 3000)
                        }
                    }
                }
                ToolTip {
                    text: root.content.length >= 1000 ? qsTr("复制预览（前 1000 字）") : qsTr("复制预览")
                    parent: parent
                    visible: parent.hovered
                }
            }
        }

        // 文本内容（展开时显示）
        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: root._expanded && root.content.length > 0 ? Math.min(textContentText.implicitHeight + 16, 250) : 0
            color: Theme.currentTheme.colors.subtleColor
            radius: 4
            visible: root._expanded && root.content.length > 0
            clip: true

            Flickable {
                anchors.fill: parent
                anchors.margins: 8
                contentWidth: width
                contentHeight: textContentText.implicitHeight
                clip: true

                Text {
                    id: textContentText
                    width: parent.width
                    typography: Typography.Body
                    text: root.content
                    wrapMode: Text.Wrap
                }

                QQC.ScrollBar.vertical: ScrollBar {
                    policy: ScrollBar.AsNeeded
                }
            }
        }

        // 提示文字（折叠时显示）
        Text {
            Layout.fillWidth: true
            Layout.preferredHeight: 20
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
            text: qsTr("点击展开查看全文")
            visible: !root._expanded && root.content.length > 0
            verticalAlignment: Text.AlignVCenter
        }
    }

    // ADR-449（R4 第三遍，I4）：键盘焦点环（ADR-439 同款）——纯 Rectangle
    // 不拦截鼠标，点按仍落在下方 MouseArea。
    Rectangle {
        anchors.fill: parent
        anchors.margins: 1
        color: "transparent"
        border.width: 2
        border.color: Theme.currentTheme.colors.primaryColor
        radius: 8
        visible: root.activeFocus
    }

}
