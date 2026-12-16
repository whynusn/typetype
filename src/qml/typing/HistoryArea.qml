import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Window 2.15
import Qt.labs.qmlmodels
import RinUI

QQC.Pane {
    id: root
    objectName: "historyArea"
    property int rowHeight: 30
    property alias tableModel: tableView.model
    property var defaultColumnWidths: [64, 86, 72, 72, 72, 64, 64, 72, 72, 72, 132]

    // ADR-449（R4 第三遍，I3）：键盘焦点行——TableView 没有
    // keyNavigationEnabled，焦点行由 _currentRow 自管：上下键移动、
    // Enter/Space/Ctrl+C 复制当前行；焦点环只在表持有键盘焦点时描
    // （与选中态无关——历史表无选中态）。
    property int _currentRow: -1

    function _copyRow(row) {
        if (!appBridge) return
        if (row < 0 || row >= tableView.model.rows.length) return
        var rowData = tableView.model.rows[row]
        if (rowData && rowData.scoreText) {
            // ADR-639：复制真落地才报成功。
            var copied = appBridge.copyToClipboard(rowData.scoreText)
            if (Window.window && Window.window.appNotificationManager) {
                Window.window.appNotificationManager.show(
                    copied ? Severity.Success : Severity.Warning, "",
                    copied ? qsTr("已复制到剪贴板") : qsTr("复制失败"), 1600)
            }
        }
    }

    padding: 0

    function resetColumnWidths() {
        for (var i = 0; i < defaultColumnWidths.length; i++) {
            tableView.setColumnWidth(i, defaultColumnWidths[i])
        }
    }

    background: Rectangle {
        color: Theme.currentTheme ? Theme.currentTheme.colors.cardColor : palette.window
        border.color: Theme.currentTheme ? Theme.currentTheme.colors.dividerBorderColor : "#e0e0e0"
        border.width: 1
        radius: 2
    }

    // 水平表头
    QQC.HorizontalHeaderView {
        id: horizontalHeader

        anchors.left: tableView.left
        anchors.right: tableView.right
        anchors.top: parent.top

        syncView: tableView
        boundsBehavior: Flickable.StopAtBounds
        clip: true
        resizableColumns: true

        property int headerRowHeight: root.rowHeight
        property color headerBgColor: Theme.currentTheme ? Theme.currentTheme.colors.cardSecondaryColor : "#ececec"
        property color borderColor: Theme.currentTheme ? Theme.currentTheme.colors.dividerBorderColor : "#e0e0e0"
        property color textColor: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : palette.windowText

        model: ["段号", "速度", "击键", "码长", "错字", "回改", "退格", "键准", "字数", "用时", "日期"]

        delegate: Rectangle {
            required property int column
            required property var model
            required property var headerView

            implicitHeight: headerView.headerRowHeight

            color: headerView.headerBgColor
            border.color: headerView.borderColor
            border.width: 1

            Text {
                anchors.centerIn: parent
                text: typeof modelData !== "undefined" ? modelData : ""
                color: headerView.textColor
                font.bold: true
                typography: Typography.Body
            }
        }
    }

    TableView {
        id: tableView
        objectName: "historyTableView"

        anchors.left: parent.left
        anchors.top: horizontalHeader.bottom
        anchors.right: parent.right
        anchors.bottom: parent.bottom

        boundsBehavior: Flickable.StopAtBounds
        clip: true

        // ADR-449（R4 第三遍，I3）：表整体进 Tab 链；TableView 无
        // keyNavigationEnabled，上下键自管 _currentRow 并滚入视口；
        // 获焦时焦点行从首行起。Enter/Space/Ctrl+C 复制当前行成绩。
        activeFocusOnTab: true
        onActiveFocusChanged: {
            if (activeFocus && root._currentRow < 0 && model.rows.length > 0)
                root._currentRow = 0
        }
        // ADR-789：行集在获焦后才到/缩短时补/钳焦点行（同 ListView
        // onCountChanged 守卫）；未获焦不自动选行。
        onRowsChanged: {
            if (!activeFocus) return
            if (root._currentRow < 0 && model.rows.length > 0)
                root._currentRow = 0
            else if (root._currentRow >= model.rows.length)
                root._currentRow = model.rows.length - 1
        }
        Keys.onUpPressed: function(event) {
            if (root._currentRow > 0) {
                root._currentRow--
                positionViewAtRow(root._currentRow, TableView.Visible)
            }
            event.accepted = true
        }
        Keys.onDownPressed: function(event) {
            if (root._currentRow < model.rows.length - 1) {
                root._currentRow++
                positionViewAtRow(root._currentRow, TableView.Visible)
            }
            event.accepted = true
        }
        Keys.onReturnPressed: function(event) { root._copyRow(root._currentRow); event.accepted = true }
        Keys.onEnterPressed: function(event) { root._copyRow(root._currentRow); event.accepted = true }
        Keys.onSpacePressed: function(event) { root._copyRow(root._currentRow); event.accepted = true }
        // ADR-477（R4 第三遍）：TableView 会吞 Tab——焦点进表后 Tab
        // 再也走不出去（实测 40 次 Tab 仍停在表上，_currentRow 不变），
        // 链上下一位的「去更新」按钮够不着。表内键盘模型是行式（上下
        // 键 + Enter/Space/Ctrl+C，ADR-449），没有单元格间 Tab 移动，
        // 故 Tab/Shift+Tab 显式交棒给链上下一/上一项，不与既有模型冲突。
        Keys.onTabPressed: function(event) {
            var next = tableView.nextItemInFocusChain(true)
            if (next) next.forceActiveFocus()
            event.accepted = true
        }
        Keys.onBacktabPressed: function(event) {
            var prev = tableView.nextItemInFocusChain(false)
            if (prev) prev.forceActiveFocus()
            event.accepted = true
        }
        Keys.onPressed: function(event) {
            if ((event.modifiers & Qt.ControlModifier) !== 0 && event.key === Qt.Key_C) {
                root._copyRow(root._currentRow)
                event.accepted = true
            }
        }

        model: TableModel {
            TableModelColumn { display: "segmentNo" }
            TableModelColumn { display: "speed" }
            TableModelColumn { display: "keyStroke" }
            TableModelColumn { display: "codeLength" }
            TableModelColumn { display: "wrongNum" }
            TableModelColumn { display: "correctionCount" }
            TableModelColumn { display: "backspaceCount" }
            TableModelColumn { display: "keyAccuracy" }
            TableModelColumn { display: "charNum" }
            TableModelColumn { display: "time" }
            TableModelColumn { display: "date" }
        }

        delegate: Rectangle {
            required property int row
            required property int column
            required property var model

            implicitHeight: 30
            // ADR-449（R4 第三遍，I3）：键盘焦点行描边（ADR-439 同款）：
            // 焦点行只在表持有键盘焦点时描 2px 主色环，与斑马纹底色分离。
            border.color: (row === root._currentRow && tableView.activeFocus)
                          ? (Theme.currentTheme ? Theme.currentTheme.colors.primaryColor : palette.highlight)
                          : (Theme.currentTheme ? Theme.currentTheme.colors.dividerBorderColor : palette.mid)
            border.width: (row === root._currentRow && tableView.activeFocus) ? 2 : 1

            color: row % 2 === 0
                ? (Theme.currentTheme ? Theme.currentTheme.colors.cardColor : palette.base)
                : (Theme.currentTheme ? Theme.currentTheme.colors.cardSecondaryColor : palette.alternateBase)

            Text {
                anchors.centerIn: parent
                text: {
                    var rowData = tableView.model.rows[row];
                    if (!rowData) {
                        return "";
                    }
                    var roleKeyByColumn = [
                        "segmentNo",
                        "speed",
                        "keyStroke",
                        "codeLength",
                        "wrongNum",
                        "correctionCount",
                        "backspaceCount",
                        "keyAccuracy",
                        "charNum",
                        "time",
                        "date"
                    ];
                    var roleKey = roleKeyByColumn[column];
                    if (!roleKey) {
                        return "";
                    }
                    var value = rowData[roleKey];
                    return value === undefined || value === null ? "" : value;
                }
                color: Theme.currentTheme ? Theme.currentTheme.colors.textColor : palette.text
                typography: Typography.Body
            }

            MouseArea {
                anchors.fill: parent
                acceptedButtons: Qt.LeftButton | Qt.RightButton
                propagateComposedEvents: true

                onClicked: (mouse) => {
                    if (mouse.button === Qt.LeftButton) {
                        // ADR-449（R4 第三遍，I3）：鼠标点行同步键盘焦点行
                        // （ADR-439 同款），点后方向键从该行继续走。
                        root._currentRow = row
                        tableView.forceActiveFocus()
                        return
                    }
                    if (mouse.button !== Qt.RightButton) {
                        return
                    }
                    root._copyRow(row)
                }
            }
        }

        Component.onCompleted: root.resetColumnWidths()
    }

}
