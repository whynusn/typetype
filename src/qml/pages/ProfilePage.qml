import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../profile"

FluentPage {
    id: root
    title: qsTr("个人中心")
    horizontalPadding: 20
    wrapperWidth: 900

    property bool active: false

    readonly property int __lg: 24

    // 活动期快照（ADR-146 子部分 3）：本体在 profile/ProfileSnapshot.qml，
    // 页面只做实例化、active 供给与快照下发，四区块只消费快照。
    ProfileSnapshot {
        id: profileSnapshot
        active: root.active
    }

    // FluentPage 自带 Flickable — content 直接放入内建 ColumnLayout
    ColumnLayout {
        spacing: __lg

        ProfileLocalStatsHeader {
            Layout.fillWidth: true
            typingHistoryCount: profileSnapshot.typingHistoryCount
        }

        ProfileStatsCards {
            Layout.fillWidth: true
            todayTypedChars: profileSnapshot.todayTypedChars
            totalTypedChars: profileSnapshot.totalTypedChars
            typingHistoryAverageSpeed: profileSnapshot.typingHistoryAverageSpeed
            typingHistoryMaxSpeed: profileSnapshot.typingHistoryMaxSpeed
            typingHistoryAverageKeyAccuracy: profileSnapshot.typingHistoryAverageKeyAccuracy
            typingHistoryTotalTimeSeconds: profileSnapshot.typingHistoryTotalTimeSeconds
            typingHistoryTotalErrorChars: profileSnapshot.typingHistoryTotalErrorChars
            typingHistoryTotalCorrectChars: profileSnapshot.typingHistoryTotalCorrectChars
            typingHistoryMaxPeakSpeed: profileSnapshot.typingHistoryMaxPeakSpeed
            typingHistoryAverageAccuracy: profileSnapshot.typingHistoryAverageAccuracy
            typingHistoryAveragePeakSpeed: profileSnapshot.typingHistoryAveragePeakSpeed
            typingHistoryCount: profileSnapshot.typingHistoryCount
        }

        ProfileTrendChart {
            Layout.fillWidth: true
            typingHistoryDailyTrend: profileSnapshot.typingHistoryDailyTrend
        }

        ProfileRecentResults {
            Layout.fillWidth: true
            typingHistoryRecords: profileSnapshot.typingHistoryRecords
        }
    }
}
