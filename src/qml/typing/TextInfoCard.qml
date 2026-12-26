import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI
import "../helpers/FocusScroll.js" as FocusScroll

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
    // ADR-804：卡片是 Tab 站 + Enter/Space 翻展开态，此前读屏
    // 接口是无名 Border，获焦静默、展开态只在 chevron 图标里。
    // 名取标题，字数与展开态进 description；无 expanded 属性
    // （ADR-802 实证），展开态同时走 checkable/checked。
    // 无内容时翻不动，不报 checkable 免得读屏许诺假动作。
    Accessible.role: Accessible.Button
    Accessible.name: root.title
    Accessible.description: root.content.length > 0
        ? qsTr("%1字，%2").arg(root.charCount)
            .arg(root._expanded ? qsTr("已展开") : qsTr("已折叠"))
        : qsTr("%1字").arg(root.charCount)
    Accessible.checkable: root.content.length > 0
    Accessible.checked: root.content.length > 0 && root._expanded
    // ADR-839：Button 角色向读屏宣告 Press 动作，此前无处理器，
    // 读屏激活（VO+Space/NVDA Enter）按下去毫无反应（探针实证
    // actionNames 有 Press、展开态纹丝不动）。Press/Toggle 与
    // Enter/Space/鼠标同入口翻展开。ADR-908：无内容时也翻
    // （预览异步未到先记展开意图，见 _toggleExpanded），
    // checkable 仍只在有内容时宣告，不许诺假动作。
    Accessible.onPressAction: root._toggleExpanded()
    Accessible.onToggleAction: root._toggleExpanded()
    Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _toggleExpanded(); event.accepted = true }
    Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _toggleExpanded(); event.accepted = true }
    Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _toggleExpanded(); event.accepted = true }

    function _toggleExpanded() {
        // ADR-908：预览内容异步到达（选中先写标题、content
        // 后到），此前 content 为空时翻转被守卫吞掉——慢机器
        // 上选中后立刻 Space/点击毫无反应，内容到了也不展开
        // （PR #55 macOS CI 场景实证）。展开意图先记下：高度/
        // 内容区/复制钮的可见绑定都自带 content.length > 0，
        // 内容到达即按意图展开；内容永不到达（预览失败）时
        // 无任何视觉变化，chevron 与 Accessible.checkable
        // 仍只在有内容时出现，不许诺假动作。展开态本就不随
        // 选中项重置（换一篇仍保持），待展开与之同口径。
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
                        // ADR-639：复制真落地才报成功。
                        var copied = appBridge.copyToClipboard(root.content)
                        if (Window.window && Window.window.appNotificationManager) {
                            var msg = !copied ? qsTr("复制失败")
                                : root.content.length >= 1000
                                ? qsTr("已复制预览内容（前 1000 字），全文过长请在载文后直接跟打")
                                : qsTr("已复制到剪贴板")
                            Window.window.appNotificationManager.show(
                                copied ? Severity.Success : Severity.Warning,
                                "", msg, 3000)
                        }
                    }
                }
                Accessible.name: root.content.length >= 1000 ? qsTr("复制预览（前 1000 字）") : qsTr("复制预览")
                ToolTip {
                    id: copyPreviewTip
                    text: root.content.length >= 1000 ? qsTr("复制预览（前 1000 字）") : qsTr("复制预览")
                    parent: parent
                    delay: 600
                    visible: (parent.hovered || parent.activeFocus || copyPreviewTip.hovered) && !parent.pressed
                }
            }
        }

        // 文本内容（展开时显示）
        Rectangle {
            // 命名关键交互节点：自动化验收（tools/ui_probe）靠 objectName 稳定
            // 指认展开内容区（ADR-627：折叠提示删后，场景断言展开态改走本节点）。
            objectName: "textInfoContent"
            Layout.fillWidth: true
            Layout.preferredHeight: root._expanded && root.content.length > 0 ? Math.min(textContentText.implicitHeight + 16, 250) : 0
            color: Theme.currentTheme.colors.subtleColor
            radius: 4
            visible: root._expanded && root.content.length > 0
            clip: true

            Flickable {
                id: previewFlickable
                objectName: "textInfoPreviewFlickable"
                anchors.fill: parent
                anchors.margins: 8
                contentWidth: width
                contentHeight: textContentText.implicitHeight
                clip: true

                // ADR-791：长预览键盘可滚——此前展开区只有滚轮/拖
                // 滚动条一条鼠标路径，方向键无人接、Tab 也到不了
                // （探针实证 PageDown/End 后 contentY 纹丝不动）。
                // 只在真溢出时进 Tab 链，内容装得下不添空站；
                // 上/下小步、PageUp/PageDown 翻页、Home/End 到
                // 两端，几何走 FocusScroll 单点钳制。Enter/Space
                // 不接，冒泡回卡片仍是展开/折叠。
                activeFocusOnTab: contentHeight > height
                // ADR-804：溢出时是 Tab 站，此前无读屏接口、获焦
                // 静默；名报清这是可滚的预览区，正文仍由内层
                // Text 的 StaticText 承载，不重复。
                Accessible.role: Accessible.Pane
                Accessible.name: qsTr("文本预览")
                // ADR-839：读屏滚动动作与键盘滚动同路（几何仍走
                // FocusScroll 单点钳制）；此前预览区对读屏只有名，
                // Scroll/翻页动作无处理器。
                function _scrollBy(action) {
                    previewFlickable.contentY = FocusScroll.keyScrollY(
                        action, previewFlickable.contentY,
                        previewFlickable.height,
                        previewFlickable.contentHeight)
                }
                Accessible.onScrollUpAction: _scrollBy("up")
                Accessible.onScrollDownAction: _scrollBy("down")
                Accessible.onPreviousPageAction: _scrollBy("pageUp")
                Accessible.onNextPageAction: _scrollBy("pageDown")
                Keys.onPressed: function(event) {
                    if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                    var action = ""
                    if (event.key === Qt.Key_Up) action = "up"
                    else if (event.key === Qt.Key_Down) action = "down"
                    else if (event.key === Qt.Key_PageUp) action = "pageUp"
                    else if (event.key === Qt.Key_PageDown) action = "pageDown"
                    else if (event.key === Qt.Key_Home) action = "home"
                    else if (event.key === Qt.Key_End) action = "end"
                    if (action === "")
                        return
                    _scrollBy(action)
                    event.accepted = true
                }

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

            // ADR-791：预览区焦点环（ADR-449 卡片环同款）——纯
            // Rectangle 不拦截鼠标，描在内容区内沿不推布局。
            Rectangle {
                anchors.fill: parent
                anchors.margins: 1
                color: "transparent"
                border.width: 2
                border.color: Theme.currentTheme.colors.primaryColor
                radius: 4
                visible: previewFlickable.activeFocus
            }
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
