import QtQuick 2.15
import RinUI

// 双区间对比变化发散图（Phase 32-part1，见 ADR-211）：只读展示
// CharStatsSyncSection 已加载的双区间对比 payload（data.most_improved
// 与 data.most_worsened）中的逐字错误率变化榜。本组件不拉取、不补 0、
// 不写盘、不改口径：后端（领域 / Service / Adapter / Bridge / CLI）
// 一行未动，数据仍由 build_daily_range_comparison 一次性下发，本组件
// 只做展示。
//
// 为什么不用 Phase 10 的 DailyRankingBarChart（ADR-202 留下的未决项，
// 本轮定为发散图）：
//   - 变化榜的量纲是带符号的百分点差值（进步为负、退步为正），而该
//     柱状组件纵轴从 0 起、只画非负量，套用会把进步画成负柱或截断；
//   - 单柱画不出基准 / 对比两端点。本组件每行除发散条外，同时以
//     文本给出“基准错误率 → 对比错误率（差值百分点）”，两端点不丢。
//   - 发散条不用 QtCharts：零线就是一条居中的竖线，条从零线向左
//     （进步）或向右（退步）伸出，符号方向即视觉方向，不依赖
//     BarSet 对负值的处理；行高固定，榜单字数再大也只是行数变多，
//     高度由 preferredChartHeight 随行数算出，调用方直接绑定它。
//
// 画法：
//   - 两榜合并后按 deltaErrorRate 升序排列：进步最大（最负）在上，
//     退步最多（最正）在下，零线在每行条区正中，进步条成功色、
//     退步条警示色；delta 为 0 的字本就不进两榜（ADR-201），万一
//     出现也只画零宽条加文本，不谎称有变化；
//   - 对称轴：axisMax = max(5, ceil(maxAbsDelta * 1.15))，正负两端
//     同量程，零线恒居中，两侧条长可直接比较；轴底 5 百分点与
//     错误率图的轴底同款，1.15 裕度与各图同款；百分点差值没有
//     100 上限（差值本身不超 100，但裕度可超 100，那只是留白，
//     不是声称差值能超 100）；
//   - 空榜（两榜皆空）时不画空轴、不显示占位文案（S16，ADR-448），
//     组件整体不占位；下方变化榜文本明细仍有“暂无达标字”短句，
//     明确“无变化字”而不是“差值为 0”。
Item {
    // 空态塌陷（S16，ADR-448）：两榜皆空时不画空轴；原空态句
    // 「暂无达标字（需两区间均达标且错误率有变化）」已删，本组件
    // 整体不占位；空态由下方变化榜文本明细承接；delta 为 0 的字
    // 本就不进两榜。
    visible: hasData
    // 输入：Adapter charStatsDailyRangeComparisonLoaded 的两榜列表，
    // 每项含 ch / baseErrorRate / compareErrorRate / deltaErrorRate
    // （与 build_daily_range_comparison 榜单条目同口径）。本组件只读
    // 这四项，不碰 baseCount / compareCount / avgMs 等其余字段。
    property var improvedEntries: []
    property var worsenedEntries: []

    // ADR-725：直达面形状收口——只认有限 number / 严格数字串，
    // bool/数组/对象/十六进制串不强转；非法点断段不补 0，
    // 入口非数组收口为空、巨数组按图语义截断防 UI 冻结。
    function _finiteNumber(value) {
        if (typeof value === "number")
            return Number.isFinite(value) ? value : NaN
        if (typeof value === "string" && /^-?\d+(\.\d+)?([eE][+-]?\d+)?$/.test(value)) {
            var parsed = Number(value)
            return Number.isFinite(parsed) ? parsed : NaN
        }
        return NaN
    }
    function _isEntry(value) {
        return value !== null && typeof value === "object" && !(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]")
    }
    function _cleanSlots(value, limit) {
        return (Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]") ? value.slice(0, limit) : []
    }
    function _boundedValue(value, minValue, maxValue) {
        var v = _finiteNumber(value)
        return (Number.isFinite(v) && v >= minValue && v <= maxValue) ? v : NaN
    }
    function _isDeltaEntry(e) {
        return _isEntry(e)
            && Number.isFinite(_boundedValue(e.deltaErrorRate, -100, 100))
            && Number.isFinite(_boundedValue(e.baseErrorRate, 0, 100))
            && Number.isFinite(_boundedValue(e.compareErrorRate, 0, 100))
    }

    property int rowHeight: 26

    property var displayEntries: {
        var all = []
        var improved = _cleanSlots(improvedEntries, 500)
        var worsened = _cleanSlots(worsenedEntries, 500)
        for (var i = 0; i < improved.length; i++) {
            if (_isDeltaEntry(improved[i])) all.push(improved[i])
        }
        for (var j = 0; j < worsened.length; j++) {
            if (_isDeltaEntry(worsened[j])) all.push(worsened[j])
        }
        all.sort(function (a, b) {
            return _boundedValue(a.deltaErrorRate, -100, 100) - _boundedValue(b.deltaErrorRate, -100, 100)
        })
        return all
    }
    property bool hasData: displayEntries && displayEntries.length > 0
    property real maxAbsDelta: {
        var m = 0
        var entries = displayEntries || []
        for (var i = 0; i < entries.length; i++) {
            var v = Math.abs(_boundedValue(entries[i].deltaErrorRate, -100, 100))
            if (v > m) m = v
        }
        return m
    }
    // 对称轴：正负同量程，零线居中；轴底 5 百分点，1.15 裕度。
    property real axisMax: Math.min(115, Math.max(5, Math.ceil(maxAbsDelta * 1.15)))
    // 调用方绑定的高度：图例行约 30（含间距）+ 每行 rowHeight；空榜
    // 0 高，不占位，不画空轴（S16，ADR-448）。
    property int preferredChartHeight: hasData ? 30 + displayEntries.length * rowHeight : 0

    Column {
        anchors.fill: parent
        spacing: 4

        // 图例：色块 + 方向文案，零线居中的含义写在文案里，不靠轴。
        Row {
            width: parent.width
            spacing: 4
            visible: hasData

            Rectangle {
                width: 10
                height: 10
                radius: 5
                color: Theme.currentTheme.colors.systemSuccessColor
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("进步（错误率下降，向左）")
            }

            Rectangle {
                width: 10
                height: 10
                radius: 5
                color: Theme.currentTheme.colors.systemCriticalColor
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("退步（错误率上升，向右，单位：百分点，零线居中）")
            }
        }

        Repeater {
            model: displayEntries

            Row {
                width: parent.width
                height: rowHeight
                spacing: 8

                property real deltaValue: _isDeltaEntry(modelData) ? _boundedValue(modelData.deltaErrorRate, -100, 100) : 0
                property string deltaText: (deltaValue >= 0 ? "+" : "") + deltaValue.toFixed(1)

                Text {
                    width: 28
                    height: parent.height
                    typography: Typography.Body
                    color: Theme.currentTheme.colors.textSecondaryColor
                    horizontalAlignment: Text.AlignHCenter
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: _isEntry(modelData) && typeof modelData.ch === "string" ? modelData.ch : ""
                }

                Item {
                    id: barArea
                    width: parent.width - 28 - 180 - 16
                    height: parent.height

                    // 零线：条区正中，进步条向左、退步条向右都从它伸出。
                    Rectangle {
                        x: parent.width / 2 - 0.5
                        width: 1
                        height: parent.height
                        color: Theme.currentTheme.colors.textSecondaryColor
                    }

                    // 发散条：长度 = |delta| / axisMax * 半区宽；符号定方向，
                    // 颜色定方向语义（进步成功色、退步警示色、零值次要色）。
                    Rectangle {
                        width: parent.width / 2 * Math.abs(deltaValue) / axisMax
                        height: 12
                        y: (parent.height - height) / 2
                        x: deltaValue < 0 ? parent.width / 2 - width : parent.width / 2
                        radius: 2
                        color: deltaValue < 0 ? Theme.currentTheme.colors.systemSuccessColor : (deltaValue > 0 ? Theme.currentTheme.colors.systemCriticalColor : Theme.currentTheme.colors.textSecondaryColor)
                    }
                }

                // 单行同时给出两端点与差值：单柱丢两端点的问题由文本补齐。
                Text {
                    width: 180
                    height: parent.height
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    verticalAlignment: Text.AlignVCenter
                    elide: Text.ElideRight
                    text: _isDeltaEntry(modelData) ? (deltaText + qsTr("百分点（") + _boundedValue(modelData.baseErrorRate, 0, 100).toFixed(1) + "% → " + _boundedValue(modelData.compareErrorRate, 0, 100).toFixed(1) + "%）") : ""
                }
            }
        }

    }
}
