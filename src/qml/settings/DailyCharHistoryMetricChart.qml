import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 单字历史轨迹量纲分图（Phase 31-part1，见 ADR-209）：只读展示
// CharStatsSyncSection 已加载的单字历史轨迹 payload（data.series）
// 中的单一量纲。ADR-207 明确不把平均耗时 / 击键数顺手塞进错误率
// 折线图（百分比与毫秒 / 次数量纲不同，不共轴、不双轴），本轮
// 把 ADR-207 留下的“不顺手加第二张图”补齐为两张分图：调用方
// 按量纲各实例化一份（分图而非合图，与 ADR-159 / ADR-160 的
// 分图立场一致）：
//   metricField "avgMs"     → 平均耗时（ms，主色）
//   metricField "charCount" → 击键数（次，系统成功色）
// 颜色与轴底与 DailyRankingBarChart 的同量纲榜单同款（最慢榜主色 /
// 练得最多榜成功色、轴底 10），量纲口径不另起一套。
// 本组件不拉取、不补 0、不写盘、不改口径：后端（领域 / Service /
// Adapter / Bridge）一行未动，数据仍由 buildCharStatsDailyCharHistory
// 一次性下发，本组件只做展示。
//
// 断点语义与 DailyCharHistoryChart 完全同款（ADR-207）：
//   - 横轴是自然日历下标：series 里的每一天（含无记录占位天）都占
//     一个横坐标位置，日历间距不压缩，缺失天在图上就是一段空白；
//   - 无记录天不画点、不连线、不补 0：连续有记录天构成一段，
//     每段是独立的 LineSeries（QtCharts 单条 LineSeries 画不出缺口，
//     故用 ChartView.createSeries 按段动态建线）；
//   - 孤立单日也是一段：pointsVisible 保证单点仍可见；
//   - 全是占位天（无有记录天）时不画空轴，显示“无点可画”占位
//     文案——占位天绝不画成 0ms / 0 次，那会谎称“那天练了”。
// 占位天的 avgMs / charCount 在 payload 里本就是 0.0 / 0，画成点
// 与“练了但平均耗时 0ms”无法区分，故门控只能是 hasRecord，
// 不能是数值是否为 0。
Item {
    // 空态塌陷（S16，ADR-448）：无有记录天时不画空轴；原空态句
    // 「暂无有记录天，折线图无点可画（无记录天不画成 0）」已删，本组件整体不占位；空态由下方逐日文本
    // 明细的「暂无轨迹」短句承接（S15 保留）。
    visible: hasData
    // 输入：Adapter charStatsDailyCharHistoryLoaded 的 series 列表，
    // 每项含 day / avgMs / charCount / hasRecord（与
    // build_daily_char_history 单日项同口径）。本组件只读
    // metricField 指定的那一项与 hasRecord，不碰其余数值口径
    // （错误率仍在 DailyCharHistoryChart 里）。
    property var historySeries: []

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
    function _pointValue(item) {
        if (!_isEntry(item)) return NaN
        return _boundedValue(item[metricField], 0, metricField === "charCount" ? 1000000000 : 1000000000000)
    }
    function _isRecordedPoint(item) {
        return _isEntry(item) && item.hasRecord === true && Number.isFinite(_pointValue(item))
    }
    property string metricField: "avgMs"

    property var displaySeries: _cleanSlots(historySeries, 366)
    property var recordedSeries: {
        var field = metricField
        var kept = []
        var series = displaySeries || []
        for (var i = 0; i < series.length; i++) {
            if (_isRecordedPoint(series[i]))
                kept.push(series[i])
        }
        return kept
    }
    property bool hasData: recordedSeries && recordedSeries.length > 0
    property string metricLabel: metricField === "charCount" ? qsTr("击键数") : qsTr("平均耗时")
    property string metricUnit: metricField === "charCount" ? qsTr("次") : qsTr("ms")
    property color metricColor: metricField === "charCount" ? Theme.currentTheme.colors.systemSuccessColor : Theme.currentTheme.colors.primaryColor
    // 轴底分量纲（与 DailyRankingBarChart 同款）：平均耗时 10ms、
    // 击键数 10 次，各自 1.15 裕度；不设百分比那样的 100 上限，
    // 毫秒与次数都没有天然上限。
    property real axisFloor: 10
    property real maxValue: {
        var m = 0
        var recorded = recordedSeries || []
        for (var i = 0; i < recorded.length; i++) {
            var v = _pointValue(recorded[i])
            if (Number.isFinite(v) && v > m) m = v
        }
        return m
    }
    property real axisMax: Math.max(axisFloor, Math.ceil(maxValue * 1.15))
    property string axisLabelFormat: metricField === "charCount" ? "%d" : "%.1f"
    property int labelStride: displaySeries.length > 30 ? 6 : (displaySeries.length > 14 ? 3 : 1)
    property real plotLeft: historyChartView.plotArea ? historyChartView.plotArea.x : 42
    property real plotWidth: historyChartView.plotArea ? historyChartView.plotArea.width : Math.max(0, historyChartView.width - plotLeft - 8)
    property real axisLabelWidth: displaySeries.length > 14 ? 42 : 56

    // 折线点横坐标即日历下标：点 i 落在 plot 区的 i / (n - 1) 处，
    // 单点居中；横轴标签与点对齐（与 DailyCharHistoryChart 同款
    // 公式，柱状图的 (i + 0.5) / n 居中公式不适用于折线，勿照搬）。
    function _pointX(index) {
        var n = (displaySeries || []).length
        if (n <= 1)
            return plotLeft + plotWidth / 2
        return plotLeft + (index / (n - 1)) * plotWidth
    }

    function formatDayLabel(item, index) {
        if (!_isEntry(item) || typeof item.day !== "string" || !/^\d{4}-\d{2}-\d{2}/.test(item.day))
            return String(index + 1)
        if (labelStride > 1 && index % labelStride !== 0 && index !== displaySeries.length - 1)
            return " "
        return item.day.substring(5, 10)
    }

    // 按 hasRecord 切段并逐段建线：无记录天只触发 flush，不 append；
    // 段尾与 series 尾各 flush 一次，孤立单日成段后仍以单点画出。
    // 本函数只读 item[metricField]，不读 errorRate：分图之间
    // 不共享数值口径，改一图的字段不影响另一图。
    function _refreshSeries() {
        historyChartView.removeAllSeries()
        if (!hasData)
            return
        var segment = []
        function flushSegment() {
            if (segment.length === 0)
                return
            var series = historyChartView.createSeries(ChartView.SeriesTypeLine, "", historyAxisX, historyAxisY)
            if (!series)
                return
            series.color = metricColor
            series.width = 2
            series.pointsVisible = true
            for (var i = 0; i < segment.length; i++) {
                var point = segment[i]
                var value = _pointValue(point.item)
                if (Number.isFinite(value)) series.append(point.index, value)
            }
            segment = []
        }
        var series = displaySeries || []
        for (var i = 0; i < series.length; i++) {
            var item = series[i]
            if (!_isRecordedPoint(item)) {
                flushSegment()
                continue
            }
            segment.push({index: i, item: item})
        }
        flushSegment()
    }

    onHistorySeriesChanged: _refreshSeries()
    onMetricFieldChanged: _refreshSeries()
    Component.onCompleted: _refreshSeries()

    // ADR-800：ChartView 无无障碍接口，图上的值读屏静默（图例与
    // 横轴标签已由 ADR-798 可读，值没有）。摘要与画线同源，
    // 精度与纵轴刻度同款；无数据报空态，不报假 0。
    property string accessibleSummary: {
        var recorded = recordedSeries || []
        if (!hasData || recorded.length === 0)
            return qsTr("暂无有记录天")
        var digits = axisLabelFormat === "%.1f" ? 1 : 0
        var latest = _pointValue(recorded[recorded.length - 1])
        return qsTr("%1，共 %2 个有记录天，最高 %3%4，最近 %5%4")
            .arg(metricLabel).arg(recorded.length)
            .arg(Number(maxValue).toFixed(digits)).arg(metricUnit)
            .arg(Number(Number.isFinite(latest) ? latest : 0).toFixed(digits))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        // 图例（ChartView 自带 legend 居底会与自定义横轴标签
        // 抢 28px 底边，故图例放图上、只做色块 + 文案，与
        // DailyCharHistoryChart 同款处理）。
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
            id: historyChart
            Layout.fillWidth: true
            Layout.fillHeight: true

            ChartView {
                id: historyChartView
                Accessible.role: Accessible.Graphic  // ADR-800
                Accessible.name: qsTr("单字历史%1图").arg(metricLabel)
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
                    id: historyAxisX
                    min: 0
                    max: Math.max(0, displaySeries.length - 1)
                    labelsColor: "transparent"
                    lineVisible: false
                }

                ValueAxis {
                    id: historyAxisY
                    min: 0
                    max: axisMax
                    tickCount: 4
                    labelFormat: axisLabelFormat
                    labelsColor: Theme.currentTheme.colors.textSecondaryColor
                    gridLineColor: Theme.currentTheme.colors.dividerBorderColor
                    lineVisible: false
                }
            }

            Item {
                anchors.fill: parent
                visible: hasData

                Repeater {
                    model: displaySeries

                    Text {
                        width: axisLabelWidth
                        height: 24
                        x: _pointX(index) - width / 2
                        y: parent.height - height
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        horizontalAlignment: Text.AlignHCenter
                        text: formatDayLabel(modelData, index)
                    }
                }
            }
        }

    }
}
