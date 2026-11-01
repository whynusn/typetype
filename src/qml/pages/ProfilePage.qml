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

    // 活动期数据快照（ADR-146 子部分 3，fork 29a8274 在组件化架构的重实现）：
    // 页面被 NavigationView 缓存后，四个区块若直绑桥接历史属性，离开后
    // 仍会随跟打结束信号重读历史 JSON、重算统计、重建列表而卡顿。
    // 故快照只归页面持有：进入时主动同步一次，活动期内随历史信号同步，
    // 离开后 Connections 被 active 门控，不再响应；四个区块只消费快照，
    // 不再直绑桥接历史属性（动作类调用如复制、范围切换除外）。
    property int typingHistoryCount: 0
    property int todayTypedChars: 0
    property int totalTypedChars: 0
    property real typingHistoryAverageSpeed: 0
    property real typingHistoryMaxSpeed: 0
    property real typingHistoryAverageKeyAccuracy: 0
    property var typingHistoryRecords: []
    property var typingHistoryDailyTrend: []

    readonly property int __lg: 24

    function refreshHistoryRecords() {
        if (!active || !appBridge) return;
        typingHistoryCount = appBridge.typingHistoryCount;
        typingHistoryRecords = appBridge.typingHistoryRecords;
    }

    function refreshHistorySummary() {
        if (!active || !appBridge) return;
        todayTypedChars = appBridge.todayTypedChars;
        totalTypedChars = appBridge.totalTypedChars;
        typingHistoryAverageSpeed = appBridge.typingHistoryAverageSpeed;
        typingHistoryMaxSpeed = appBridge.typingHistoryMaxSpeed;
        typingHistoryAverageKeyAccuracy = appBridge.typingHistoryAverageKeyAccuracy;
        typingHistoryDailyTrend = appBridge.typingHistoryDailyTrend;
    }

    onActiveChanged: {
        if (active) {
            refreshHistoryRecords();
            refreshHistorySummary();
        }
    }

    Connections {
        target: appBridge
        enabled: root.active && appBridge !== null

        function onTypingTotalsChanged() {
            root.refreshHistorySummary();
        }

        function onTypingHistoryChanged() {
            root.refreshHistoryRecords();
        }

        function onTypingHistorySummaryChanged() {
            root.refreshHistorySummary();
        }
    }

    // FluentPage 自带 Flickable — content 直接放入内建 ColumnLayout
    // 四个区块已全部拆到 profile/ 子组件；本页只做区块编排与快照持有，
    // 不再持有任何区块 UI 状态、模型与信号处理（快照除外）。
    ColumnLayout {
        spacing: __lg

        // 本地统计信息（见 profile/ProfileLocalStatsHeader.qml，Phase 4-part36）
        ProfileLocalStatsHeader {
            Layout.fillWidth: true
            typingHistoryCount: root.typingHistoryCount
        }

        // 统计卡片（见 profile/ProfileStatsCards.qml，Phase 4-part36）
        ProfileStatsCards {
            Layout.fillWidth: true
            todayTypedChars: root.todayTypedChars
            totalTypedChars: root.totalTypedChars
            typingHistoryAverageSpeed: root.typingHistoryAverageSpeed
            typingHistoryMaxSpeed: root.typingHistoryMaxSpeed
            typingHistoryAverageKeyAccuracy: root.typingHistoryAverageKeyAccuracy
            typingHistoryCount: root.typingHistoryCount
        }

        // 每日打字趋势（见 profile/ProfileTrendChart.qml，Phase 4-part35）
        ProfileTrendChart {
            Layout.fillWidth: true
            typingHistoryDailyTrend: root.typingHistoryDailyTrend
        }

        // 最近成绩（见 profile/ProfileRecentResults.qml，Phase 4-part36）
        ProfileRecentResults {
            Layout.fillWidth: true
            typingHistoryRecords: root.typingHistoryRecords
        }
    }
}
