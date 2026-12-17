import QtQuick 2.15
import QtQuick.Controls 2.15
import QtQuick.Layouts 2.15
import RinUI


// 自定义控件演示 / Custom control demonstration //
Frame {
    id: settingCard
    default property alias content: rightContent.data
    // property alias showcase: showcaseContainer.data
    property string title
    property alias icon: icon
    property string description
    // ADR-816：内容区占满标题右侧剩余宽度（默认关，宽窗逐像素不变）。
    // 内容含可收缩控件（日期框等）的卡开启，窄窗时内容列拿到可用宽、
    // 内层可收缩项才有收缩空间；不开时内容按隐式宽右对齐，窄窗溢出卡外。
    property bool contentFillWidth: false

    leftPadding: 15
    rightPadding: 15
    topPadding: 13
    bottomPadding: 13
    // implicitHeight: 62

    RowLayout {
        anchors.fill: parent
        spacing: 16

        RowLayout {
            id: leftContent
            Layout.maximumWidth: parent.width * 0.6
            Layout.fillHeight: true
            spacing: 16

            Icon {
                id: icon
                size: 20
                visible: name !== "" || source !== ""
            }
            ColumnLayout {
                Layout.fillWidth: true
                spacing: 0
                Text {
                    id: titleLabel
                    Layout.fillWidth: true
                    typography: Typography.Body
                    text: title
                    maximumLineCount: 2  // 限制最多两行
                    elide: Text.ElideRight  // 超过限制时用省略号
                    visible: settingCard.title.length
                }

                Text {
                    id: discriptionLabel
                    Layout.fillWidth: true
                    typography: Typography.Caption
                    text: description
                    color: Theme.currentTheme.colors.textSecondaryColor
                    wrapMode: Text.Wrap  // 启用换行
                    maximumLineCount: 3
                    elide: Text.ElideRight
                    visible: settingCard.description.length
                }
            }
        }
        RowLayout {
            id: rightContent
            Layout.fillHeight: true
            Layout.fillWidth: settingCard.contentFillWidth
            Layout.minimumWidth: settingCard.contentFillWidth ? 0 : implicitWidth
            Layout.alignment: Qt.AlignRight
            spacing: 16
        }
    }
}
