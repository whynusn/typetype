import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 单字历史轨迹耗时区间图（Phase 33-part1，见 ADR-213）：只读展示
// CharStatsSyncSection 已加载的单字历史轨迹 payload（data.series）
// 中的每日耗时区间。本组件不拉取、不补 0、不写盘、不改口径：后端
// （领域 / Service / Adapter / Bridge / CLI）一行未动，数据仍由
// buildCharStatsDailyCharHistory 一次性下发，本组件只做展示。
//
// 为什么需要这张图：此前三张轨迹图（错误率、平均耗时、击键数，
// ADR-207 / ADR-209）都没有画出 payload 里本来就有的 minMs /
// maxMs——平均耗时只给中心值，同一天“时快时慢”的波动幅度在图上
// 是看不见的。本轮把该区间补齐为一张图，不另起口径：同一量纲
// （毫秒）内的三条线共一轴，不双轴、不合入错误率图或击键数图
// （百分比 / 次数量纲不同，分图立场与 ADR-159 / ADR-207 一致）。
//
// 画法（三线同轴，均为毫秒）：
//   - 最快线（minMs，次要色，宽 1）、平均线（avgMs，主色，宽 2）、
//     最慢线（maxMs，次要色，宽 1）。上下界共用次要色是有意的：
//     它们是同一个区间的一对端点，不是两个独立指标，靠纵向位置
//     区分（下界在下、上界在上），平均线以主色居中可辨。
//   - 轴底 10ms、1.15 裕度，与平均耗时分图同款；毫秒没有天然
//     上限，故不设错误率图那样的 100 轴顶上限。轴顶只看 maxMs：
//     按构造 minMs <= avgMs <= maxMs（min 哨兵 0 除外，见下），
//     maxMs 定轴即覆盖三线。
//
// 断点语义与错误率图完全同款（ADR-207），另加一条 min 哨兵规则：
//   - 横轴是自然日历下标：series 里的每一天（含无记录占位天）都占
//     一个横坐标位置，日历间距不压缩，缺失天在图上就是一段空白；
//   - 无记录天不画点、不连线、不补 0：连续有记录天构成一段，
//     每段是独立的 LineSeries（QtCharts 单条 LineSeries 画不出缺口，
//     故用 ChartView.createSeries 按段动态建线）；
//   - 孤立单日也是一段：pointsVisible 保证单点仍可见；
//   - 全是占位天（无有记录天）时不画空轴，显示“无点可画”占位
//     文案——占位天绝不画成 0ms，那会谎称“那天练了”；
//   - minMs == 0 是哨兵，不是 0ms：按 DailyCharStat 实体定义，
//     minMs == 0 表示当日尚无正确击键（只有正确击键才更新 min）。
//     因此最快线在 minMs == 0 的天不断开平均 / 最慢线、只断开
//     最快线本身：该天不画最快点、不把 0 连进最快线；平均线与
//     最慢线照常画（maxMs 含错误击键的实际耗时，avgMs 含罚时，
//     均为 payload 原值，不 reinterpret）。门控仍只能是 hasRecord，
//     不能是数值是否为 0——占位天的三值本就是 0。
Item {
    // 空态塌陷（S16，ADR-448）：无有记录天时不画空轴；原空态句
    // 「暂无有记录天，折线图无点可画（无记录天不画成 0）」已删，本组件整体不占位；空态由下方逐日文本
    // 明细的「暂无轨迹」短句承接（S15 保留）。
    visible: hasData
    // 输入：Adapter charStatsDailyCharHistoryLoaded 的 series 列表，
    // 每项含 day / avgMs / minMs / maxMs / hasRecord（与
    // build_daily_char_history 单日项同口径）。本组件只读这四项
    // 与 hasRecord，不碰 errorRate / charCount（它们各有自己的图）。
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
    function _lineValue(item, field) {
        return _isEntry(item) ? _boundedValue(item[field], 0, 1000000000000) : NaN
    }
    function _pointValue(item) {
        var avg = _lineValue(item, "avgMs")
        if (Number.isFinite(avg)) return avg
        var max = _lineValue(item, "maxMs")
        if (Number.isFinite(max)) return max
        var min = _lineValue(item, "minMs")
        return (Number.isFinite(min) && min > 0) ? min : NaN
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
    property color boundColor: Theme.currentTheme.colors.textSecondaryColor
    property color avgColor: Theme.currentTheme.colors.primaryColor
    // 轴顶只看 maxMs（见文件头：maxMs 覆盖三线，min 哨兵 0 不影响轴）。
    property real maxValue: {
        var m = 0
        var recorded = recordedSeries || []
        for (var i = 0; i < recorded.length; i++) {
            // 合法 payload maxMs 覆盖三线；maxMs 非法时以其余有效线定轴防裁剪说谎。
            var fields = ["maxMs", "avgMs", "minMs"]
            for (var k = 0; k < fields.length; k++) {
                var v = _lineValue(recorded[i], fields[k])
                if (Number.isFinite(v) && v > m) m = v
            }
        }
        return m
    }
    property real axisFloor: 10
    property real axisMax: Math.max(axisFloor, Math.ceil(maxValue * 1.15))
    property string axisLabelFormat: "%.1f"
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
    // 最快线另有哨兵断点：minMs == 0 的天只 flush 最快段、不 append
    // 最快点，平均 / 最慢段不受影响、不断开。
    function _refreshSeries() {
        historyChartView.removeAllSeries()
        if (!hasData)
            return
        var minSegment = []
        var avgSegment = []
        var maxSegment = []
        function flushSegment(segment, field, color, width) {
            if (segment.length === 0)
                return
            var series = historyChartView.createSeries(ChartView.SeriesTypeLine, "", historyAxisX, historyAxisY)
            if (!series)
                return
            series.color = color
            series.width = width
            series.pointsVisible = true
            for (var i = 0; i < segment.length; i++) {
                var point = segment[i]
                var value = _lineValue(point.item, field)
                if (Number.isFinite(value)) series.append(point.index, value)
            }
            segment.length = 0
        }
        function flushAll() {
            flushSegment(minSegment, "minMs", boundColor, 1)
            flushSegment(avgSegment, "avgMs", avgColor, 2)
            flushSegment(maxSegment, "maxMs", boundColor, 1)
        }
        var series = displaySeries || []
        for (var i = 0; i < series.length; i++) {
            var item = series[i]
            if (!_isEntry(item) || item.hasRecord !== true) {
                flushAll()
                continue
            }
            // min 哨兵：minMs == 0 表示当日无正确击键，不是 0ms，
            // 故该天最快线断开、不画点；平均 / 最慢线照常续段。
            // ADR-725：各线非法值只断本线，不补 0、不拖累其余线。
            var minValue = _lineValue(item, "minMs")
            if (Number.isFinite(minValue) && minValue > 0) {
                minSegment.push({index: i, item: item})
            } else {
                flushSegment(minSegment, "minMs", boundColor, 1)
            }
            if (Number.isFinite(_lineValue(item, "avgMs")))
                avgSegment.push({index: i, item: item})
            else
                flushSegment(avgSegment, "avgMs", avgColor, 2)
            if (Number.isFinite(_lineValue(item, "maxMs")))
                maxSegment.push({index: i, item: item})
            else
                flushSegment(maxSegment, "maxMs", boundColor, 1)
        }
        flushAll()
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
        var last = recorded[recorded.length - 1]
        var parts = [qsTr("共 %1 个有记录天").arg(recorded.length)]
        var minMs = _lineValue(last, "minMs")
        var avgMs = _lineValue(last, "avgMs")
        var maxMs = _lineValue(last, "maxMs")
        // minMs 哨兵 0 不是真最快（见文件头），不进摘要谎称 0 毫秒
        if (Number.isFinite(minMs) && minMs > 0)
            parts.push(qsTr("最近一天最快 %1 毫秒").arg(minMs.toFixed(1)))
        if (Number.isFinite(avgMs))
            parts.push(qsTr("平均 %1 毫秒").arg(avgMs.toFixed(1)))
        if (Number.isFinite(maxMs))
            parts.push(qsTr("最慢 %1 毫秒").arg(maxMs.toFixed(1)))
        parts.push(qsTr("区间最高 %1 毫秒").arg(Number(maxValue).toFixed(1)))
        return parts.join(qsTr("，"))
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
                color: boundColor
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最快（minMs）")
            }

            Rectangle {
                width: 10
                height: 10
                radius: 5
                color: avgColor
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("平均（avgMs）")
            }

            Rectangle {
                width: 10
                height: 10
                radius: 5
                color: boundColor
            }

            Text {
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
                text: qsTr("最慢（maxMs，单位：ms）")
            }
        }

        Item {
            id: historyChart
            Layout.fillWidth: true
            Layout.fillHeight: true

            ChartView {
                id: historyChartView
                Accessible.role: Accessible.Graphic  // ADR-800
                Accessible.name: qsTr("单字历史耗时区间图")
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
