import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 按日单字榜单柱状图（Phase 10-part3，见 ADR-160）：只读展示
// CharStatsSyncSection 已加载的按日榜单 payload（data 三榜）中的
// 单一榜单。Phase 9-part3 的三榜量纲不同（错误率 %、平均耗时
// ms、练习次数 次），故本组件一次只画一个榜单，调用方按榜单
// 各实例化一份（分图而非合图，与 ADR-159 的分图立场一致）：
//   metricField "errorRate"  → 最弱榜（%，系统警示色）
//   metricField "avgMs"      → 最慢榜（ms，主色）
//   metricField "charCount"  → 练得最多榜（次，系统成功色）
// 本组件不拉取、不写盘：只画 Loaded 已下发的榜单原样，空榜
// （无达标字）显示与文本区同款“暂无达标字”占位，不画空轴；
// 后端（领域 / Service / Adapter / Bridge）一行未动，数据仍由
// buildCharStatsDailyRanking 一次性下发，本组件只做展示。
// 柱横坐标照搬 ProfileTrendChart 的 (i + 0.5) / n 居中公式：
// 柱是等宽条带，标签与柱中心对齐（折线图的 i / (n - 1) 落点
// 公式不适用于柱状图，勿照搬 DailyTrendChart）。
Item {
    // 输入：Adapter charStatsDailyRankingLoaded 三榜之一的条目
    // 列表，每项含 ch / errorRate / avgMs / charCount（与
    // DailyCharStat.to_dict() 同口径）。本组件只读 metricField
    // 指定的那一项，不碰其余两项。
    property var rankingEntries: []
    property string metricField: "errorRate"
    property string chartTitle: ""

    property var displayEntries: rankingEntries || []
    property bool hasData: displayEntries && displayEntries.length > 0
    property string metricUnit: metricField === "avgMs" ? qsTr("ms") : (metricField === "charCount" ? qsTr("次") : qsTr("%"))
    property color metricColor: metricField === "avgMs" ? Theme.currentTheme.colors.primaryColor : (metricField === "charCount" ? Theme.currentTheme.colors.systemSuccessColor : Theme.currentTheme.colors.systemCriticalColor)
    // 轴底分量纲：错误率 5%、平均耗时 10ms、练习次数 10 次，
    // 各自 1.15 裕度（与 DailyTrendChart / DailyTrendMetricChart
    // 同款裕度）；计数榜用整数刻度，率与耗时用一位小数刻度。
    property real axisFloor: metricField === "errorRate" ? 5 : 10
    property real maxValue: {
        var m = 0
        var entries = displayEntries || []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (!e) continue
            var v = Number(e[metricField])
            if (!isNaN(v) && v > m) m = v
        }
        return m
    }
    property real axisMax: Math.max(axisFloor, Math.ceil(maxValue * 1.15))
    property string axisLabelFormat: metricField === "charCount" ? "%d" : "%.1f"
    property var chartCategories: {
        var cats = []
        var entries = displayEntries || []
        for (var i = 0; i < entries.length; i++) {
            if (entries[i]) cats.push(entries[i].ch ? String(entries[i].ch) : "")
        }
        return cats
    }
    property var chartValues: {
        var vals = []
        var entries = displayEntries || []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (!e) continue
            var v = Number(e[metricField])
            vals.push(isNaN(v) ? 0 : v)
        }
        return vals
    }
    property real plotLeft: rankingChartView.plotArea ? rankingChartView.plotArea.x : 42
    property real plotWidth: rankingChartView.plotArea ? rankingChartView.plotArea.width : Math.max(0, rankingChartView.width - plotLeft - 8)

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
                text: chartTitle + "（" + metricUnit + "）"
            }
        }

        Item {
            id: rankingChart
            Layout.fillWidth: true
            Layout.fillHeight: true

            ChartView {
                id: rankingChartView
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

                BarCategoryAxis {
                    id: rankingAxisX
                    categories: chartCategories
                    labelsColor: "transparent"
                    lineVisible: false
                }

                ValueAxis {
                    id: rankingAxisY
                    min: 0
                    max: axisMax
                    tickCount: 4
                    labelFormat: axisLabelFormat
                    labelsColor: Theme.currentTheme.colors.textSecondaryColor
                    gridLineColor: Theme.currentTheme.colors.dividerBorderColor
                    lineVisible: false
                }

                BarSeries {
                    axisX: rankingAxisX
                    axisY: rankingAxisY
                    barWidth: displayEntries.length > 20 ? 0.45 : 0.72
                    labelsVisible: false

                    BarSet {
                        label: chartTitle
                        values: chartValues
                        color: metricColor
                        borderColor: metricColor
                    }
                }
            }

            Item {
                anchors.fill: parent
                visible: hasData

                Repeater {
                    model: displayEntries

                    Text {
                        width: 24
                        height: 24
                        x: plotLeft + ((index + 0.5) / Math.max(1, displayEntries.length)) * plotWidth - width / 2
                        y: parent.height - height
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        text: modelData ? modelData.ch : ""
                    }
                }
            }

            // 无数据占位（已加载但该日无达标字时）
            EmptyState {
                anchors.centerIn: parent
                text: qsTr("暂无达标字")
                visible: !hasData
            }
        }
    }
}
