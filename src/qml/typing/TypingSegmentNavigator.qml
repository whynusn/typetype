// TypingSegmentNavigator.qml — 分片导航触发子系统（Phase 4-part7）
// 从 TypingPage.qml 的 triggerRandomWenlaiText / triggerPrevSegment /
// triggerNextSegment 抽出：晴发文随机换段与分片/晴发文上一段、下一段
// 的触发判定整体迁入，行为逐字保留。组件不直接碰 appBridge /
// toolLine / typingPage，一律发信号，由 TypingPage 接信号后执行
// （与 TypingEndedHandler 等 typing 组件不直引 appBridge 的惯例一致）。
//
// 判定与原内联实现一一对应：
//   随机晴发文：wenlaiLoading 时静默返回，否则 randomRequested；
//   上一段 / 下一段：wenlaiLoading 时静默返回；isWenlaiActive 且
//     非分片模式时走晴发文段（prev/nextWenlaiRequested），否则走
//     分片段（prev/nextSliceRequested）。
// 调用方传入的判定输入均取自 appBridge，appBridge 为空时调用方
// 按原逻辑传入默认值（wenlaiLoading false、其余 false），信号接线
// 内再守卫 appBridge 为空不执行——与原 trigger 函数 appBridge 为空
// 时无动作等价。
import QtQuick 2.15

Item {
    id: root

    // 晴发文随机换段动作
    signal randomRequested

    // 上一段动作：晴发文段 / 分片段二选一
    signal prevWenlaiRequested
    signal prevSliceRequested

    // 下一段动作：晴发文段 / 分片段二选一
    signal nextWenlaiRequested
    signal nextSliceRequested

    // 由 TypingPage 的快捷键接线与工具栏载文入口调用。
    function requestRandom(wenlaiLoading) {
        if (wenlaiLoading) {
            return;
        }
        root.randomRequested();
    }

    function requestPrev(wenlaiLoading, isWenlaiActive, sliceMode) {
        if (wenlaiLoading) {
            return;
        }
        if (isWenlaiActive && !sliceMode) {
            root.prevWenlaiRequested();
        } else {
            root.prevSliceRequested();
        }
    }

    function requestNext(wenlaiLoading, isWenlaiActive, sliceMode) {
        if (wenlaiLoading) {
            return;
        }
        if (isWenlaiActive && !sliceMode) {
            root.nextWenlaiRequested();
        } else {
            root.nextSliceRequested();
        }
    }
}
