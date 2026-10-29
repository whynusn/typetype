// TypingHistoryHandler.qml — 历史记录子系统（Phase 4-part10）
// 从 TypingPage.qml 的 onHistoryRecordUpdated 抽出：历史记录归一化与
// 行数上限判定整体迁入，行为逐字保留。组件不直接碰 appBridge /
// upperPane / lowerPane / typingPage / historyArea，一律发信号，由
// TypingPage 接信号后执行（与 TypingActivationHandler 等 typing 组件
// 不直引业务对象的惯例一致）。
//
// 判定与原内联实现一一对应：
//   归一化：segmentNo 缺失（undefined）时补 ""，避免 TableModel
//     role 警告——补值必须在插入之前完成，插入的即是归一化后的记录；
//   插入：新记录插到第 0 行（最新在前），调用方执行 insertRow；
//   截断：插入后按 maxRows 截断尾部旧行，调用方执行 removeRow
//     循环；截断信号无条件发出，原内联 while 循环在未超限时即是
//     空操作，语义等价。
// 上限常量随判定迁入组件：原页面的 historyMaxRows（200）改为本组件
// 的 maxRows，页面不再持有；后台定时器守卫（Connections 的
// enabled: active）仍在页面，不属于本组件。
import QtQuick 2.15

Item {
    id: root

    // 历史表最大行数，原 TypingPage.historyMaxRows 迁入此处。
    property int maxRows: 200

    // 插入归一化后的记录（调用方执行 tableModel.insertRow(0, record)）。
    signal insertRecordRequested(var record)

    // 按上限截断尾部旧行（调用方执行 removeRow 循环，maxRows 由信号传入）。
    signal trimRecordsRequested(int maxRows)

    // 由 TypingPage 的 onHistoryRecordUpdated 调用。
    function handleRecord(newRecord) {
        if (newRecord.segmentNo === undefined) {
            newRecord.segmentNo = "";
        }
        root.insertRecordRequested(newRecord);
        root.trimRecordsRequested(root.maxRows);
    }
}
