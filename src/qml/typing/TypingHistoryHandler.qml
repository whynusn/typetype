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
        // ADR-725：只认普通对象，字段清洗后才插入；毒行不驻留。
        if (typeof newRecord !== "object" || newRecord === null
                || Array.isArray(newRecord)
                || Object.prototype.toString.call(newRecord)
                    === "[object V4Sequence]") return;
        for (var key in newRecord) {
            if (key === "__proto__" || key === "constructor"
                    || key === "prototype") {
                delete newRecord[key];
                continue;
            }
            var value = newRecord[key];
            if (typeof value === "string") {
                if (value.length > 10000)
                    newRecord[key] = value.substring(0, 10000);
            } else if (typeof value === "number") {
                if (!isFinite(value)) newRecord[key] = 0;
            } else if (Array.isArray(value)
                    || Object.prototype.toString.call(value)
                        === "[object V4Sequence]") {
                var cleaned = [];
                for (var i = 0; i < value.length && i < 10000; i++) {
                    var entry = value[i];
                    if (typeof entry === "string"
                            || typeof entry === "boolean"
                            || (typeof entry === "number" && isFinite(entry))) {
                        cleaned.push(entry);
                    } else if (typeof entry === "object" && entry !== null
                            && !Array.isArray(entry)
                            && Object.prototype.toString.call(entry)
                                !== "[object V4Sequence]") {
                        var row = {};
                        for (var k in entry) {
                            if (k === "__proto__" || k === "constructor"
                                    || k === "prototype") continue;
                            var v = entry[k];
                            if (typeof v === "string")
                                row[k] = v.substring(0, 1000);
                            else if (typeof v === "number" && isFinite(v))
                                row[k] = v;
                            else if (typeof v === "boolean" || v === null)
                                row[k] = v;
                        }
                        cleaned.push(row);
                    }
                }
                newRecord[key] = cleaned;
            } else if (typeof value !== "boolean" && value !== null) {
                delete newRecord[key];
            }
        }
        if (newRecord.segmentNo !== undefined
                && typeof newRecord.segmentNo !== "string")
            newRecord.segmentNo = "";
        // ADR-725：行数上限钳 [1, 10000]，毒值不清空/死循环。
        root.maxRows = (typeof root.maxRows === "number"
                && isFinite(root.maxRows))
            ? Math.max(1, Math.min(10000, Math.floor(root.maxRows))) : 200;
        if (newRecord.segmentNo === undefined) {
            newRecord.segmentNo = "";
        }
        root.insertRecordRequested(newRecord);
        root.trimRecordsRequested(root.maxRows);
    }
}
