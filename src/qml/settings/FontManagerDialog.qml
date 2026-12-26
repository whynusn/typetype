import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI
import "../components"
import "../helpers/FocusScroll.js" as FocusScroll

// 阅读字体管理对话框：列出已装字体、切换当前字体、删除/添加自定义字体。
// 字体模型与选中索引由外观区块组件持有（单一事实源），选中经 fontSelected 信号回写。
Dialog {
    id: root
    objectName: "fontManagerDialog"
    title: qsTr("管理阅读字体")
    modal: true
    standardButtons: Dialog.Close
    // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
    // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
    focus: true
    // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
    // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
    // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
    closePolicy: QQC.Popup.CloseOnEscape
    // ADR-821：宽随倍率、overlay 留边（100% 仍 420）；此前固定 420，
    // 200% 时内容隐式宽 580 溢出弹窗 184px 被裁。
    width: Math.min(420 * Utils.textScale,
                    Math.max(300, (QQC.Overlay.overlay
                                   ? QQC.Overlay.overlay.width : 444) - 24))

    property var fontModel
    property int selectedFontIndex: -1
    // ADR-630：字体失败文案由 AppearanceSection 供给（单一事实源）——
    // 对话框模态时卡下错误行被遮，增删失败必须在框内可见；同时
    // 门控空态：加载失败且模型为空时不显示「暂无字体」冒充真空。
    property string fontErrorMessage: ""

    // ADR-451（R4 第三遍，I13）：进行中的删除（字体名）——此前标志挂在
    // delegate 自身的 _deleting 上，点下置真后全仓无人清回 false：删除
    // 失败时（onFontRemoved(success=false) 只触发 loadFonts，模型不变、
    // delegate 不销毁）按钮永久禁用，只能关对话框重开。标志改挂对话框
    // 级，删除回包（成功 / 失败两路）由 AppearanceSection 调
    // notifyFontRemoved() 清掉；成功时 delegate 随模型重建销毁、焦点
    // 滑到对话框根，焦点回列表。
    property string _deletingFontName: ""

    // ADR-812：待确认删除的字体（名 + 可见标签）——删除是 unlink
    // 本机字体文件（含同主干双份，ADR-686），不可撤销；行内按钮与
    // Delete 键都不再直删，先经确认弹窗（与订阅/文章/明细删除同
    // 口径，WCAG 3.3.4 错误预防）。确认后才置 _deletingFontName
    // 并调 removeFont；取消/Esc 清待确认、焦点回字体列表。
    property string _pendingDeleteFontName: ""
    property string _pendingDeleteFontLabel: ""

    function _requestDeleteFont(name, label) {
        if (!appBridge || typeof name !== "string" || name.length === 0)
            return
        root._pendingDeleteFontName = name
        root._pendingDeleteFontLabel =
            typeof label === "string" && label.length > 0 ? label : name
        deleteFontConfirmDialog.open()
    }

    // ADR-451（R4 第三遍，I13）：删除回包处理——成功 / 失败两路清进行
    // 中标志；对话框还开着时焦点回字体列表（删除按钮失能瞬间焦点已滑
    // 走；失败时按钮恢复可用，成功时 delegate 已销毁）。
    function notifyFontRemoved() {
        root._deletingFontName = ""
        if (!root.visible) return
        if (fontListView.count > 0)
            fontListView.forceActiveFocus()
    }

    signal fontSelected(int index, string filePath)

    ColumnLayout {
        Layout.fillWidth: true
        spacing: 12
        // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
        // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
        // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
        Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root.close(); event.accepted = true }

        // S57（ADR-447）：删「当前字体：」前缀——当前字体由下方选中行
        // 的 3px 主色条 + 加粗标签表达；未选时本行只显示「未选择」。
        Text {
            objectName: "selectedFontLabel"
            text: {
                if (root.fontModel && root.selectedFontIndex >= 0 && root.selectedFontIndex < root.fontModel.count) {
                    var item = root.fontModel.get(root.selectedFontIndex);
                    return item && typeof item.label === "string" ? item.label : qsTr("未选择");
                }
                return qsTr("未选择");
            }
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
            // ADR-821：长字体名省略不撑列（此前整行溢出弹窗）。
            Layout.fillWidth: true
            Layout.minimumWidth: 0
            wrapMode: Text.NoWrap
            elide: Text.ElideRight
        }

        Rectangle {
            Layout.fillWidth: true
            height: 1
            color: Theme.currentTheme.colors.dividerBorderColor
            visible: root.fontModel ? root.fontModel.count > 0 : false
        }

        // ADR-448（R4 第三遍，I2）：字体列表改 ListView——键盘用户不用鼠标
        // 也能选字体：列表整体进 Tab 链（ADR-439 同款），上下键移焦点行、
        // Enter/Space 选中当前行、Delete 删当前行（与行内删除按钮同入口）；
        // 焦点环 2px 主色描边，只在列表获焦时显示，与「当前字体」选中态
        // （3px 主色条 + 加粗）分离；行内删除按钮不进 Tab 链（键盘走 Delete 键）。
        ListView {
            id: fontListView
            objectName: "fontListView"
            Layout.fillWidth: true
            // ADR-821：列表高三重上限——行数、280×倍率、overlay 高 45%
            // （200%×700 窗此前弹窗高 674，矮窗 Close 出屏）。
            Layout.preferredHeight: Math.min(
                (root.fontModel ? root.fontModel.count : 0) * 40 * Utils.textScale + 4,
                280 * Utils.textScale,
                QQC.Overlay.overlay ? QQC.Overlay.overlay.height * 0.45
                                    : 280 * Utils.textScale)
            clip: true
            spacing: 2
            visible: root.fontModel ? root.fontModel.count > 0 : false
            model: root.fontModel
            QQC.ScrollBar.vertical: QQC.ScrollBar { policy: QQC.ScrollBar.AsNeeded }

            keyNavigationEnabled: true
            activeFocusOnTab: true
            Accessible.name: qsTr("字体列表")
            // ADR-797：键盘移行播报行名——焦点在列表本体、行内
            // Text 不在无障碍树，不播报读屏用户不知道移到了哪行；
            // 鼠标点行先设 currentIndex 后 forceActiveFocus，未获焦
            // 时不播。获焦时已有焦点行也播一次（Tab 进列表定位）。
            onCurrentIndexChanged: {
                if (activeFocus && currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            onActiveFocusChanged: {
                if (!activeFocus) return
                if (fontListView.currentIndex < 0 && fontListView.count > 0)
                    fontListView.currentIndex = 0
                else if (currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            // ADR-789：模型在获焦后才到/重建时同样补焦点行。
            onCountChanged: {
                if (activeFocus && fontListView.currentIndex < 0 && fontListView.count > 0)
                    fontListView.currentIndex = 0
            }
            // Enter/Space：选中当前行；Delete：删当前行（内置字体跳过）；
            // 上下键留给 keyNavigationEnabled，不另接。
            // ADR-838：选中/删除只认无修饰（Ctrl/Shift+Delete 此前
            // 照样删字体）。
            Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }
            Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }
            Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }
            Keys.onDeletePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _deleteCurrentRow(); event.accepted = true }
            // ADR-829：PageUp/PageDown 翻页、Home/End 首末行
            // （keyNavigationEnabled 只接上下单步）。
            Keys.onPressed: function(event) {
                FocusScroll.handleListNavKey(fontListView, event, ListView.Contain)
            }

            function _selectCurrentRow() {
                if (currentIndex < 0 || currentIndex >= count) return
                var item = model.get(currentIndex)
                if (item && typeof item.filePath === "string")
                    root.fontSelected(currentIndex, item.filePath)
            }

            function _deleteCurrentRow() {
                var item = currentItem
                if (!item || item.fontIsBundled === true) return
                // ADR-812：Delete 键只打开确认弹窗，不直删。
                root._requestDeleteFont(item.fontName, item.fontLabel)
            }

            delegate: Rectangle {
                id: fontDlgDelegate
                property int fontIndex: index
                property string fontName: typeof model.name === "string" ? model.name : ""
                property string fontFilePath: typeof model.filePath === "string" ? model.filePath : ""
                property string fontLabel: typeof model.label === "string" ? model.label : ""
                property bool fontIsBundled: model.isBundled === true
                property bool _highlighted: false
                // ADR-448（R4 第三遍，I2）：键盘焦点态（ADR-439 同款）。
                readonly property bool rowFocused:
                    ListView.isCurrentItem && fontListView.activeFocus

                width: fontListView.width
                height: 40 * Utils.textScale
                // ADR-797：行名取可见字体标签；selected 是「当前字体」
                // （主色条 + 加粗的视觉选中态），不是键盘焦点行。
                Accessible.role: Accessible.ListItem
                Accessible.name: fontDlgDelegate.fontIndex === root.selectedFontIndex
                    ? qsTr("%1，当前字体").arg(fontDlgDelegate.fontLabel)
                    : fontDlgDelegate.fontLabel
                Accessible.selectable: true
                Accessible.selected:
                    fontDlgDelegate.fontIndex === root.selectedFontIndex
                // ADR-839：读屏 Press 与 Enter/Space/点行同义
                // （选中该字体）；先同步焦点行再选中。
                Accessible.onPressAction: {
                    fontListView.currentIndex = fontDlgDelegate.fontIndex
                    root.fontSelected(fontDlgDelegate.fontIndex,
                                      fontDlgDelegate.fontFilePath)
                }
                radius: 4
                color: _highlighted
                    ? Theme.currentTheme.colors.subtleSecondaryColor
                    : "transparent"

                Behavior on color {
                    ColorAnimation {
                        duration: Utils.animationDuration(Utils.appearanceSpeed)
                        easing.type: Easing.InOutQuart
                    }
                }

                MouseArea {
                    anchors.fill: parent
                    hoverEnabled: true
                    // ADR-448（R4 第三遍，I2）：鼠标点行同步键盘焦点行，点后
                    // 方向键从该行继续走（ADR-439 同款）。
                    onClicked: {
                        fontListView.currentIndex = fontDlgDelegate.fontIndex
                        fontListView.forceActiveFocus()
                        root.fontSelected(fontDlgDelegate.fontIndex, fontDlgDelegate.fontFilePath)
                    }
                    onEntered: fontDlgDelegate._highlighted = true
                    onExited: fontDlgDelegate._highlighted = false
                }

                RowLayout {
                    anchors.fill: parent
                    anchors.leftMargin: 8
                    anchors.rightMargin: 8
                    spacing: 8

                    Rectangle {
                        width: 3
                        height: 14 * Utils.textScale
                        radius: Utils.radiusSmall
                        color: Theme.currentTheme.colors.primaryColor
                        visible: fontDlgDelegate.fontIndex === root.selectedFontIndex
                    }

                    Text {
                        text: fontDlgDelegate.fontLabel
                        typography: Typography.Body
                        font.bold: fontDlgDelegate.fontIndex === root.selectedFontIndex
                        wrapMode: Text.NoWrap
                        elide: Text.ElideRight
                        Layout.fillWidth: true
                        Layout.minimumWidth: 0
                    }

                    ToolButton {
                        flat: true
                        icon.name: "ic_fluent_delete_20_regular"
                        visible: !fontDlgDelegate.fontIsBundled
                        enabled: root._deletingFontName !== fontDlgDelegate.fontName
                        // ADR-448（R4 第三遍，I2）：行内删除按钮不进 Tab 链，
                        // 键盘删字体走焦点行的 Delete 键（_deleteCurrentRow）。
                        activeFocusOnTab: false
                        onClicked: root._requestDeleteFont(
                            fontDlgDelegate.fontName,
                            fontDlgDelegate.fontLabel)
                        // ADR-812：行名带字体标签——多行同名「删除此
                        // 字体」读屏/语音控制分不清删的是哪一行。
                        Accessible.name: qsTr("删除字体「%1」")
                            .arg(fontDlgDelegate.fontLabel)
                        ToolTip {
                            id: deleteFontTip
                            text: qsTr("删除此字体")
                            delay: 600
                            // ADR-812：parent. 前缀——裸 hovered 在
                            // ToolTip 作用域解析不到（探针 ReferenceError，
                            // 提示从未显示），与全仓其余 ToolTip 同款。
                            visible: (parent.hovered || parent.activeFocus || deleteFontTip.hovered) && !parent.pressed
                        }
                    }
                }

                // ADR-448（R4 第三遍，I2）：键盘焦点环（ADR-439 同款）；
                // 纯 Rectangle 不拦截鼠标，点按仍落在下方 MouseArea。
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    color: "transparent"
                    border.width: 2
                    border.color: Theme.currentTheme.colors.primaryColor
                    radius: 4
                    visible: fontDlgDelegate.rowFocused
                }
            }
        }

        // ADR-630：框内错误行（ADR-471 同款）；无错误整行收起。
        Text {
            objectName: "fontDialogErrorText"
            Layout.fillWidth: true
            visible: root.fontErrorMessage.length > 0
            announceOnChange: true
            announcePriority: Accessible.Assertive
            text: root.fontErrorMessage
            typography: Typography.Caption
            color: Theme.currentTheme.colors.systemCriticalColor
            wrapMode: Text.Wrap
        }

        EmptyState {
            text: qsTr("暂无字体")
            // ADR-630：空态只认无失败的真空，失败时由错误行说明。
            visible: (!root.fontModel || root.fontModel.count === 0)
                && root.fontErrorMessage.length === 0
            Layout.fillWidth: true
        }

        Button {
            text: qsTr("添加字体")
            icon.name: "ic_fluent_add_20_regular"
            Layout.alignment: Qt.AlignHCenter
            onClicked: {
                if (appBridge) appBridge.openFontFileDialog();
            }
        }
    }

    // ---- ADR-812：删除确认（嵌套弹窗，RepoConfigDialog 同款）----
    Dialog {
        id: deleteFontConfirmDialog
        objectName: "deleteFontConfirmDialog"
        title: qsTr("确认删除字体")
        modal: true
        standardButtons: Dialog.Ok | Dialog.Cancel
        // 打开即获焦点、Esc 关窗（RinUI 默认 NoAutoClose，ADR-442）；
        // 内容根 Keys 是 Tab 进内容后的第二道关（ADR-433）。
        focus: true
        closePolicy: QQC.Popup.CloseOnEscape

        ColumnLayout {
            Keys.onEscapePressed: function(event) {
                if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return
                deleteFontConfirmDialog.close()
                event.accepted = true
            }

            Text {
                text: qsTr("确定删除字体「%1」吗？字体文件将从本机删除，此操作不可撤销。")
                    .arg(root._pendingDeleteFontLabel)
                wrapMode: Text.Wrap
                width: Math.min(360 * Utils.textScale,
                                QQC.Overlay.overlay
                                ? QQC.Overlay.overlay.width - 72
                                : 360 * Utils.textScale)
            }
        }

        onAccepted: {
            if (!appBridge || root._pendingDeleteFontName.length === 0)
                return
            root._deletingFontName = root._pendingDeleteFontName
            appBridge.removeFont(root._pendingDeleteFontName)
            root._pendingDeleteFontName = ""
            root._pendingDeleteFontLabel = ""
        }

        // 取消 / Esc：清待确认，焦点回字体列表（行内删除按钮不进
        // Tab 链，列表是两条删除路径共同的键盘落点，ADR-448）。
        onRejected: {
            root._pendingDeleteFontName = ""
            root._pendingDeleteFontLabel = ""
            if (root.visible && fontListView.count > 0)
                fontListView.forceActiveFocus()
        }
    }
}
