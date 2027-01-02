// TypingSliceStatus.qml — 跟打页分片状态同步与切分子系统（Phase 4-part12）
// 从 TypingPage.qml 的函数区与属性区抽出：sliceStatusText /
// sliceCriteriaText 两个页面属性、syncSliceStatus / syncSliceCriteria
// 两个同步函数、sliceStatusPrimaryText / sliceStatusSecondaryText
// 两个切分函数整体迁入，行为逐字保留。组件不直接碰 appBridge /
// typingPage：同步输入（状态文本与达标条件文本）由调用方从
// appBridge 取值后传入（与 TypingActivationHandler 等 typing 组件
// 不直引业务对象的惯例一致）。
//
// 状态文本格式与原内联实现一一对应：
//   同步：状态与达标条件成对写入，调用方在分片模式变化与页面激活
//     恢复两处以同一调用同步，避免只改一侧的状态撕裂；
//   切分：状态文本按 "  |  " 切分，主文本取第 0 段、副文本取第 1 段
//     （无分隔符时副文本为空串，与原 sliceStatusSecondaryText 的
//     parts.length > 1 判定等价）；
//   状态变化：分片状态信号到达时只改状态文本，达标条件文本不动，
//     调用方直接赋值本组件的 sliceStatusText 属性，不经 sync。
import QtQuick 2.15

Item {
    id: root

    // 分片状态文本（原 TypingPage.sliceStatusText），由分片状态信号
    // 与 sync 调用写入；SliceStatusBar 的主/副文本由此派生。
    property string sliceStatusText: ""

    // 分片达标条件文本（原 TypingPage.sliceCriteriaText），只由
    // sync 调用写入。
    property string sliceCriteriaText: ""

    // 主文本：状态文本按 "  |  " 切分的第 0 段（原
    // sliceStatusPrimaryText，空串切分仍得 [""]，取 [0] 安全）。
    readonly property string primaryText: {
        var parts = root.sliceStatusText.split("  |  ");
        return parts.length > 0 ? parts[0] : "";
    }

    // 副文本：状态文本按 "  |  " 切分的第 1 段，无分隔符时为空串
    // （原 sliceStatusSecondaryText）。
    readonly property string secondaryText: {
        var parts = root.sliceStatusText.split("  |  ");
        return parts.length > 1 ? parts[1] : "";
    }

    // 由 TypingPage 的分片模式变化接线与页面激活恢复接线调用：
    // 状态与达标条件成对同步（原 syncSliceStatus + syncSliceCriteria
    // 两次调用合并为一次，顺序与原调用顺序一致：状态在前、条件在后）。
    function sync(status, criteria) {
        root.sliceStatusText = status;
        root.sliceCriteriaText = criteria;
    }
}
