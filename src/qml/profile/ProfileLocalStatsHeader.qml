import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 个人中心本地统计信息区块：Logo + “本地打字统计”标题行 + 场次计数。
// 整体自洽于本组件，页面不再持有该区块；桥接经上下文 appBridge 直引，
// 不另设 bridge 属性（与 settings/ 区块及 ProfileTrendChart 约定一致）。
// 间距常量取自原页面根属性：__xs 为 4、__md 为 16，组件内自给。
Frame {
    // 快照输入（ADR-146 子部分 3）：页面持有活动期快照并下发，
    // 本组件不再直绑桥接历史属性，避免缓存页面在离开后重算。
    property int typingHistoryCount: 0

    readonly property int __xs: 4
    readonly property int __md: 16
    radius: 12
    padding: __md

    RowLayout {
        anchors.fill: parent
        spacing: __md

        Image {
            source: resourceBaseUrl + "images/TypeTypeLogo.png"
            Layout.preferredWidth: 56
            Layout.preferredHeight: 56
            fillMode: Image.PreserveAspectFit
        }

        ColumnLayout {
            Layout.fillWidth: true
            Layout.alignment: Qt.AlignVCenter
            spacing: __xs
            Layout.maximumWidth: parent.width * 0.5

            Text {
                typography: Typography.Subtitle
                text: qsTr("本地打字统计")
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("打字历史与统计保存在本地")
                elide: Text.ElideRight
                Layout.fillWidth: true
            }
        }

        Text {
            Layout.alignment: Qt.AlignVCenter
            typography: Typography.BodyStrong
            color: Theme.currentTheme.colors.primaryColor
            text: qsTr("%1 场").arg(typingHistoryCount)
            visible: typingHistoryCount > 0
        }
    }
}
