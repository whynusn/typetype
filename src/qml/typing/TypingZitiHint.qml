// TypingZitiHint.qml — 跟打页字帖提示子系统（Phase 4-part13）
// 从 TypingPage.qml 的函数区抽出：页面最后一个自有函数 refreshZitiHint
// 与页面属性 currentZitiHint 整体迁入，行为逐字保留；抽完后 TypingPage
// 不再定义任何自有函数（函数区清零）。组件不直接碰 appBridge /
// upperPane / typingPage：字帖开关、光标位置与上 pane 文本由调用方
// 从 appBridge / upperPane 取值后传入（与 TypingSliceStatus 等 typing
// 组件不直引业务对象的惯例一致）。
//
// 刷新与原内联实现一一对应：
//   未启用字帖（zitiEnabled 为假）时提示为空串，与原
//     `!appBridge || !appBridge.zitiEnabled` 守卫等价（调用方在
//     appBridge 为空时传入 zitiEnabled false、cursorPos -1，同样落空）；
//   字符取自光标位置的上 pane 文本：pos 越界（< 0 或 >= 文本长度）
//     时字符为空串，提示为空串，与原三目判定等价；
//   有字符时提示 = 查帖回调返回的字帖，与原 appBridge.getZitiHint(ch)
//     等价——回调之所以以函数参数传入而非以值传入，是因为要查的
//     字符本身由组件内的光标/文本判定产出，调用方事前无法算出；
//     回调不存为 var 属性（qmllint 会对 var 函数属性报
//     use-proper-function 警告），随每次 refresh 调用传入。
// 调用点（原 refreshZitiHint 调用处，行为不变）：载文成功接线、光标
// 位置变化与字帖状态变化两处 Connections；ZitiHintBar 的 hintText
// 与可见性改绑本组件的 currentHint。
import QtQuick 2.15
import "../helpers/CodePointText.js" as CodePointText

Item {
    id: root

    // 当前字帖提示文本（原 TypingPage.currentZitiHint），由 refresh
    // 写入；ZitiHintBar 的 hintText 与可见性由此派生。
    property string currentHint: ""

    // 由 TypingPage 的载文成功接线与光标/字帖状态 Connections 调用：
    // 字帖开关、光标位置、上 pane 文本与按字符查字帖的回调均由调用方
    // 供给（回调形如 function(ch) { return appBridge.getZitiHint(ch); }，
    // 调用方在 appBridge 为空时以守卫回空串）。
    function refresh(zitiEnabled, cursorPos, upperText, hintForChar) {
        // ADR-725：bool 只认真 bool；upperText 只认 string；
        // cursorPos 只认有限整数且在界内（NaN 不取首字），
        // 失败清 hint；回调返回值只认 string。
        zitiEnabled = zitiEnabled === true;
        if (!zitiEnabled || typeof hintForChar !== "function") {
            root.currentHint = "";
            return;
        }
        if (typeof upperText !== "string"
                || typeof cursorPos !== "number" || !isFinite(cursorPos)
                || Math.floor(cursorPos) !== cursorPos || cursorPos < 0) {
            root.currentHint = "";
            return;
        }
        cursorPos = Math.min(upperText.length, cursorPos);
        var _hintForChar = hintForChar;
        hintForChar = function(ch) {
            var hint = _hintForChar(ch);
            return typeof hint === "string" ? hint : "";
        };
        // ADR-690：cursorPos 是 UTF-16 码元位置，charAt 取星平面字
        // 只得孤立高代理、字提示永远查不到；按码点取完整字。
        var ch = CodePointText.charAtUnit(upperText, cursorPos);
        root.currentHint = ch ? hintForChar(ch) : "";
    }
}
