// WeakCharsReloader.qml — 薄弱字重载子系统（Phase 4-part46）
// 从 WeakCharsPage.qml 抽出：页面原 reloadWeakChars() 整体迁入，行为
// 逐字保留。页面只做实例化、输入供给与调用点改调组件方法，不再
// 持有重载本体；至此全部页面根级具名函数清零。
//
// 调用方供给（页面以绑定供给，调用时刻现取，不提前缓存）：
//   bridge：页面 appBridge，只作空守卫与本子系统本职的桥接调用；
//   sortBy：页面排序方式（error_rate / error_count / weighted）；
//   sortWeights：页面权重对象（与 WeakCharsWeightPanel 共享同一
//     var 对象，字段赋值直接改页面对象；组件只在 weighted 时原样
//     透传，不复制、不归一化）。
//
// 重载语义（原 WeakCharsPage.reloadWeakChars，逐字搬运）：
//   桥接为空时静默不做任何事；取前 10 条；weighted 时传权重对象，
//   否则传空对象；参数顺序 loadWeakChars(10, sortBy, w) 不可调换。
//
// 不做：排序值持有（页面 sortBy 属性）、权重面板本体（见
// WeakCharsWeightPanel.qml）、薄弱字模型与桥接接线（页面持有，
// Connections 处理体仍在页面——信号处理器不是页面具名函数）。
import QtQuick 2.15

Item {
    id: root

    property var bridge: null
    property string sortBy: "error_rate"
    property var sortWeights

    // ADR-629：重载已派发通知，页面据此进入 loading 态并清旧错误。
    // 必须在桥接调用之前发出：无服务时适配器同步回包空列表，
    // 页面先置 loading、再被回包清掉，顺序反了会卡在转圈。
    signal reloadRequested()

    function reload() {
        if (bridge && typeof bridge.loadWeakChars === "function") {
            var cleanSortBy = sortBy === "error_count"
                    || sortBy === "weighted" ? sortBy : "error_rate";
            var w = cleanSortBy === "weighted"
                    && sortWeights && typeof sortWeights === "object"
                    && !(Array.isArray(sortWeights) || Object.prototype.toString.call(sortWeights) === "[object V4Sequence]") ? sortWeights : {};
            reloadRequested();
            bridge.loadWeakChars(10, cleanSortBy, w);
        }
    }
}
