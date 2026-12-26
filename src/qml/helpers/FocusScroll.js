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

// 列表导航键落点（ADR-829）：action 取 pageUp/pageDown/
// home/end，其余（含毒化值）返回 -2，调用方据此不吞键；
// 空列表返回 -1（无行可落，但键仍归列表）。翻页步长与
// 落点复用 pageRowStep/pageRowTarget 单点口径（ADR-828），
// 列表与历史表翻页手感一致。当前行 -1（未选）时翻页按
// 首行起算——六个键盘列表获焦即补首行，实际不可达。
function listNavTarget(action, currentIndex, count,
                       viewportHeight, rowHeight) {
    var total = _finite(count);
    if (action !== "pageUp" && action !== "pageDown"
            && action !== "home" && action !== "end")
        return -2;
    if (isNaN(total) || total <= 0)
        return -1;
    total = Math.floor(total);
    if (action === "home")
        return 0;
    if (action === "end")
        return total - 1;
    return pageRowTarget(currentIndex, total,
                         pageRowStep(viewportHeight, rowHeight),
                         action === "pageDown" ? 1 : -1);
}

// ListView 翻页/首末键接线单点（ADR-829）：Qt 的
// keyNavigationEnabled 只接上下单步，PageUp/PageDown/
// Home/End 无人接，长列表键盘用户只能逐行走（探针实证
// 60 行四键纹丝不动）。六个键盘列表共用本入口：行高取
// 平均行高（contentHeight/count，含 spacing，变高行
// 列表的页步更贴近真实一页），平均不可得时退当前行高；
// 移行后 positionViewAtIndex(Contain) 立即滚入视口——
// 只设 currentIndex 时 highlight 跟随动画恒速滚动，长跳
// （End 到 60 行末）contentY 数秒才到位、焦点行不在
// 视口内（探针实证）；Contain 枚举由调用方传入（JS 库
// 无 ListView 类型）。播报走各列表既有
// onCurrentIndexChanged。Alt/Meta
// 组合不吞（留给系统/窗口管理），Ctrl/Shift/无修饰
// 同义——列表无横滚，Home/End 不必像宽表那样靠 Ctrl
// 区分。处理了返回 true 并 accepted（含空列表与已在
// 两端：焦点在列表内，键不漏给外层滚动区）。
function handleListNavKey(list, event, containMode) {
    if (!list || !event)
        return false;
    if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0)
        return false;
    var action = "";
    if (event.key === Qt.Key_PageUp)
        action = "pageUp";
    else if (event.key === Qt.Key_PageDown)
        action = "pageDown";
    else if (event.key === Qt.Key_Home)
        action = "home";
    else if (event.key === Qt.Key_End)
        action = "end";
    else
        return false;
    var rowHeight = 0;
    if (list.count > 0 && list.contentHeight > 0)
        rowHeight = list.contentHeight / list.count;
    else if (list.currentItem)
        rowHeight = list.currentItem.height;
    var target = listNavTarget(action, list.currentIndex, list.count,
                               list.height, rowHeight);
    if (target >= 0) {
        list.currentIndex = target;
        if (typeof containMode === "number" && list.positionViewAtIndex)
            list.positionViewAtIndex(target, containMode);
    }
    event.accepted = true;
    return true;
}

// 表单滚动面翻页键接线单点（ADR-830）：长表单滚动区
// （弹窗正文、设备列表、打字页左栏）此前只有 Tab 获焦
// 跟随滚动（ADR-791），PageUp/PageDown/Home/End 无人接
// ——键盘用户看长表单只能逐个 Tab 走遍每个控件（设置页
// 探针实证：contentH 4046、视口 623，四键 contentY
// 纹丝不动）。落点复用 keyScrollY 口径（翻页步长视口
// 90% 保留一行上下文、两端钳制）。只接翻页/首末四键，
// 上下键不碰（控件自有语义）；控件先接受的键不冒泡到
// 本入口（探针实证：ComboBox/TextField 的 Home/End、
// ListView/历史表的翻页键自有处理），无人接的键
// （ComboBox/TextField 的 PageUp/PageDown）落到滚动面
// 只滚页面、控件状态不变。
// Alt/Meta 组合不吞（留给系统/窗口管理），Ctrl/Shift/
// 无修饰同义——表单无横滚。已在两端仍吞键（焦点在
// 滚动面内，不漏给外层页面再滚一层）。flick 传
// Flickable 本体（ScrollView 传 contentItem，本身无
// contentY）。处理了返回 true 并 accepted。
function handleScrollKey(flick, event) {
    if (!flick || !event)
        return false;
    if ((event.modifiers & (Qt.AltModifier | Qt.MetaModifier)) !== 0)
        return false;
    var action = "";
    if (event.key === Qt.Key_PageUp)
        action = "pageUp";
    else if (event.key === Qt.Key_PageDown)
        action = "pageDown";
    else if (event.key === Qt.Key_Home)
        action = "home";
    else if (event.key === Qt.Key_End)
        action = "end";
    else
        return false;
    flick.contentY = keyScrollY(action, flick.contentY,
                                flick.height, flick.contentHeight);
    event.accepted = true;
    return true;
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
