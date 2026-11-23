import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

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

    // ---- 内部 ----
    function _matches(item, text) {
        var haystack = (item.title || "") + " " + (item.subtitle || "")
        return haystack.toLowerCase().indexOf(text.toLowerCase()) !== -1
    }

    function rebuild() {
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
        // 只高亮不回发 itemClicked，右栏预览与高亮脱节）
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
                Layout.preferredWidth: 28
                Layout.preferredHeight: 28
                icon.name: "ic_fluent_arrow_sync_20_regular"
                flat: true
                enabled: !root.loading
                onClicked: root.refreshRequested()
                ToolTip { text: qsTr("刷新"); visible: parent.hovered }
            }
        }

        TextField {
            id: searchField
            Layout.fillWidth: true
            Layout.preferredHeight: 30
            visible: root.searchable
            onTextChanged: root.rebuild()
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

            delegate: ListViewDelegate {
                width: listView.width
                highlighted: listView.currentIndex === index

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
                    root.itemClicked(model.originalIndex)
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
