import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
import QtQuick.Layouts 1.15
import QtQuick.Window 2.15
import RinUI
import "../components"
import "../profile"

FluentPage {
    id: root
    title: qsTr("个人中心")
    horizontalPadding: 20
    wrapperWidth: 900

    property bool active: false

    readonly property int __xs: 4
    readonly property int __sm: 8
    readonly property int __md: 16
    readonly property int __lg: 24

    onActiveChanged: {
        if (active && appBridge) appBridge.loadTypingHistory();
    }

    // FluentPage 自带 Flickable — content 直接放入内建 ColumnLayout
    ColumnLayout {
        spacing: __lg

        // ============== 本地统计信息 ==============
        Frame {
            Layout.fillWidth: true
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
                    text: qsTr("%1 场").arg(appBridge ? appBridge.typingHistoryCount : 0)
                    visible: appBridge && appBridge.typingHistoryCount > 0
                }
            }
        }

            // ============== 统计卡片 ==============
            GridLayout {
                Layout.fillWidth: true
                columnSpacing: __md
                rowSpacing: __md
                columns: root.width >= 760 ? 3 : 2

                Repeater {
                    model: [
                        { label: qsTr("今日字数"), value: appBridge ? appBridge.todayTypedChars : 0, unit: qsTr("字"), icon: "ic_fluent_calendar_20_regular" },
                        { label: qsTr("总字数"), value: appBridge ? appBridge.totalTypedChars : 0, unit: qsTr("字"), icon: "ic_fluent_autosum_20_regular" },
                        { label: qsTr("平均速度"), value: (appBridge ? appBridge.typingHistoryAverageSpeed : 0).toFixed(0), unit: qsTr("字/分"), icon: "ic_fluent_gauge_20_regular" },
                        { label: qsTr("最高速度"), value: (appBridge ? appBridge.typingHistoryMaxSpeed : 0).toFixed(0), unit: qsTr("字/分"), icon: "ic_fluent_flash_20_regular" },
                        { label: qsTr("平均键准"), value: (appBridge ? appBridge.typingHistoryAverageKeyAccuracy : 0).toFixed(1), unit: qsTr("%"), icon: "ic_fluent_target_arrow_20_regular" },
                        { label: qsTr("总场次"), value: appBridge ? appBridge.typingHistoryCount : 0, unit: qsTr("场"), icon: "ic_fluent_trophy_20_regular" }
                    ]

                    Frame {
                        Layout.fillWidth: true
                        radius: 8
                        hoverable: false
                        padding: __md

                        ColumnLayout {
                            anchors.fill: parent
                            spacing: __sm

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: __sm

                                IconWidget {
                                    icon: modelData.icon
                                    Layout.preferredWidth: 16
                                    Layout.preferredHeight: 16
                                    Layout.alignment: Qt.AlignVCenter
                                    color: Theme.currentTheme.colors.primaryColor
                                }
                                Text {
                                    Layout.fillWidth: true
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: modelData.label
                                }
                            }

                            RowLayout {
                                Layout.fillWidth: true
                                spacing: __xs
                                Layout.leftMargin: 22  // 与标签行的 icon+spacing 对齐

                                Text {
                                    typography: Typography.Title
                                    color: Theme.currentTheme.colors.primaryColor
                                    text: String(modelData.value)
                                }
                                Text {
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: modelData.unit
                                }
                                Item { Layout.fillWidth: true }
                            }
                        }
                    }
                }
            }

            // ============== 每日打字趋势（见 profile/ProfileTrendChart.qml，Phase 4-part35） ==============
            ProfileTrendChart {
                Layout.fillWidth: true
            }

            // ============== 最近成绩 ==============
            Frame {
                Layout.fillWidth: true
                radius: 8
                padding: __md

                ColumnLayout {
                    anchors.fill: parent
                    spacing: __sm

                    Text {
                        typography: Typography.BodyStrong
                        text: qsTr("最近成绩")
                    }

                    Rectangle {
                        Layout.fillWidth: true
                        Layout.preferredHeight: 1
                        color: Theme.currentTheme.colors.cardBorderColor
                    }

                    RowLayout {
                        Layout.fillWidth: true
                        spacing: __xs

                        Text {
                            id: hDate
                            Layout.fillWidth: true
                            Layout.preferredWidth: 130
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: qsTr("日期")
                        }
                        Text {
                            id: hSeg
                            Layout.fillWidth: true
                            Layout.preferredWidth: 30
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: qsTr("段")
                        }
                        Text {
                            id: hSpeed
                            Layout.fillWidth: true
                            Layout.preferredWidth: 70
                            horizontalAlignment: Text.AlignRight
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: qsTr("速度")
                        }
                        Text {
                            id: hAcc
                            Layout.fillWidth: true
                            Layout.preferredWidth: 70
                            horizontalAlignment: Text.AlignRight
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: qsTr("键准")
                        }
                        Text {
                            id: hChars
                            Layout.fillWidth: true
                            Layout.preferredWidth: 50
                            horizontalAlignment: Text.AlignRight
                            typography: Typography.Caption
                            color: Theme.currentTheme.colors.textSecondaryColor
                            text: qsTr("字数")
                        }
                    }

                    ListView {
                        id: historyList
                        Layout.fillWidth: true
                        Layout.preferredHeight: Math.min(count * 36, 240)
                        Layout.minimumHeight: 60
                        clip: true
                        boundsBehavior: Flickable.StopAtBounds
                        visible: appBridge && appBridge.typingHistoryRecords.length > 0
                        model: appBridge ? appBridge.typingHistoryRecords : []

                        delegate: Rectangle {
                            width: historyList.width
                            height: 36
                            color: index % 2 === 0
                                ? "transparent"
                                : Theme.currentTheme.colors.subtleColor

                            property var rowData: modelData

                            RowLayout {
                                anchors.fill: parent
                                anchors.leftMargin: __xs
                                anchors.rightMargin: __xs
                                spacing: __xs

                                Text {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 130
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: rowData ? (rowData.date ? rowData.date.substring(0, 16) : "") : ""
                                }
                                Text {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 30
                                    typography: Typography.Caption
                                    text: rowData ? (rowData.segmentNo || "") : ""
                                }
                                Text {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 70
                                    horizontalAlignment: Text.AlignRight
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.primaryColor
                                    text: rowData ? (rowData.speed !== undefined && rowData.speed !== null ? Number(rowData.speed).toFixed(1) : "-") : "-"
                                }
                                Text {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 70
                                    horizontalAlignment: Text.AlignRight
                                    typography: Typography.Caption
                                    color: {
                                        var ka = rowData ? rowData.keyAccuracy : null;
                                        if (ka === undefined || ka === null) return Theme.currentTheme.colors.textColor;
                                        if (ka >= 98) return Theme.currentTheme.colors.systemSuccessColor;
                                        if (ka >= 95) return Theme.currentTheme.colors.systemAttentionColor;
                                        return Theme.currentTheme.colors.textColor;
                                    }
                                    text: rowData ? (rowData.keyAccuracy !== undefined && rowData.keyAccuracy !== null ? Number(rowData.keyAccuracy).toFixed(1) + "%" : "-") : "-"
                                }
                                Text {
                                    Layout.fillWidth: true
                                    Layout.preferredWidth: 50
                                    horizontalAlignment: Text.AlignRight
                                    typography: Typography.Caption
                                    color: Theme.currentTheme.colors.textSecondaryColor
                                    text: rowData ? (rowData.charNum !== undefined && rowData.charNum !== null ? rowData.charNum + qsTr("字") : "-") : "-"
                                }
                            }

                            MouseArea {
                                anchors.fill: parent
                                acceptedButtons: Qt.RightButton
                                propagateComposedEvents: true
                                onClicked: (mouse) => {
                                    if (mouse.button !== Qt.RightButton || !appBridge) return;
                                    var data = modelData;
                                    if (data && data.scoreText) {
                                        appBridge.copyToClipboard(data.scoreText);
                                        if (Window.window && Window.window.appNotificationManager)
                                            Window.window.appNotificationManager.show(Severity.Success, "", qsTr("已复制到剪贴板"), 1600);
                                    }
                                }
                            }
                        }

                        QQC.ScrollBar.vertical: ScrollBar { policy: ScrollBar.AsNeeded }
                    }

                    EmptyState {
                        Layout.alignment: Qt.AlignHCenter
                        Layout.fillWidth: true
                        Layout.preferredHeight: 60
                        verticalAlignment: Text.AlignVCenter
                        text: qsTr("暂无历史记录，打完一局后会自动记录")
                        visible: appBridge && appBridge.typingHistoryRecords.length === 0
                    }
                }
        }
    }
}
