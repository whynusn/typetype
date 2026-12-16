import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI

// 薄弱字练习材料逐字明细（见 WeakCharsPage.qml，Phase 5-part10）：
// 生成器落地材料后，把后端材料自带的每字遍数（counts）与每字
// 错误率（errorRates）拼成一行明细展示——part9 的加权遍数至此
// 可见可核：错得最多的字是否练满基准遍数、错误率为零的字是否
// 只练半数，一眼可对，不必数预览文本。
//
// 调用方供给（生成器以绑定供给，落地时刻现取，不提前缓存）：
//   chars：材料字集（码点排序，与预览文本的字集一致）；
//   counts：每字遍数（后端 WeakPracticeMaterial.counts 原样透传）；
//   errorRates：每字错误率（百分比 0–100，与 CharStat.error_rate
//     同单位；后端缺失该字时按 0 计，组件内同样按 0 兜底）。
//
// 展示语义：
//   明细按错误率降序排（错误率并列按码点升序），每项为
//   “字 错误率%×遍数遍”，项间以“ · ”分隔；无字时组件整体不可见，
//   不占行高、不出空标题。排序与拼串本体整体落此组件，生成器只做
//   实例化与输入供给，不持有明细拼串逻辑；页面零改动。
ColumnLayout {
    id: root
    spacing: 2

    Layout.fillWidth: true
    onCharsChanged: if (!(Array.isArray(chars) || Object.prototype.toString.call(chars) === "[object V4Sequence]")) chars = []
    visible: chars.length > 0

    property var chars: []
    property var counts: ({})
    property var errorRates: ({})

    // ---- 明细拼串（错误率降序、并列码点升序；缺失键按 0 兜底）----
    function breakdownText() {
        // ADR-725：chars 只认字符串数组（字符串曾逐字拆、null 裸
        // 崩），counts/errorRates 只认对象且逐值定型钳界——字为
        // "__proto__"/"constructor" 时继承成员不得冒充数值。
        if (!(Array.isArray(root.chars) || Object.prototype.toString.call(root.chars) === "[object V4Sequence]")) return "";
        var rates = root.errorRates && typeof root.errorRates === "object"
            && !(Array.isArray(root.errorRates) || Object.prototype.toString.call(root.errorRates) === "[object V4Sequence]") ? root.errorRates : ({});
        var cnts = root.counts && typeof root.counts === "object"
            && !(Array.isArray(root.counts) || Object.prototype.toString.call(root.counts) === "[object V4Sequence]") ? root.counts : ({});
        function num(map, key, hi) {
            if (!Object.prototype.hasOwnProperty.call(map, key)) return 0;
            var v = map[key];
            return typeof v === "number" && Number.isFinite(v)
                ? Math.max(0, Math.min(hi, v)) : 0;
        }
        var clean = [];
        for (var i = 0; i < root.chars.length && clean.length < 500; i++)
            if (typeof root.chars[i] === "string" && root.chars[i])
                clean.push(root.chars[i].slice(0, 10));
        var cleanRates = Object.create(null);
        var cleanCounts = Object.create(null);
        for (var j = 0; j < clean.length; j++) {
            cleanRates[clean[j]] = num(rates, clean[j], 100);
            cleanCounts[clean[j]] = Math.trunc(num(cnts, clean[j], 1000));
        }
        var chars = clean;
        var errorRates = cleanRates;
        var counts = cleanCounts;
        var ordered = chars.slice().sort(function (a, b) {
            var ra = errorRates[a] !== undefined ? errorRates[a] : 0;
            var rb = errorRates[b] !== undefined ? errorRates[b] : 0;
            if (rb !== ra)
                return rb - ra;
            return a < b ? -1 : (a > b ? 1 : 0);
        });
        return ordered.map(function (ch) {
            var rate = errorRates[ch] !== undefined ? errorRates[ch] : 0;
            var count = counts[ch] !== undefined ? counts[ch] : 0;
            return ch + " " + Math.round(rate) + "%×" + count + "遍";
        }).join(" · ");
    }

    Text {
        Layout.fillWidth: true
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
        text: root.breakdownText()
        wrapMode: Text.Wrap
    }
}
