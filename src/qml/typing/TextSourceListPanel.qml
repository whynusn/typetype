import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI
import "../helpers/SearchText.js" as SearchText
import "../helpers/FocusScroll.js" as FocusScroll

/**
 * 通用文本/文章/词库列表面板。
 *
 * 特性：
 * - 标题 + 刷新按钮 + 可扩展头部插槽
 * - 实时搜索过滤
 * - 使用 RinUI ListViewDelegate 的统一列表项样式
 * - 暴露 currentItem，触发 itemClicked / refreshRequested 信号
 */
Frame {
    id: root
    objectName: "textSourceListPanel"

    // ---- 输入 ----
    property string title: qsTr("列表")
    property string icon: "ic_fluent_document_text_20_regular"
    property var sourceItems: []
    property bool loading: false
    property string emptyText: qsTr("暂无项目")
    property string errorText: ""  // 加载失败信息（非空时列表区显示错误 + 重试，不复用 emptyText）
    property bool searchable: true
    default property alias extraHeaderItems: extraHeaderRow.data

    // ---- 输出 ----
    readonly property alias currentIndex: listView.currentIndex
    readonly property var currentItem: (currentIndex >= 0 && currentIndex < listModel.count)
                                       ? listModel.get(currentIndex)
                                       : null

    signal itemClicked(int originalIndex)
    signal refreshRequested()

    // ADR-449（R4 第三遍，I11）：刷新按钮禁用时焦点回落——点下刷新即
    // 开始加载、按钮失能，焦点当场滑到页面根；下一帧若焦点仍无家可归，
    // 回落到搜索框（不可搜索时回列表）。加载结束不抢回焦点：异步加载
    // 期间用户早已走开（与 ADR-448 I5 瞬时失能不同，故不做 enable 回落）。
    // 焦点是否无家可归：activeFocusItem 为空，或落在面板的祖先链上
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

    // ---- 内部 ----
    function _matches(item, text) {
        // ADR-725：条目/搜索词形状不对不匹配、不裸崩。
        if (typeof item !== "object" || item === null
                || Array.isArray(item)
                || Object.prototype.toString.call(item)
                    === "[object V4Sequence]"
                || typeof text !== "string")
            return false;
        // ADR-691：搜索折叠单点（NFKC + casefold + 多词 AND），
        // 全角输入/NFD 标题/词序调换都命中，与后端同口径。
        var haystack = (item.title || "") + " " + (item.subtitle || "")
        return SearchText.matchesSearch(haystack, text)
    }

    function rebuild() {
        // ADR-725：整表校验后才 clear，失败保留旧列表
        // （null 清后崩、'abc' 逐字拆、null 元素半成品都不发生）。
        if (!Array.isArray(sourceItems)
                && Object.prototype.toString.call(sourceItems)
                    !== "[object V4Sequence]") return;
        for (var v = 0; v < sourceItems.length; v++) {
            var candidate = sourceItems[v];
            if (typeof candidate !== "object" || candidate === null
                    || Array.isArray(candidate)
                    || Object.prototype.toString.call(candidate)
                        === "[object V4Sequence]") return;
            if (candidate.title !== undefined
                    && typeof candidate.title !== "string") return;
            if (candidate.subtitle !== undefined
                    && typeof candidate.subtitle !== "string") return;
        }
        var prevIndex = listView.currentIndex
        listModel.clear()
        var filter = searchField.text.trim()
        for (var i = 0; i < sourceItems.length; i++) {
            var item = sourceItems[i]
            if (!searchable || !filter || _matches(item, filter)) {
                listModel.append({
                    originalIndex: i,
                    title: item.title || "",
                    subtitle: item.subtitle || "",
                    raw: item.raw
                })
            }
        }
        // ⚠️ 不自动选中首行：高亮必须等于真实用户选择（旧实现 currentIndex = 0
        // 只高亮不回发 itemClicked，右栏预览与高亮脱节）。
        // ADR-789 例外：列表正持有键盘焦点时重建不得把焦点行打回 -1
        // ——onSourceItemsChanged 经 Qt.callLater 异步 rebuild，获焦在前、
        // 重建在后时焦点环消失、Down 只落首行（keyboard-nav 场景抖动
        // 根因）。保原焦点行（越界钳到末行），无原行从首行起；未获焦
        // （搜索过滤等）仍 -1，不自动选中。
        if (listView.activeFocus && listModel.count > 0)
            listView.currentIndex = prevIndex >= 0
                ? Math.min(prevIndex, listModel.count - 1) : 0
        else
            listView.currentIndex = -1
    }

    onSourceItemsChanged: Qt.callLater(rebuild)

    Layout.fillHeight: true
    Layout.fillWidth: true
    Layout.minimumWidth: 220
    radius: 6
    hoverable: false
    padding: 8

    ColumnLayout {
        anchors.fill: parent
        spacing: 8

        RowLayout {
            Layout.fillWidth: true
            Layout.preferredHeight: 28
            spacing: 8

            IconWidget {
                Layout.preferredWidth: 18
                Layout.preferredHeight: 18
                icon: root.icon
                color: Theme.currentTheme.colors.primaryColor
            }

            Text {
                Layout.fillWidth: true
                typography: Typography.BodyStrong
                text: root.title
                elide: Text.ElideRight
            }

            BusyIndicator {
                Accessible.name: qsTr("正在载入%1…").arg(root.title)
                Layout.preferredWidth: 18
                Layout.preferredHeight: 18
                running: root.loading
                visible: running
            }

            RowLayout {
                id: extraHeaderRow
                spacing: 4
            }

            ToolButton {
                id: refreshButton
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                icon.name: "ic_fluent_arrow_sync_20_regular"
                flat: true
                enabled: !root.loading
                onEnabledChanged: {
                    if (!enabled) Qt.callLater(function() {
                        if (refreshButton.enabled || !root._focusIsHomeless()) return
                        if (searchField.visible) searchField.forceActiveFocus()
                        else if (listView.count > 0) listView.forceActiveFocus()
                    })
                }
                onClicked: root.refreshRequested()
                Accessible.name: qsTr("刷新")
                ToolTip { id: refreshTip; text: qsTr("刷新"); delay: 600; visible: (parent.hovered || parent.activeFocus || refreshTip.hovered) && !parent.pressed }
            }
        }

        TextField {
            Accessible.name: qsTr("搜索%1").arg(root.title)
            id: searchField
            Layout.fillWidth: true
            Layout.preferredHeight: 30
            visible: root.searchable
            // ADR-834：Esc 清空搜索词（空框不接管）。
            escapeClearEnabled: true
            onTextChanged: root.rebuild()
            // ADR-449（R4 第三遍，I11）：搜索框 Down 进列表（此前搜索框
            // Tab 下来无路进列表）。
            Keys.onDownPressed: function(event) {
                if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0) return
                if (listView.count > 0) {
                    listView.forceActiveFocus()
                    event.accepted = true
                }
            }
        }

        Rectangle {
            Layout.fillWidth: true
            Layout.preferredHeight: 1
            color: Theme.currentTheme.colors.cardBorderColor
        }

        ListView {
            id: listView
            objectName: "textSourceListView"
            Layout.fillWidth: true
            Layout.fillHeight: true
            clip: true
            visible: root.errorText.length === 0
            model: ListModel { id: listModel }
            boundsBehavior: Flickable.StopAtBounds

            // ADR-449（R4 第三遍，I11）：列表键盘可达（ADR-439 同款）——
            // 列表整体进 Tab 链，上下键移焦点行、Enter/Space 选中当前行；
            // 焦点行从首行起；焦点环与选中态（highlighted 底色）分离。
            keyNavigationEnabled: true
            activeFocusOnTab: true
            Accessible.name: qsTr("文本源列表")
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
                if (listView.currentIndex < 0 && listView.count > 0)
                    listView.currentIndex = 0
                else if (currentItem && currentItem.Accessible.name)
                    Accessible.announce(currentItem.Accessible.name,
                                        Accessible.Polite)
            }
            // Enter/Space：选中当前行（与鼠标点行同一入口）；上下键留给
            // keyNavigationEnabled，不另接 onUp/onDown。
            Keys.onReturnPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }
            Keys.onEnterPressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }
            Keys.onSpacePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; _selectCurrentRow(); event.accepted = true }
            // ADR-829：PageUp/PageDown 翻页、Home/End 首末行
            // （keyNavigationEnabled 只接上下单步）。
            Keys.onPressed: function(event) {
                FocusScroll.handleListNavKey(listView, event, ListView.Contain)
            }

            function _selectCurrentRow() {
                if (currentIndex < 0 || currentIndex >= count) return
                var item = listModel.get(currentIndex)
                if (item) root.itemClicked(item.originalIndex)
            }

            // ADR-449（R4 第三遍，I11，修正）：焦点环直接挂在 ListViewDelegate
            // 实例上——初版把它包进外层 Rectangle，内层 delegate 不再是
            // ListView 的直接子项，`ListView.view` 恒为 null，RinUI 内置
            // onClicked（ListViewDelegate.qml:93）点行即报 TypeError；
            // 且 `highlighted: ListView.isCurrentItem` 同样取不到。现恢复
            // delegate 直挂 ListView，环是 delegate 的纯 Rectangle 子项。
            delegate: ListViewDelegate {
                id: rowDelegate
                objectName: "listPanelRow"
                // ADR-449（R4 第三遍，I11）：键盘焦点态（ADR-439 同款）。
                readonly property bool rowFocused:
                    ListView.isCurrentItem && listView.activeFocus
                width: listView.width
                highlighted: listView.currentIndex === index
                // ADR-797：ListViewDelegate 自带 ListItem 角色但名为空
                // （标题在 middleArea 的 Text 里，不在无障碍树）。
                Accessible.name: model.subtitle.length > 0
                    ? model.title + "，" + model.subtitle : model.title
                Accessible.selectable: true
                Accessible.selected: ListView.isCurrentItem

                middleArea: [
                    ColumnLayout {
                        Layout.fillWidth: true
                        spacing: 2

                        Text {
                            Layout.fillWidth: true
                            typography: Typography.Body
                            text: model.title
                            elide: Text.ElideRight
                        }

                        Text {
                            Layout.fillWidth: true
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: model.subtitle
                            elide: Text.ElideRight
                            visible: model.subtitle.length > 0
                        }
                    }
                ]

                onClicked: {
                    listView.currentIndex = index
                    // ADR-449（R4 第三遍，I11）：鼠标点行同步键盘焦点行
                    // （ADR-439 同款），点后方向键从该行继续走。
                    listView.forceActiveFocus()
                    root.itemClicked(model.originalIndex)
                }

                // ADR-449（R4 第三遍，I11）：键盘焦点环（ADR-439 同款）——
                // ListViewDelegate 自带的 FocusIndicator 只在行自身获焦时
                // 显，键盘导航时焦点在列表上；纯 Rectangle 不拦截鼠标。
                Rectangle {
                    anchors.fill: parent
                    anchors.margins: 1
                    color: "transparent"
                    border.width: 2
                    border.color: Theme.currentTheme.colors.primaryColor
                    radius: 6
                    visible: rowDelegate.rowFocused
                }
            }

            Text {
                anchors.centerIn: parent
                width: parent.width - 24
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
                text: root.emptyText
                horizontalAlignment: Text.AlignHCenter
                visible: listModel.count === 0 && root.errorText.length === 0 && !root.loading
                wrapMode: Text.WordWrap
            }
        }

        // ADR-448（R4 第三遍，I7）：错误块移出 ListView——此前它是 ListView
        // 的子项，而 ListView 在 errorText 非空时整体隐藏，错态 + 重试按钮
        // 永不渲染（ADR-445 T14 例外保留的「错误行 + 重试」在 UI 上不存在）；
        // 现与列表平级：错时列表隐藏、错误块居中显示，重试按钮在 Tab 链内。
        Item {
            Layout.fillWidth: true
            Layout.fillHeight: true
            visible: root.errorText.length > 0

            ColumnLayout {
                anchors.centerIn: parent
                width: parent.width - 24
                spacing: 10

                Text {
                    Layout.fillWidth: true
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.systemCriticalColor
                    announceOnChange: true
                    announcePriority: Accessible.Assertive
                    text: root.errorText
                    horizontalAlignment: Text.AlignHCenter
                    wrapMode: Text.WordWrap
                }

                Button {
                    id: errorRetryButton
                    objectName: "listErrorRetryButton"
                    Layout.alignment: Qt.AlignHCenter
                    text: qsTr("重试")
                    icon.name: "ic_fluent_arrow_sync_20_regular"
                    onClicked: root.refreshRequested()
                }
            }
        }
    }
}
