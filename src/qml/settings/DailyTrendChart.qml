import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 按日趋势折线图（Phase 10-part1，见 ADR-158）：只读展示
// CharStatsSyncSection 已加载的按日趋势 payload（data.days）。
// 本组件不拉取、不补 0、不写盘：X 轴只含 days 里有日行的天，
// 无记录的天不进图（与 ADR-154 的“不补 0”口径一致）；后端
// （领域 / Service / Adapter / Bridge）一行未动，数据仍由
// buildCharStatsDailyTrend 一次性下发，本组件只做展示。
// 双线共享计数轴：击键数（主色）与错误数（系统警示色）；
// 单日只有一点时 pointsVisible 保证该点仍可见；空区间显示
// 与文本展示区同款“暂无日记录”占位，不画空轴。
Item {
    // 输入：Adapter charStatsDailyTrendLoaded 的 days 列表，每项
    // {day / distinct_chars / total_keystrokes / total_errors /
    //  error_rate / avg_ms}（与 build_daily_totals 单日项同口径）。
    property var trendDays: []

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

    property var displayDays: _cleanSlots(trendDays, 366)
    property bool hasData: displayDays && displayDays.length > 0
    property real maxValue: {
        var m = 1
        var days = displayDays || []
        for (var i = 0; i < days.length; i++) {
            var d = days[i]
            if (_isEntry(d)) {
                var keys = _boundedValue(d.total_keystrokes, 0, 1000000000)
                var errors = _boundedValue(d.total_errors, 0, 1000000000)
                if (Number.isFinite(keys) && keys > m) m = keys
                if (Number.isFinite(errors) && errors > m) m = errors
            }
        }
        return m
    }
    property real axisMax: Math.max(10, Math.ceil(maxValue * 1.15))
    property int labelStride: displayDays.length > 30 ? 6 : (displayDays.length > 14 ? 3 : 1)
    property real plotLeft: trendChartView.plotArea ? trendChartView.plotArea.x : 42
    property real plotWidth: trendChartView.plotArea ? trendChartView.plotArea.width : Math.max(0, trendChartView.width - plotLeft - 8)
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

    function _refreshSeries() {
        keystrokeSeries.clear()
        errorSeries.clear()
        // 冒烟加载时 onCompleted 可能跑在 displayDays 绑定就绪
        // 之前（实测 undefined 读 .length 刷一条警告），故本地兜底。
        var days = displayDays || []
        for (var i = 0; i < days.length; i++) {
            var d = days[i]
            if (!_isEntry(d)) continue
            var keys = _boundedValue(d.total_keystrokes, 0, 1000000000)
            var errors = _boundedValue(d.total_errors, 0, 1000000000)
            if (Number.isFinite(keys)) keystrokeSeries.append(i, keys)
            if (Number.isFinite(errors)) errorSeries.append(i, errors)
        }
    }

    onTrendDaysChanged: _refreshSeries()
    Component.onCompleted: _refreshSeries()

    // ADR-800：ChartView 无无障碍接口，图上的值读屏静默（图例与
    // 横轴标签已由 ADR-798 可读，值没有）。摘要与画线同源，
    // 精度与纵轴刻度同款；无数据报空态，不报假 0。
    property string accessibleSummary: {
        var days = displayDays || []
        var keyCount = 0
        var keyMax = 0
        var keyLatest = 0
        var errCount = 0
        var errMax = 0
        var errLatest = 0
        for (var i = 0; i < days.length; i++) {
            if (!_isEntry(days[i]))
                continue
            var keys = _boundedValue(days[i].total_keystrokes, 0, 1000000000)
            if (Number.isFinite(keys)) {
                keyCount++
                keyLatest = keys
                if (keys > keyMax) keyMax = keys
            }
            var errors = _boundedValue(days[i].total_errors, 0, 1000000000)
            if (Number.isFinite(errors)) {
                errCount++
                errLatest = errors
                if (errors > errMax) errMax = errors
            }
        }
        if (keyCount === 0 && errCount === 0)
            return qsTr("该区间内暂无日记录")
        var parts = [qsTr("共 %1 天").arg(Math.max(keyCount, errCount))]
        if (keyCount > 0)
            parts.push(qsTr("击键最高 %1，最近 %2").arg(keyMax).arg(keyLatest))
        if (errCount > 0)
            parts.push(qsTr("错误最高 %1，最近 %2").arg(errMax).arg(errLatest))
        return parts.join(qsTr("，"))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        // 图例（ChartView 自带 legend 居底会与自定义横轴标签
        // 抢 28px 底边，故图例放图上、只做色块 + 文案）。
        RowLayout {
            Layout.fillWidth: true
            spacing: 16
            visible: hasData

            RowLayout {
                spacing: 4

                Rectangle {
                    width: 10
                    height: 10
                    radius: 5
                    color: Theme.currentTheme.colors.primaryColor
                }

                Text {
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("击键")
                }
            }

            RowLayout {
                spacing: 4

                Rectangle {
                    width: 10
                    height: 10
                    radius: 5
                    color: Theme.currentTheme.colors.systemCriticalColor
                }

                Text {
                    typography: Typography.Caption
                    color: Theme.currentTheme.colors.textSecondaryColor
                    text: qsTr("错误")
                }
            }
        }

        Item {
            id: trendChart
            Layout.fillWidth: true
            Layout.fillHeight: true

            ChartView {
                id: trendChartView
                Accessible.role: Accessible.Graphic  // ADR-800
                Accessible.name: qsTr("按日击键与错误趋势图")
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
                    id: trendAxisX
                    min: 0
                    max: Math.max(0, displayDays.length - 1)
                    labelsColor: "transparent"
                    lineVisible: false
                }

                ValueAxis {
                    id: trendAxisY
                    min: 0
                    max: axisMax
                    tickCount: 4
                    labelFormat: "%d"
                    labelsColor: Theme.currentTheme.colors.textSecondaryColor
                    gridLineColor: Theme.currentTheme.colors.dividerBorderColor
                    lineVisible: false
                }

                LineSeries {
                    id: keystrokeSeries
                    axisX: trendAxisX
                    axisY: trendAxisY
                    name: qsTr("击键")
                    color: Theme.currentTheme.colors.primaryColor
                    width: 2
                    pointsVisible: true
                }

                LineSeries {
                    id: errorSeries
                    axisX: trendAxisX
                    axisY: trendAxisY
                    name: qsTr("错误")
                    color: Theme.currentTheme.colors.systemCriticalColor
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
