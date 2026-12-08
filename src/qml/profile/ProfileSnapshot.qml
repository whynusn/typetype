// ProfileSnapshot.qml — 个人中心活动期快照（ADR-146 子部分 3）
// 从 ProfilePage.qml 抽出（页面根级具名函数须清零，见 Phase 4-part46
// 的 WeakCharsReloader 模式）：页面只做实例化、active 供给与快照下发。
// 语义（fork 29a8274 在组件化架构的重实现）：页面被 NavigationView
// 缓存后，四区块若直绑桥接历史属性，离开后仍会随跟打结束信号重读
// 历史 JSON、重算统计、重建列表而卡顿。故快照只归本组件持有：
// 进入时主动同步一次，活动期内随历史信号同步，离开后 Connections
// 被 active 门控，不再响应；四区块只消费快照，不再直绑桥接历史
// 属性（复制、范围切换等动作类调用除外）。
import QtQuick 2.15

Item {
    id: root

    property bool active: false

    property int typingHistoryCount: 0
    property int todayTypedChars: 0
    property int totalTypedChars: 0
    property real typingHistoryAverageSpeed: 0
    property real typingHistoryMaxSpeed: 0
    property real typingHistoryAverageKeyAccuracy: 0
    property real typingHistoryTotalTimeSeconds: 0
    property int typingHistoryTotalErrorChars: 0
    property int typingHistoryTotalCorrectChars: 0
    property real typingHistoryMaxPeakSpeed: 0
    property real typingHistoryAverageAccuracy: 0
    property real typingHistoryAveragePeakSpeed: 0
    property var typingHistoryRecords: []
    property var typingHistoryDailyTrend: []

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
        typingHistoryTotalTimeSeconds = appBridge.typingHistoryTotalTimeSeconds;
        typingHistoryTotalErrorChars = appBridge.typingHistoryTotalErrorChars;
        typingHistoryTotalCorrectChars = appBridge.typingHistoryTotalCorrectChars;
        typingHistoryMaxPeakSpeed = appBridge.typingHistoryMaxPeakSpeed;
        typingHistoryAverageAccuracy = appBridge.typingHistoryAverageAccuracy;
        typingHistoryAveragePeakSpeed = appBridge.typingHistoryAveragePeakSpeed;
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
}
