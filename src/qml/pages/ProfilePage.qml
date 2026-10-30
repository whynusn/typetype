import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../profile"

FluentPage {
    title: qsTr("个人中心")
    horizontalPadding: 20
    wrapperWidth: 900

    property bool active: false

    readonly property int __lg: 24

    onActiveChanged: {
        if (active && appBridge) appBridge.loadTypingHistory();
    }

    // FluentPage 自带 Flickable — content 直接放入内建 ColumnLayout
    // 四个区块已全部拆到 profile/ 子组件，状态自洽于各自组件；
    // 本页只做区块编排，不再持有任何区块状态、模型与信号处理。
    ColumnLayout {
        spacing: __lg

        // 本地统计信息（见 profile/ProfileLocalStatsHeader.qml，Phase 4-part36）
        ProfileLocalStatsHeader {
            Layout.fillWidth: true
        }

        // 统计卡片（见 profile/ProfileStatsCards.qml，Phase 4-part36）
        ProfileStatsCards {
            Layout.fillWidth: true
        }

        // 每日打字趋势（见 profile/ProfileTrendChart.qml，Phase 4-part35）
        ProfileTrendChart {
            Layout.fillWidth: true
        }

        // 最近成绩（见 profile/ProfileRecentResults.qml，Phase 4-part36）
        ProfileRecentResults {
            Layout.fillWidth: true
        }
    }
}
