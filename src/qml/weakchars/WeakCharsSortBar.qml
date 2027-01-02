import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import RinUI

// 薄弱字排序条（见 WeakCharsPage.qml，Phase 4-part37）：排序方式
// 下拉 + 右侧填充。排序值由页面持有并传入；下拉索引由 sortBy
// 派生（error_rate/error_count/weighted 对应 0/1/2），切换且与当前
// 值不同时只发 sortChanged 信号，页面负责改值、切换权重面板可见性
// 与重载——与原页面 onCurrentIndexChanged 分支逐字等价。
RowLayout {
    property string sortBy: "error_rate"
    signal sortChanged(string newSort)

    Layout.fillWidth: true
    Layout.minimumWidth: 0  // ADR-819
    spacing: 8

    Text {
        text: qsTr("排序方式")
        typography: Typography.Body
        color: Theme.currentTheme.colors.textSecondaryColor
    }
    ComboBox {
        Accessible.name: qsTr("排序方式")
        id: sortModeCombo
        Layout.preferredWidth: 140 * Utils.textScale  // ADR-819
        model: ListModel {
            id: sortModeModel
            ListElement { text: "按错误率"; value: "error_rate" }
            ListElement { text: "按错误次数"; value: "error_count" }
            ListElement { text: "加权评分"; value: "weighted" }
        }
        textRole: "text"
        valueRole: "value"
        currentIndex: sortBy === "error_count" ? 1 : sortBy === "weighted" ? 2 : 0
        onCurrentIndexChanged: {
            if (currentIndex >= 0 && currentIndex < sortModeModel.count) {
                var newSort = sortModeModel.get(currentIndex).value;
                if (newSort !== sortBy) {
                    sortChanged(newSort);
                }
            }
        }
    }
    Item { Layout.fillWidth: true }
}
