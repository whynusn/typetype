.pragma library

/**
 * FocusScroll — 滚动容器键盘可达的几何单点（ADR-791）。
 *
 * Qt Quick 的 Flickable/ScrollView 不做两件事：纯文本溢出区
 * 没有键盘滚动（方向键无人接），后代控件 Tab 获焦时也不把
 * 焦点项滚回视口（焦点可以落在视口外数百像素处，键盘用户
 * 看不见自己在哪）。本单点只做纯几何判定：给定内容/视口
 * 尺寸算钳制后的 contentY、焦点项最小滚动位置、按键滚动
 * 落点；接线（activeFocusOnTab、Keys、onActiveFocusChanged）
 * 留在各组件，口径与 ADR-467 指标条 ensureVisible 一致：
 * 已在视口内不动，出界才最小幅度滚入，两端钳制。
 *
 * 入参一律只认有限 number：毒化值（NaN/Inf/字符串/对象）
 * 不强转，判定不了就返回钳制后的当前值或 0，绝不把
 * contentY 写成 NaN 让滚动区整体消失。
 */

// 方向键单步（约两行正文）；翻页步长取视口的 90%，
// 保留一行上下文不跳过内容。
var LINE_STEP = 48;
var PAGE_RATIO = 0.9;

function _finite(value) {
    return (typeof value === "number" && Number.isFinite(value))
        ? value : NaN;
}

function maxContentY(contentHeight, viewportHeight) {
    var content = _finite(contentHeight);
    var viewport = _finite(viewportHeight);
    if (isNaN(content) || isNaN(viewport) || content <= 0 || viewport <= 0)
        return 0;
    return Math.max(0, content - viewport);
}

function clampContentY(contentY, contentHeight, viewportHeight) {
    var y = _finite(contentY);
    if (isNaN(y))
        return 0;
    return Math.max(0, Math.min(maxContentY(contentHeight, viewportHeight), y));
}

// 焦点项最小滚动：itemY/itemHeight 为内容坐标。已完整在
// 视口内返回当前值（钳制后）；上方出界贴上沿，下方出界
// 贴下沿。项比视口还高时只在完全出界时贴其上沿，部分
// 可见不动，避免 Tab 进入大项时把正在看的部分顶走。
function ensureVisibleY(itemY, itemHeight, contentY,
                        viewportHeight, contentHeight) {
    var current = clampContentY(contentY, contentHeight, viewportHeight);
    var top = _finite(itemY);
    var height = _finite(itemHeight);
    var viewport = _finite(viewportHeight);
    if (isNaN(top) || isNaN(height) || isNaN(viewport)
            || height <= 0 || viewport <= 0)
        return current;
    if (height >= viewport) {
        if (top + height <= current || top >= current + viewport)
            return clampContentY(top, contentHeight, viewportHeight);
        return current;
    }
    if (top < current)
        return clampContentY(top, contentHeight, viewportHeight);
    if (top + height > current + viewport)
        return clampContentY(top + height - viewport,
                             contentHeight, viewportHeight);
    return current;
}

// 按键滚动落点：action 取 up/down/pageUp/pageDown/home/end，
// 其余（含毒化值）返回钳制后的当前值，调用方据此决定
// 是否 accepted——未知键不吞。
function keyScrollY(action, contentY, viewportHeight, contentHeight) {
    var current = clampContentY(contentY, contentHeight, viewportHeight);
    var viewport = _finite(viewportHeight);
    var page = (isNaN(viewport) || viewport <= 0)
        ? LINE_STEP : Math.max(LINE_STEP, viewport * PAGE_RATIO);
    if (action === "up")
        return clampContentY(current - LINE_STEP,
                             contentHeight, viewportHeight);
    if (action === "down")
        return clampContentY(current + LINE_STEP,
                             contentHeight, viewportHeight);
    if (action === "pageUp")
        return clampContentY(current - page,
                             contentHeight, viewportHeight);
    if (action === "pageDown")
        return clampContentY(current + page,
                             contentHeight, viewportHeight);
    if (action === "home")
        return 0;
    if (action === "end")
        return maxContentY(contentHeight, viewportHeight);
    return current;
}

// 横向同款（ADR-826）：宽表（列总宽 > 视口）键盘横滚。
// 几何与纵向完全对称，直接委托 Y 口径，不复制钳制逻辑；
// action 取 left/right/home/end，其余返回钳制后的当前值。
function maxContentX(contentWidth, viewportWidth) {
    return maxContentY(contentWidth, viewportWidth);
}

function clampContentX(contentX, contentWidth, viewportWidth) {
    return clampContentY(contentX, contentWidth, viewportWidth);
}

function keyScrollX(action, contentX, viewportWidth, contentWidth) {
    if (action === "left")
        return keyScrollY("up", contentX, viewportWidth, contentWidth);
    if (action === "right")
        return keyScrollY("down", contentX, viewportWidth, contentWidth);
    if (action === "home" || action === "end")
        return keyScrollY(action, contentX, viewportWidth, contentWidth);
    return clampContentX(contentX, contentWidth, viewportWidth);
}

// 行式列表翻页（ADR-828）：页步长 = 视口 90% 能容纳的
// 整行数（与 keyScrollY 的 PAGE_RATIO 同口径，保留一行
// 上下文），至少 1 行——视口只露一行时翻页不退化为不动。
// 毒化值（非有限/非正）一律回 1，不产 NaN。
function pageRowStep(viewportHeight, rowHeight) {
    var viewport = _finite(viewportHeight);
    var row = _finite(rowHeight);
    if (isNaN(viewport) || isNaN(row) || viewport <= 0 || row <= 0)
        return 1;
    return Math.max(1, Math.floor(viewport * PAGE_RATIO / row));
}

// 翻页落点行：direction 只认 -1/1，其余（含毒化值）
// 返回钳制后的当前行；空表返回 -1（无行可落）。
// 当前行毒化时按首行起算，步长毒化/非正按 1 行。
function pageRowTarget(currentRow, rowCount, step, direction) {
    var count = _finite(rowCount);
    if (isNaN(count) || count <= 0)
        return -1;
    count = Math.floor(count);
    var current = _finite(currentRow);
    if (isNaN(current))
        current = 0;
    current = Math.max(0, Math.min(count - 1, Math.floor(current)));
    if (direction !== -1 && direction !== 1)
        return current;
    var stride = _finite(step);
    if (isNaN(stride) || stride <= 0)
        stride = 1;
    return Math.max(0, Math.min(count - 1,
                                 current + direction * Math.floor(stride)));
}

// item 是否为 ancestor 的后代（含自身）。父链成环或异常
// 时深度上限兜底返回 false，不无限循环。
function isDescendantOf(item, ancestor) {
    if (!item || !ancestor)
        return false;
    var node = item;
    for (var depth = 0; depth < 256 && node; depth++) {
        if (node === ancestor)
            return true;
        node = node.parent;
    }
    return false;
}
