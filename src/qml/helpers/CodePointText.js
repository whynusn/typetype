.pragma library

/**
 * CodePointText — QML 侧用户文本的码点口径单点（ADR-690）。
 *
 * JS 字符串 length / charAt / substring 都是 UTF-16 码元口径：
 * 星平面字（CJK 扩展 B 起的生僻字、emoji）占两个码元。直接
 * 按码元取字 / 截断 / 计数会把代理对拆散——取到孤立高代理
 * （字提示永远查不到）、截断产出孤立代理（文本损坏）、字数
 * 把一个字算成两个。后端 Python str 是码点口径，QML 凡是
 * 对用户文本做取字、截断、计数、公共前缀，一律走本单点；
 * ASCII 标识（日期、指纹、ref）不受影响，不必绕道。
 *
 * 光标位置（Qt cursorPosition）仍是码元口径，与本单点的
 * unitPos 参数对齐：charAtUnit 接受码元位置、返回完整码点。
 */

function _isHighSurrogate(code) {
    return code >= 0xD800 && code <= 0xDBFF;
}

function _isLowSurrogate(code) {
    return code >= 0xDC00 && code <= 0xDFFF;
}

// 码点数（后端 len(text) 口径）。无代理对时与 length 一致。
function codePointCount(text) {
    var s = typeof text === "string" ? text : "";
    var count = 0;
    for (var i = 0; i < s.length; i++) {
        if (_isHighSurrogate(s.charCodeAt(i))
                && i + 1 < s.length
                && _isLowSurrogate(s.charCodeAt(i + 1)))
            i++;
        count++;
    }
    return count;
}

// 码元位置 unitPos 处的完整码点字符串；越界返回 ""。
// 位置落在低代理上时吸附回代理对起点（光标在对内时提示
// 仍指该字），孤立代理原样返回单码元（查不到提示即空）。
function charAtUnit(text, unitPos) {
    var s = typeof text === "string" ? text : "";
    if (typeof unitPos !== "number" || !Number.isFinite(unitPos)
            || unitPos < 0 || unitPos >= s.length)
        return "";
    var pos = unitPos;
    if (_isLowSurrogate(s.charCodeAt(pos)) && pos > 0
            && _isHighSurrogate(s.charCodeAt(pos - 1)))
        pos--;
    return String.fromCodePoint(s.codePointAt(pos));
}

// 截取前 maxCodePoints 个码点，绝不拆代理对。
// 码元数已不超上限时码点数必然不超，原样返回。
function truncateToCodePoints(text, maxCodePoints) {
    var s = typeof text === "string" ? text : "";
    if (typeof maxCodePoints !== "number" || !Number.isFinite(maxCodePoints)
            || maxCodePoints <= 0)
        return "";
    if (s.length <= maxCodePoints)
        return s;
    var count = 0;
    for (var i = 0; i < s.length; i++) {
        if (_isHighSurrogate(s.charCodeAt(i))
                && i + 1 < s.length
                && _isLowSurrogate(s.charCodeAt(i + 1)))
            i++;
        count++;
        if (count >= maxCodePoints)
            return s.substring(0, i + 1);
    }
    return s;
}

// 两串公共前缀的码元长度，边界不落在代理对中间：
// 两字共享高代理而低代理不同时，前缀退回对起点，
// 否则 diff 尾段是孤立低代理（等长替换上报损坏文本）。
function commonPrefixUnits(a, b) {
    var s = typeof a === "string" ? a : "";
    var t = typeof b === "string" ? b : "";
    var limit = Math.min(s.length, t.length);
    var prefix = 0;
    while (prefix < limit && s[prefix] === t[prefix])
        prefix++;
    if (prefix > 0 && prefix < s.length
            && _isHighSurrogate(s.charCodeAt(prefix - 1))
            && _isLowSurrogate(s.charCodeAt(prefix)))
        prefix--;
    return prefix;
}
