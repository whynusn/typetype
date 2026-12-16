.pragma library

/**
 * NaturalSort — QML 侧自然序单点（ADR-692）。
 *
 * 与后端 utils.text_normalize.natural_sort_key 同口径：先走
 * 搜索折叠（NFKC + casefold，全角数字/字母、① 等兼容形与
 * 半角同值；折叠实现与 helpers/SearchText.js 的
 * foldForSearch 逐字一致，改一处须同步三处），再把 ASCII
 * 数字串按数值比——用（去前导零后的长度, 数字串）而非
 * Number，任意长数字串不丢精度、与 Python 侧不撞 int 上限
 * 同理。折叠后相等（01/1、A/a、全角/半角）以原文码点序
 * 收尾（逐码点比，不用 UTF-16 码元序：星平面字与 BMP
 * 私用区字序不反转），保证全序确定、与输入顺序无关。
 * 旧口径发现页名称/标签是码点序：hub10 排在 hub2 前、
 * 大写名沉底、全角名垫后。收口测试以样本表锁死双实现
 * 排序结果一致。
 */

function _fold(text) {
    return (typeof text === "string" ? text : "")
        .normalize("NFKC")
        .toLowerCase()
        .replace(/ß/g, "ss")
        .replace(/ς/g, "σ")
        .replace(/[\u200b\ufeff]/g, " ");
}

// 逐码点比较（Python str 序），返回 -1 / 0 / 1。
function _compareCodePoints(a, b) {
    var ia = 0, ib = 0;
    while (ia < a.length && ib < b.length) {
        var ca = a.codePointAt(ia), cb = b.codePointAt(ib);
        if (ca !== cb)
            return ca < cb ? -1 : 1;
        ia += ca > 0xFFFF ? 2 : 1;
        ib += cb > 0xFFFF ? 2 : 1;
    }
    if (ia < a.length) return 1;
    if (ib < b.length) return -1;
    return 0;
}

function _parts(text) {
    var folded = _fold(text);
    var raw = folded.split(/([0-9]+)/);
    var out = [];
    for (var i = 0; i < raw.length; i++) {
        var part = raw[i];
        if (!part)
            continue;
        if (/^[0-9]+$/.test(part)) {
            var stripped = part.replace(/^0+/, "");
            out.push([0, stripped.length, stripped]);
        } else {
            out.push([1, part]);
        }
    }
    return out;
}

// 自然序比较器：Array.sort(compareNatural) 直接可用。
function compareNatural(a, b) {
    var sa = typeof a === "string" ? a : "";
    var sb = typeof b === "string" ? b : "";
    var pa = _parts(sa), pb = _parts(sb);
    var n = Math.min(pa.length, pb.length);
    for (var i = 0; i < n; i++) {
        var x = pa[i], y = pb[i];
        if (x[0] !== y[0])
            return x[0] < y[0] ? -1 : 1;
        if (x[0] === 0) {
            if (x[1] !== y[1])
                return x[1] < y[1] ? -1 : 1;
            var d = _compareCodePoints(x[2], y[2]);
            if (d !== 0)
                return d;
        } else {
            var t = _compareCodePoints(x[1], y[1]);
            if (t !== 0)
                return t;
        }
    }
    if (pa.length !== pb.length)
        return pa.length < pb.length ? -1 : 1;
    return _compareCodePoints(sa, sb);
}
