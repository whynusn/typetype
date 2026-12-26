import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Window 2.15
import Qt.labs.qmlmodels
import RinUI
import "../helpers/FocusScroll.js" as FocusScroll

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

    // ADR-797：列头与单元格角色键单一事实源（表头 model、单元格
    // 文本、单元格无障碍名共用，改列只改这里）。
    readonly property var _columnHeaders:
        ["段号", "速度", "击键", "码长", "错字", "回改", "退格", "键准", "字数", "用时", "日期"]
    readonly property var _columnKeys: [
        "segmentNo", "speed", "keyStroke", "codeLength", "wrongNum",
        "correctionCount", "backspaceCount", "keyAccuracy", "charNum",
        "time", "date"
    ]

    function _cellText(row, column) {
        var rowData = tableView.model.rows[row]
        if (!rowData)
            return ""
        var roleKey = root._columnKeys[column]
        if (!roleKey)
            return ""
        var value = rowData[roleKey]
        return value === undefined || value === null ? "" : value
    }

    // ADR-797：键盘移行播报的行摘要（段号 + 速度 + 键准 + 字数 +
    // 日期，与表内首列/核心列同源；完整成绩走 Enter 复制）。
    function _rowAnnounceText(row) {
        var rowData = tableView.model.rows[row]
        if (!rowData)
            return ""
        return qsTr("第 %1 段，速度 %2，键准 %3，字数 %4，%5")
            .arg(rowData.segmentNo === undefined ? row + 1 : rowData.segmentNo)
            .arg(rowData.speed === undefined ? "-" : rowData.speed)
            .arg(rowData.keyAccuracy === undefined ? "-" : rowData.keyAccuracy)
            .arg(rowData.charNum === undefined ? "-" : rowData.charNum)
            .arg(rowData.date === undefined ? "" : rowData.date)
    }

    function _announceCurrentRow() {
        var message = root._rowAnnounceText(root._currentRow)
        if (message.length > 0)
            tableView.Accessible.announce(message, Accessible.Polite)
    }

    on_CurrentRowChanged: {
        // ADR-797：焦点在表本体、单元格 Text 不在无障碍树，移行
        // 不播报读屏用户不知道到了哪行；鼠标点行先设 _currentRow
        // 后 forceActiveFocus，未获焦时不播。
        if (tableView.activeFocus)
            root._announceCurrentRow()
    }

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

    // ADR-827：空表时 TableView contentWidth=0（列宽全 -1，
    // 列宽提供函数也不救），表头右段列名（键准/字数/
    // 用时/日期，x 到 842）被裁且键盘横滚/滚动条都无从到达
    // ——ADR-826 的残差。空表把 contentWidth 托到列宽总和，
    // 表头经 syncView 同步、End/滚动条即可达；有行后
    // TableView 自行接管（实测托底值不被冲掉、清行后靠
    // onRowsChanged 再托）。拖宽过的列以最近一次非零
    // contentWidth 为准，不被默认总和压回去。
    property real _lastContentWidth: 0

    function _ensureEmptyTableContentWidth() {
        if (tableView.model.rows.length > 0)
            return
        var total = 0
        for (var i = 0; i < defaultColumnWidths.length; i++)
            total += defaultColumnWidths[i]
        var target = Math.max(total, root._lastContentWidth)
        if (tableView.contentWidth < target)
            tableView.contentWidth = target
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
        // ADR-836：表头不进 Tab 链——QQC 默认 activeFocusOnTab，
        // 但获焦后方向键/End/Space 全无反应（探针实证）、本体又无
        // 无障碍名，是个死停点；键盘横滚/移行都在下方 TableView
        // （ADR-826/828），列名由 delegate 的 ColumnHeader 承载。
        // 只去 Tab 停靠，鼠标拖列宽不变。
        activeFocusOnTab: false

        property int headerRowHeight: root.rowHeight
        property color headerBgColor: Theme.currentTheme ? Theme.currentTheme.colors.cardSecondaryColor : "#ececec"
        property color borderColor: Theme.currentTheme ? Theme.currentTheme.colors.dividerBorderColor : "#e0e0e0"
        property color textColor: Theme.currentTheme ? Theme.currentTheme.colors.textSecondaryColor : palette.windowText

        model: root._columnHeaders

        delegate: Rectangle {
            required property int column
            required property var model
            required property var headerView

            implicitHeight: headerView.headerRowHeight
            // ADR-797：表头此前无无障碍接口。
            Accessible.role: Accessible.ColumnHeader
            Accessible.name: typeof modelData !== "undefined" ? modelData : ""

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
        Accessible.name: qsTr("历史成绩表")
        onActiveFocusChanged: {
            if (!activeFocus) return
            if (root._currentRow < 0 && model.rows.length > 0)
                root._currentRow = 0
            else if (root._currentRow >= 0)
                // ADR-797：Tab 进表时已有焦点行，播报定位（补行
                // 路径由 on_CurrentRowChanged 播，不重复）。
                root._announceCurrentRow()
        }
        // ADR-789：行集在获焦后才到/缩短时补/钳焦点行（同 ListView
        // onCountChanged 守卫）；未获焦不自动选行。
        onContentWidthChanged: {
            if (contentWidth > 0)
                root._lastContentWidth = contentWidth
        }
        onRowsChanged: {
            // ADR-827：清行回空表时 contentWidth 归零，先托底
            // 再走焦点行守卫（未获焦也要托，滚动条靠它出现）。
            root._ensureEmptyTableContentWidth()
            if (!activeFocus) return
            if (root._currentRow < 0 && model.rows.length > 0)
                root._currentRow = 0
            else if (root._currentRow >= model.rows.length)
                root._currentRow = model.rows.length - 1
        }
        // ADR-838：方向导航拒 Alt/Meta（Ctrl/Shift 同义，ADR-829
        // 口径）；Enter/Space 复制只认无修饰。
        Keys.onUpPressed: function(event) {
            if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
            if (root._currentRow > 0) {
                root._currentRow--
                positionViewAtRow(root._currentRow, TableView.Visible)
            }
            event.accepted = true
        }
        Keys.onDownPressed: function(event) {
            if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
            if (root._currentRow < model.rows.length - 1) {
                root._currentRow++
                positionViewAtRow(root._currentRow, TableView.Visible)
            }
            event.accepted = true
        }
        // ADR-826：列总宽 842 > 视口（560 窗 505、1024 窗
        // 809），右段列（键准/字数/用时/日期）此前只有拖
        // 滚动条/横向 flick 的鼠标路径，键盘左右/Home/End
        // 无人接、contentX 纹丝不动。左右单步与纵向同口径
        // （FocusScroll 48px），Home/End 到行首/行尾列。
        Keys.onLeftPressed: function(event) {
            if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
            tableView.contentX = FocusScroll.keyScrollX(
                "left", tableView.contentX,
                tableView.width, tableView.contentWidth)
            event.accepted = true
        }
        Keys.onRightPressed: function(event) {
            if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
            tableView.contentX = FocusScroll.keyScrollX(
                "right", tableView.contentX,
                tableView.width, tableView.contentWidth)
            event.accepted = true
        }
        Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root._copyRow(root._currentRow); event.accepted = true }
        Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root._copyRow(root._currentRow); event.accepted = true }
        Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; root._copyRow(root._currentRow); event.accepted = true }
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
            // ADR-828：长历史此前只有上下单步，PageUp/PageDown
            // 无人接、Ctrl+Home/End 被当普通 Home/End 只横滚
            // 不移行。翻页按视口整行数移焦点行（FocusScroll
            // 页步口径），Ctrl+Home/End 到首/末行；普通
            // Home/End 仍是 ADR-826 的横滚。移行播报走既有
            // on_CurrentRowChanged。
            if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
            var ctrl = (event.modifiers & Qt.ControlModifier) !== 0
            if (event.key === Qt.Key_PageUp
                    || event.key === Qt.Key_PageDown
                    || (ctrl && (event.key === Qt.Key_Home
                                 || event.key === Qt.Key_End))) {
                if (model.rows.length > 0) {
                    if (ctrl && event.key === Qt.Key_Home)
                        root._currentRow = 0
                    else if (ctrl && event.key === Qt.Key_End)
                        root._currentRow = model.rows.length - 1
                    else
                        root._currentRow = FocusScroll.pageRowTarget(
                            root._currentRow, model.rows.length,
                            FocusScroll.pageRowStep(tableView.height,
                                                    root.rowHeight),
                            event.key === Qt.Key_PageDown ? 1 : -1)
                    positionViewAtRow(root._currentRow, TableView.Visible)
                }
                event.accepted = true
                return
            }
            // ADR-826：Keys 无 onHomePressed/onEndPressed 专用
            // 信号，Home/End 在通用入口接（同 TextInfoCard）。
            if (event.key === Qt.Key_Home || event.key === Qt.Key_End) {
                tableView.contentX = FocusScroll.keyScrollX(
                    event.key === Qt.Key_Home ? "home" : "end",
                    tableView.contentX,
                    tableView.width, tableView.contentWidth)
                event.accepted = true
                return
            }
            if (event.modifiers === Qt.ControlModifier && event.key === Qt.Key_C) {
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

            // ADR-797：单元格此前无无障碍接口，名 = 列头 + 值。
            Accessible.role: Accessible.Cell
            Accessible.name: root._columnHeaders[column] + " "
                + root._cellText(row, column)
            // ADR-839：读屏 Press 与 Enter/Space/右键同义（复制
            // 该行成绩）；先同步焦点行，复制后方向键从该行继续。
            Accessible.onPressAction: {
                root._currentRow = row
                root._copyRow(row)
            }

            Text {
                anchors.centerIn: parent
                text: root._cellText(row, column)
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

        Component.onCompleted: {
            root.resetColumnWidths()
            root._ensureEmptyTableContentWidth()
        }
    }

}
