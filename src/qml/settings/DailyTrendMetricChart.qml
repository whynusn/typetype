import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 按日质量趋势分图（Phase 10-part2，见 ADR-159）：只读展示
// CharStatsSyncSection 已加载的按日趋势 payload（data.days）中的
// 单一质量指标。ADR-158 明确不把错误率 / 平均耗时与计数共轴
// （百分比与毫秒量纲不同，共轴会失真），故本组件一次只画一条
// 线，调用方按指标各实例化一份（分图而非双轴）：
//   metricField "error_rate"     → 错误率（%，系统警示色）
//   metricField "avg_ms"         → 平均耗时（ms，主色）
//   metricField "distinct_chars" → 不同字数（字，系统成功色，
//     Phase 37-part1，见 ADR-221：当日练了多少个不同的字，
//     是“广度”量，与击键数“总量”不同）
//   metricField "total_ms"       → 当日总耗时（ms，主色，
//     Phase 38-part1，见 ADR-223：当日为全部字总共花了多久，
//     是“总投入”量，与平均耗时“单次快慢”不同——同均速的两天
//     总投入可能差一个数量级，平均耗时图上同高）
// 本组件不拉取、不补 0、不写盘：X 轴只含 days 里有日行的天，
// 无记录的天不进图（与 ADR-154 的“不补 0”口径一致）；后端
// （领域 / Service / Adapter / Bridge）一行未动，数据仍由
// buildCharStatsDailyTrend 一次性下发，本组件只做展示。
// 单日只有一点时 pointsVisible 保证该点仍可见；空区间显示
// 与文本展示区同款“暂无日记录”占位，不画空轴。
Item {
    // 输入：Adapter charStatsDailyTrendLoaded 的 days 列表，每项
    // 含 day / distinct_chars / error_rate / avg_ms / total_ms（与
    // build_daily_totals 单日项同口径，total_ms 自 Phase 38-part1
    // 起下发，见 ADR-223）。本组件只读 metricField
    // 指定的那一项，不碰其余项（计数仍只由 DailyTrendChart 画，
    // 不同字数是广度量、不是击键总量，故不进计数图共轴；
    // 总耗时是时长总量、不是单次快慢，故不进平均耗时图共轴）。
    property var trendDays: []
    property string metricField: "error_rate"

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
    function _metricCap() {
        if (metricField === "error_rate") return 100
        if (metricField === "distinct_chars") return 10000000
        return 1000000000000
    }

    property var displayDays: _cleanSlots(trendDays, 366)
    property bool hasData: displayDays && displayDays.length > 0
    property string metricLabel: metricField === "total_ms" ? qsTr("当日总耗时") : (metricField === "avg_ms" ? qsTr("平均耗时") : (metricField === "distinct_chars" ? qsTr("不同字数") : qsTr("错误率")))
    property string metricUnit: metricField === "total_ms" ? qsTr("ms") : (metricField === "avg_ms" ? qsTr("ms") : (metricField === "distinct_chars" ? qsTr("字") : qsTr("%")))
    property color metricColor: metricField === "total_ms" ? Theme.currentTheme.colors.primaryColor : (metricField === "avg_ms" ? Theme.currentTheme.colors.primaryColor : (metricField === "distinct_chars" ? Theme.currentTheme.colors.systemSuccessColor : Theme.currentTheme.colors.systemCriticalColor))
    // 错误率是百分比（轴底 5%），平均耗时与当日总耗时是毫秒
    // （轴底 10ms，同计数图的 10 底线），不同字数是整数计数
    // （轴底 5 字，与历史正确 / 错误字数图同款）；四者都不与
    // 计数共轴，各自 1.15 裕度。不同字数刻度取整（%d），百分比
    // 与毫秒保留一位小数（%.1f，与 build_daily_totals 口径一致，
    // 总耗时 1 位小数亦同款）。轴底表达式外层先分总耗时、内层
    // 保留旧的 avg_ms 三元子串，使 Phase 10 / Phase 37 的门禁
    // 断言无需改写原语义（门禁演进只改图计数与顺序，见 ADR-223）。
    property real axisFloor: metricField === "total_ms" ? 10 : (metricField === "avg_ms" ? 10 : 5)
    property string axisLabelFormat: metricField === "distinct_chars" ? "%d" : "%.1f"
    property real maxValue: {
        var m = 0
        var days = displayDays || []
        for (var i = 0; i < days.length; i++) {
            var d = days[i]
            if (!_isEntry(d)) continue
            var v = _boundedValue(d[metricField], 0, _metricCap())
            if (Number.isFinite(v) && v > m) m = v
        }
        return m
    }
    property real axisMax: metricField === "error_rate" ? Math.min(100, Math.max(axisFloor, Math.ceil(maxValue * 1.15))) : Math.max(axisFloor, Math.ceil(maxValue * 1.15))
    property int labelStride: displayDays.length > 30 ? 6 : (displayDays.length > 14 ? 3 : 1)
    property real plotLeft: metricChartView.plotArea ? metricChartView.plotArea.x : 42
    property real plotWidth: metricChartView.plotArea ? metricChartView.plotArea.width : Math.max(0, metricChartView.width - plotLeft - 8)
    property real axisLabelWidth: displayDays.length > 14 ? 42 : 56

    // 折线点横坐标即下标：点 i 落在 plot 区的 i / (n - 1) 处，
    // 单点居中；横轴标签与点对齐（柱状图的 (i + 0.5) / n
    // 居中公式不适用于折线，勿照搬 ProfileTrendChart）。
    function _pointX(index) {
        var n = (displayDays || []).length
        if (n <= 1)
            return plotLeft + plotWidth / 2
        return plotLeft + (index / (n - 1)) * plotWidth
    }

    function formatDayLabel(item, index) {
        if (!_isEntry(item) || typeof item.day !== "string" || !/^\d{4}-\d{2}-\d{2}/.test(item.day))
            return String(index + 1)
        if (labelStride > 1 && index % labelStride !== 0 && index !== displayDays.length - 1)
            return " "
        return item.day.substring(5, 10)
    }

    function _metricValue(item) {
        if (!_isEntry(item)) return NaN
        return _boundedValue(item[metricField], 0, _metricCap())
    }

    function _refreshSeries() {
        metricSeries.clear()
        // 冒烟加载时 onCompleted 可能跑在 displayDays 绑定就绪
        // 之前（实测 undefined 读 .length 刷一条警告），故本地兜底。
        var days = displayDays || []
        for (var i = 0; i < days.length; i++) {
            var d = days[i]
            if (!_isEntry(d)) continue
            var value = _metricValue(d)
            if (Number.isFinite(value)) metricSeries.append(i, value)
        }
    }

    onTrendDaysChanged: _refreshSeries()
    onMetricFieldChanged: _refreshSeries()
    Component.onCompleted: _refreshSeries()

    // ADR-800：ChartView 无无障碍接口，图上的值读屏静默（图例与
    // 横轴标签已由 ADR-798 可读，值没有）。摘要与画线同源，
    // 精度与纵轴刻度同款；无数据报空态，不报假 0。
    property string accessibleSummary: {
        var days = displayDays || []
        var count = 0
        var latest = 0
        for (var i = 0; i < days.length; i++) {
            if (!_isEntry(days[i]))
                continue
            var value = _metricValue(days[i])
            if (Number.isFinite(value)) {
                count++
                latest = value
            }
        }
        if (count === 0)
            return qsTr("该区间内暂无日记录")
        var digits = axisLabelFormat === "%.1f" ? 1 : 0
        return qsTr("%1，共 %2 天，最高 %3%4，最近 %5%4")
            .arg(metricLabel).arg(count)
            .arg(Number(maxValue).toFixed(digits)).arg(metricUnit)
            .arg(Number(latest).toFixed(digits))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        // 图例（ChartView 自带 legend 居底会与自定义横轴标签
        // 抢 28px 底边，故图例放图上、只做色块 + 文案 + 单位）。
        RowLayout {
            Layout.fillWidth: true
            spacing: 4
            visible: hasData

            Rectangle {
                width: 10
                height: 10
                radius: 5
                color: metricColor
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: metricLabel + "（" + metricUnit + "）"
            }
        }

        Item {
            id: metricChart
            Layout.fillWidth: true
            Layout.fillHeight: true

            ChartView {
                id: metricChartView
                Accessible.role: Accessible.Graphic  // ADR-800
                Accessible.name: qsTr("按日%1图").arg(metricLabel)
                Accessible.description: accessibleSummary
                anchors.fill: parent
                anchors.bottomMargin: 28
                visible: hasData
                antialiasing: true
                backgroundColor: "transparent"
                dropShadowEnabled: false
                legend.visible: false
                animationOptions: ChartView.SeriesAnimations
                plotAreaColor: "transparent"
                margins.top: 0
                margins.bottom: 0
                margins.left: 0
                margins.right: 0

                ValueAxis {
                    id: metricAxisX
                    min: 0
                    max: Math.max(0, displayDays.length - 1)
                    labelsColor: "transparent"
                    lineVisible: false
                }

                ValueAxis {
                    id: metricAxisY
                    min: 0
                    max: axisMax
                    tickCount: 4
                    labelFormat: axisLabelFormat
                    labelsColor: Theme.currentTheme.colors.textSecondaryColor
                    gridLineColor: Theme.currentTheme.colors.dividerBorderColor
                    lineVisible: false
                }

                LineSeries {
                    id: metricSeries
                    axisX: metricAxisX
                    axisY: metricAxisY
                    name: metricLabel
                    color: metricColor
                    width: 2
                    pointsVisible: true
                }
            }

            Item {
                anchors.fill: parent
                visible: hasData

                Repeater {
                    model: displayDays

                    Text {
                        width: axisLabelWidth
                        height: 24
                        x: _pointX(index) - width / 2
                        y: parent.height - height
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        text: formatDayLabel(modelData, index)
                    }
                }
            }

            // 无数据占位（已加载但该区间无日记录时）
            EmptyState {
                anchors.centerIn: parent
                text: qsTr("该区间内暂无日记录")
                visible: !hasData
            }
        }
    }
}
