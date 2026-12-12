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

    // ADR-725：快照字段逐项定型——毒化字段不写（保留旧快照），
    // 记录/趋势只认数组。
    function _isCount(v) {
        return typeof v === "number" && Number.isFinite(v) && v >= 0;
    }
    function _isRate(v) {
        return typeof v === "number" && Number.isFinite(v)
            && v >= 0 && v <= 100;
    }

    function refreshHistoryRecords() {
        if (!active || !appBridge) return;
        if (root._isCount(appBridge.typingHistoryCount))
            typingHistoryCount = appBridge.typingHistoryCount;
        if ((Array.isArray(appBridge.typingHistoryRecords) || Object.prototype.toString.call(appBridge.typingHistoryRecords) === "[object V4Sequence]"))
            typingHistoryRecords = appBridge.typingHistoryRecords;
    }

    function refreshHistorySummary() {
        if (!active || !appBridge) return;
        if (root._isCount(appBridge.todayTypedChars))
            todayTypedChars = appBridge.todayTypedChars;
        if (root._isCount(appBridge.totalTypedChars))
            totalTypedChars = appBridge.totalTypedChars;
        if (root._isCount(appBridge.typingHistoryAverageSpeed))
            typingHistoryAverageSpeed = appBridge.typingHistoryAverageSpeed;
        if (root._isCount(appBridge.typingHistoryMaxSpeed))
            typingHistoryMaxSpeed = appBridge.typingHistoryMaxSpeed;
        if (root._isRate(appBridge.typingHistoryAverageKeyAccuracy))
            typingHistoryAverageKeyAccuracy = appBridge.typingHistoryAverageKeyAccuracy;
        if (root._isCount(appBridge.typingHistoryTotalTimeSeconds))
            typingHistoryTotalTimeSeconds = appBridge.typingHistoryTotalTimeSeconds;
        if (root._isCount(appBridge.typingHistoryTotalErrorChars))
            typingHistoryTotalErrorChars = appBridge.typingHistoryTotalErrorChars;
        if (root._isCount(appBridge.typingHistoryTotalCorrectChars))
            typingHistoryTotalCorrectChars = appBridge.typingHistoryTotalCorrectChars;
        if (root._isCount(appBridge.typingHistoryMaxPeakSpeed))
            typingHistoryMaxPeakSpeed = appBridge.typingHistoryMaxPeakSpeed;
        if (root._isRate(appBridge.typingHistoryAverageAccuracy))
            typingHistoryAverageAccuracy = appBridge.typingHistoryAverageAccuracy;
        if (root._isCount(appBridge.typingHistoryAveragePeakSpeed))
            typingHistoryAveragePeakSpeed = appBridge.typingHistoryAveragePeakSpeed;
        if ((Array.isArray(appBridge.typingHistoryDailyTrend) || Object.prototype.toString.call(appBridge.typingHistoryDailyTrend) === "[object V4Sequence]"))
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
