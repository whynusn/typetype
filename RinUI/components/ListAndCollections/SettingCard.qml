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
    // ADR-817：卡宽 <520 时标题与内容上下堆叠（640 窗卡宽约 472、560 窗
    // 约 392，左右并排时标题被挤压换行、日期/计数行溢出；堆叠后
    // 内容拿满卡宽）。1024 窗卡宽约 660 不堆叠、布局不变。
    // ADR-818：阈值随界面文字倍率缩放——200% 时 1024 窗卡宽 667
    // 等效 100% 的 333，左右并排时说明文字与内容互挤出卡外。
    readonly property bool stacked: width > 0 && width < 520 * Utils.textScale

    leftPadding: 15
    rightPadding: 15
    topPadding: 13
    bottomPadding: 13
    // implicitHeight: 62

    GridLayout {
        anchors.fill: parent
        columns: settingCard.stacked ? 1 : 2
        columnSpacing: 16
        rowSpacing: 12

        RowLayout {
            id: leftContent
            Layout.fillWidth: true
            Layout.minimumWidth: settingCard.stacked ? 0 : 110
            Layout.maximumWidth: parent.width * (settingCard.stacked ? 1 : 0.6)
            Layout.fillHeight: !settingCard.stacked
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
                    Layout.minimumWidth: 0  // ADR-818：可省略/换行不得撑宽卡片
                    typography: Typography.Body
                    text: title
                    maximumLineCount: 2  // 限制最多两行
                    elide: Text.ElideRight  // 超过限制时用省略号
                    visible: settingCard.title.length
                }

                Text {
                    id: discriptionLabel
                    Layout.fillWidth: true
                    Layout.minimumWidth: 0  // ADR-818：可省略/换行不得撑宽卡片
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
            Layout.fillHeight: !settingCard.stacked
            Layout.fillWidth: settingCard.contentFillWidth || settingCard.stacked
            Layout.minimumWidth: (settingCard.contentFillWidth || settingCard.stacked) ? 0 : implicitWidth
            Layout.alignment: settingCard.stacked ? Qt.AlignLeft : Qt.AlignRight
            spacing: 16
        }
    }
}
