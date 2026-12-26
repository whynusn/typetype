import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 单字历史轨迹正确字数折线图（Phase 35-part1，见 ADR-217）：只读展示
// CharStatsSyncSection 已加载的单字历史轨迹 payload（data.series）
// 中的每日正确字数。本组件不拉取、不补 0、不写盘、不改口径：后端
// （领域 / Service / Adapter / Bridge）一行未动，数据仍由
// buildCharStatsDailyCharHistory 一次性下发，本组件只做展示。
//
// 为什么需要这张图：击键数图（ADR-209）只给总量、错误字数图
// （ADR-215）只给错误量——“那天到底练对了多少字”只能靠总量减
// 错误量心算；错误率图（ADR-207）只给百分比，练对量同样被掩盖。
// 本轮把正确字数补齐为一张图，不另起口径：正确字数是 QML 侧由
// 既有整数口径精确派生（charCount − errorCharCount），不碰后端
// series 结构（后端的占位行全量相等断言仍以旧字段集为准），也不
// 用平均耗时反推总耗时（平均耗时已取整 1 位，反推会引入误差）。
// 正确字数是计数（字），不是百分比，故不合入错误率图（分图立场与
// ADR-159 / ADR-207 一致），也不合入击键数图（总量与其中正确量
// 是两个量，合图会把“练得多”与“练对得多”混成一条线）。
//
// 占位天画法与错误率图完全同款（ADR-207 断点语义）：
//   - 横轴是自然日历下标：series 里的每一天（含无记录占位天）都占
//     一个横坐标位置，日历间距不压缩，缺失天在图上就是一段空白；
//   - 无记录天不画点、不连线、不补 0：连续有记录天构成一段，
//     每段是独立的 LineSeries（QtCharts 单条 LineSeries 画不出缺口，
//     故用 ChartView.createSeries 按段动态建线）；
//   - 孤立单日也是一段：pointsVisible 保证单点仍可见，不因无邻点
//     而消失；练了但全错（正确字数 0）的点画在 0 刻度上，与无记录
//     天的空白可区分——把占位天画成 0 会谎称“那天练了且全错”，
//     故本组件绝不把 hasRecord 为假的天画成点。
//   - 只画正确字数一线（字）：与 ADR-159 的分图立场一致，计数与
//     百分比量纲不同，不共轴、不双轴；错误量仍在错误字数图里，
//     本轮不顺手改它。
//   - 全是占位天（无有记录天）时不画空轴，显示与文本区同款占位
//     文案，明确“无点可画”而不是“正确字数为 0”——占位天画成 0
//     会谎称“那天练了且全错”。
//   - 有记录且全错的天正确字数确为 0：该点画在 0 刻度上，与无记录
//     天的空白可区分，门控只能是 hasRecord，不能是数值是否为 0。
Item {
    // 空态塌陷（S16，ADR-448）：无有记录天时不画空轴；原空态句
    // 「暂无有记录天，折线图无点可画（无记录天不画成 0）」已删，本组件整体不占位；空态由下方逐日文本
    // 明细的「暂无轨迹」短句承接（S15 保留）。
    visible: hasData
    // 输入：Adapter charStatsDailyCharHistoryLoaded 的 series 列表，
    // 每项含 day / charCount / errorCharCount / hasRecord（与
    // build_daily_char_history 单日项同口径）。本组件只读
    // charCount、errorCharCount 与 hasRecord，不碰其余数值口径
    // （错误率仍在错误率图里，耗时各有自己的图）。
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
    function _isRecordedPoint(item) {
        return _isEntry(item) && item.hasRecord === true && Number.isFinite(_pointValue(item))
    }

    property var displaySeries: _cleanSlots(historySeries, 366)
    property var recordedSeries: {
        var kept = []
        var series = displaySeries || []
        for (var i = 0; i < series.length; i++) {
            if (_isRecordedPoint(series[i]))
                kept.push(series[i])
        }
        return kept
    }
    property bool hasData: recordedSeries && recordedSeries.length > 0
    // 正确字数 = 击键数 − 错误字数：两项均为整数，差值精确，
    // 不受平均耗时取整影响。
    function correctCount(item) {
        if (!_isEntry(item))
            return NaN
        var total = _boundedValue(item.charCount, 0, 1000000000)
        var errors = _boundedValue(item.errorCharCount, 0, 1000000000)
        if (!Number.isFinite(total) || !Number.isFinite(errors))
            return NaN
        return Math.max(0, total - errors)
    }
    function _pointValue(item) {
        return correctCount(item)
    }
    property real maxValue: {
        var m = 0
        var recorded = recordedSeries || []
        for (var i = 0; i < recorded.length; i++) {
            var v = correctCount(recorded[i])
            if (Number.isFinite(v) && v > m) m = v
        }
        return m
    }
    // 正确字数是计数（字），没有天然上限，故不设错误率图那样的
    // 100 轴顶上限；轴底 5 字（与错误字数图同款取整底线，使全错天
    // （正确字数 0）的平线仍落在可见轴内），1.15 裕度，
    // 刻度取整（字数不是小数）。
    property real axisMax: Math.max(5, Math.ceil(maxValue * 1.15))
    property int labelStride: displaySeries.length > 30 ? 6 : (displaySeries.length > 14 ? 3 : 1)
    property real plotLeft: historyChartView.plotArea ? historyChartView.plotArea.x : 42
    property real plotWidth: historyChartView.plotArea ? historyChartView.plotArea.width : Math.max(0, historyChartView.width - plotLeft - 8)
    property real axisLabelWidth: displaySeries.length > 14 ? 42 : 56

    // 折线点横坐标即日历下标：点 i 落在 plot 区的 i / (n - 1) 处，
    // 单点居中；横轴标签与点对齐（与 DailyTrendChart 同款公式，
    // 柱状图的 (i + 0.5) / n 居中公式不适用于折线，勿照搬）。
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
            series.color = Theme.currentTheme.colors.systemSuccessColor
            series.width = 2
            series.pointsVisible = true
            for (var i = 0; i < segment.length; i++) {
                var point = segment[i]
                var value = correctCount(point.item)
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
    Component.onCompleted: _refreshSeries()

    // ADR-800：ChartView 无无障碍接口，图上的值读屏静默（图例与
    // 横轴标签已由 ADR-798 可读，值没有）。摘要与画线同源，
    // 精度与纵轴刻度同款；无数据报空态，不报假 0。
    property string accessibleSummary: {
        var recorded = recordedSeries || []
        if (!hasData || recorded.length === 0)
            return qsTr("暂无有记录天")
        var latest = _pointValue(recorded[recorded.length - 1])
        return qsTr("共 %1 个有记录天，最高 %2字，最近 %3字")
            .arg(recorded.length)
            .arg(Number(maxValue).toFixed(0))
            .arg(Number(Number.isFinite(latest) ? latest : 0).toFixed(0))
    }

    ColumnLayout {
        anchors.fill: parent
        spacing: 4

        // 图例（ChartView 自带 legend 居底会与自定义横轴标签
        // 抢 28px 底边，故图例放图上、只做色块 + 文案，与
        // DailyTrendMetricChart 同款处理）。
        RowLayout {
            Layout.fillWidth: true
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
                text: qsTr("正确字数（字）")
            }
        }

        Item {
            id: historyChart
            Layout.fillWidth: true
            Layout.fillHeight: true

            ChartView {
                id: historyChartView
                Accessible.role: Accessible.Graphic  // ADR-800
                Accessible.name: qsTr("单字历史正确字数图")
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
                    labelFormat: "%d"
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
