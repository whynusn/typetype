import QtQuick 2.15
import QtQuick.Layouts 1.15
import QtCharts
import RinUI
import "../components"

// 个人中心打字趋势区块：指标切换（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准，Phase 52-part1
// 引入字数与耗时切换，Phase 53-part1 补错误字第三指标，Phase 54-part1
// 补正确字第四指标，Phase 55-part1 补正确率第五指标，Phase 56-part1
// 补速度第六指标，Phase 61-part1 补场次第七指标，Phase 62-part1
// 补最高速度第八指标，Phase 63-part1 补键准第九指标，Phase 64-part1
// 补峰值速度第十指标，Phase 69-part1
// 补平均峰值速度第十一指标，Phase 71-part1
// 补平均正确率第十二指标，Phase 72-part1
// 补总击键数第十三指标，Phase 73-part1
// 补总修正次数第十四指标，Phase 74-part1
// 补总退格次数第十五指标，Phase 75-part1
// 补总标顶次数第十六指标，Phase 76-part1
// 补平均码长第十七指标，Phase 77-part1
// 补平均打词率第十八指标，Phase 78-part1
// 补峰值码长第十九指标，Phase 79-part1
// 补平均峰值码长第二十指标，Phase 80-part1
// 补峰值击键第二十一指标，Phase 81-part1
// 补平均峰值击键第二十二指标，Phase 82-part1
// 补平均击键第二十三指标，Phase 84-part1
// 补平均有效速度第二十四指标，Phase 85-part1
// 补峰值有效速度第二十五指标，Phase 86-part1
// 补峰值正确率第二十六指标，Phase 87-part1
// 补峰值打词率第二十七指标，Phase 88-part1
// 补峰值键准第二十八指标，Phase 89-part1
// 补平均错字第二十九指标，Phase 90-part1
// 补峰值错字第三十指标，Phase 91-part1
// 补平均修正第三十一指标，Phase 92-part1
// 补峰值修正第三十二指标，Phase 93-part1
// 补平均退格第三十三指标，Phase 94-part1
// 补峰值退格第三十四指标，Phase 95-part1
// 补平均标顶第三十五指标，Phase 96-part1
// 补峰值标顶第三十六指标，Phase 97-part1
// 补平均耗时第三十七指标，Phase 98-part1
// 补峰值耗时第三十八指标，Phase 99-part1
// 补平均字数第三十九指标，Phase 100-part1
// 补峰值字数第四十指标，Phase 101-part1
// 补平均正确字数第四十一指标，Phase 102-part1
// 补峰值正确字数第四十二指标，Phase 103-part1
// 补平均击键总数第四十三指标，Phase 104-part1
// 补峰值击键总数第四十四指标，Phase 105-part1
// 补总击键总数第四十五指标，Phase 127-part1
// 补平均最慢字耗时第四十六指标，Phase 127-part1
// 补平均最长连对第四十七指标，Phase 131-part1
// 补平均最长连错第四十八指标，Phase 132-part1
// 补峰值最长连对第四十九指标）
// + 趋势范围切换 + 柱状趋势图 + 自定义横轴标签 + 无数据占位。
// 范围切换、指标切换、趋势数据派生（最大值/轴上限/标签步长/
// 绘图区几何/图表值与分类）、横轴标签格式化与无数据占位自洽于
// 本组件，页面不再持有任何趋势状态与图表逻辑；桥接经上下文
// appBridge 直引，不另设 bridge 属性（与 settings/ 区块约定一致）。
// 间距常量取自原页面根属性：__sm 为 8、__md 为 16，组件内自给。
Frame {
    // 快照输入（ADR-146 子部分 3）：页面持有活动期快照并下发，
    // 本组件不再直绑桥接历史属性，避免缓存页面在离开后重算。
    // 范围切换仍调 appBridge.setTrendRange（动作类调用，页面活动期
    // Connections 会随摘要信号刷新本快照）。
    property var typingHistoryDailyTrend: []

    readonly property int __sm: 8
    readonly property int __md: 16
    radius: 8
    padding: __md

    // ADR-468：指标分组模型——每组是扁平下标数组（组内顺序与旧扁平条一致）；
    // 五组下标合起来恰好是 0..48 的一个划分（总量 10 / 速率 3 / 平均 16 /
    // 峰值 17 / 平均峰值 3）；图表只认扁平下标，组只是导航。分组依据是
    // 指标名自带的前缀（总量无前缀、速率是周期率值、平均/峰值/平均峰值
    // 按前缀归组），不新发明分类。
    readonly property var metricGroupFlatIndices: [
        [0, 1, 2, 3, 6, 12, 13, 14, 15, 44],
        [4, 5, 8],
        [11, 16, 17, 22, 23, 28, 30, 32, 34, 36, 38, 40, 42, 45, 46, 47],
        [7, 9, 18, 20, 24, 25, 26, 27, 29, 31, 33, 35, 37, 39, 41, 43, 48],
        [10, 19, 21]
    ]
    // 每组内记住的上次位置（切组回来不丢选中项）；初始各组第 0 项。
    property var metricGroupPositions: [0, 0, 0, 0, 0]
    // 当前组（0 总量 / 1 速率 / 2 平均 / 3 峰值 / 4 平均峰值）。
    property int metricGroupIndex: 0
    onMetricGroupIndexChanged: {
        if (metricGroupIndex < 0 || metricGroupIndex > 4)
            metricGroupIndex = 0
    }
    // 五组条的 id，顺序与分组模型同序，供 Flickable 与切组逻辑取当前条。
    readonly property var metricGroupSelectors: [
        trendMetricSelectorTotals,
        trendMetricSelectorRates,
        trendMetricSelectorAverages,
        trendMetricSelectorPeaks,
        trendMetricSelectorAvgPeaks
    ]

    ColumnLayout {
        anchors.fill: parent
        spacing: __sm

        // ADR-468：扁平下标的唯一持有者（非可视 Item，选型模型）：五组条
        // 只写它的 currentIndex，图表只读它的 currentIndex（`metricIndex`
        // 绑定行保持原样，121 个按字面钉死该行的 Phase 静态测试不用动）。
        // 必须放在 ColumnLayout 内、且 visible: false（布局忽略不可见项，
        // 不占高度、不吃 spacing）。教训：它一开始是 Frame 的直接子项
        // （放在 ColumnLayout 之前），结果 Frame 的 implicitHeight 从
        // 252 塌到 32（只剩 padding），Frame 的 clip: true 把标题行下半
        // 与整张趋势图都裁掉——截图复核抓到，见 ADR-468。
        Item {
            id: trendMetricSelector
            objectName: "trendMetricSelector"
            visible: false
            property int currentIndex: 0  // 默认"字数"（扁平下标 0）
        }

        // ADR-820：标题行改 GridLayout——指标条视口被标题+范围
        // 切换挤到 150%×560 只剩 49px、200%×560 为 0（指标项
        // 整体不可见）；视口将小于 120×倍率时指标条落到第二行
        // 独占整宽，标题与范围切换仍同行。宽窗/100% 单行三列，
        // 几何与原 RowLayout 一致。
        GridLayout {
            id: trendTitleGrid
            Layout.fillWidth: true
            // 嵌套 GridLayout 的 fillWidth 不拉伸（探针实证：宽窗仍
            // 停在隐式宽 470），显式给父列宽。
            Layout.preferredWidth: parent.width
            columns: _trendTitleStacked ? 2 : 3
            columnSpacing: 5
            rowSpacing: 8

            readonly property bool _trendTitleStacked: width > 0
                && width < trendTitleText.implicitWidth
                    + trendRangeSelector.implicitWidth
                    + 120 * Utils.textScale + 10

            Text {
                id: trendTitleText
                Layout.row: 0
                Layout.column: 0
                typography: Typography.BodyStrong
                text: qsTr("打字趋势")
            }


            // Phase 52-part1：指标切换（字数 / 耗时），缺省字数；
            // Phase 53-part1：补第三指标“错误字”，仍缺省字数；
            // Phase 54-part1：补第四指标“正确字”，仍缺省字数；
            // Phase 55-part1：补第五指标“正确率”，仍缺省字数；
            // Phase 56-part1：补第六指标“速度”，仍缺省字数；
            // Phase 61-part1：补第七指标“场次”，仍缺省字数；
            // Phase 62-part1：补第八指标“最高速度”，仍缺省字数；
            // Phase 63-part1：补第九指标“键准”，仍缺省字数；
            // Phase 64-part1：补第十指标“峰值速度”，仍缺省字数；
            // Phase 69-part1：补第十一指标“平均峰值速度”，仍缺省字数；
            // Phase 71-part1：补第十二指标“平均正确率”，仍缺省字数；
            // Phase 72-part1：补第十三指标“总击键数”，仍缺省字数；
            // Phase 73-part1：补第十四指标“总修正次数”，仍缺省字数；
            // Phase 74-part1：补第十五指标“总退格次数”，仍缺省字数；
            // Phase 75-part1：补第十六指标“总标顶次数”，仍缺省字数；
            // Phase 76-part1：补第十七指标“平均码长”，仍缺省字数；
            // Phase 77-part1：补第十八指标“平均打词率”，仍缺省字数；
            // Phase 78-part1：补第十九指标“峰值码长”，仍缺省字数；
            // Phase 79-part1：补第二十指标“平均峰值码长”，仍缺省字数；
            // Phase 80-part1：补第二十一指标“峰值击键”，仍缺省字数；
            // Phase 81-part1：补第二十二指标“平均峰值击键”，仍缺省字数；
            // Phase 82-part1：补第二十三指标“平均击键”，仍缺省字数；
            // Phase 84-part1：补第二十四指标“平均有效速度”，仍缺省字数；
            // Phase 85-part1：补第二十五指标“峰值有效速度”，仍缺省字数；
            // Phase 86-part1：补第二十六指标“峰值正确率”，仍缺省字数；
            // Phase 87-part1：补第二十七指标“峰值打词率”，仍缺省字数；
            // Phase 88-part1：补第二十八指标“峰值键准”，仍缺省字数；
            // Phase 89-part1：补第二十九指标“平均错字”，仍缺省字数；
            // Phase 90-part1：补第三十指标“峰值错字”，仍缺省字数；
            // Phase 91-part1：补第三十一指标“平均修正”，仍缺省字数；
            // Phase 92-part1：补第三十二指标“峰值修正”，仍缺省字数；
            // Phase 93-part1：补第三十三指标“平均退格”，仍缺省字数；
            // Phase 94-part1：补第三十四指标“峰值退格”，仍缺省字数；
            // Phase 95-part1：补第三十五指标“平均标顶”，仍缺省字数；
            // Phase 96-part1：补第三十六指标“峰值标顶”，仍缺省字数；
            // Phase 97-part1：补第三十七指标“平均耗时”，仍缺省字数；
            // Phase 98-part1：补第三十八指标“峰值耗时”，仍缺省字数；
            // Phase 99-part1：补第三十九指标“平均字数”，仍缺省字数；
            // Phase 100-part1：补第四十指标“峰值字数”，仍缺省字数；
            // Phase 101-part1：补第四十一指标“平均正确字数”，仍缺省字数；
            // Phase 102-part1：补第四十二指标“峰值正确字数”，仍缺省字数；
            // Phase 103-part1：补第四十三指标“平均击键总数”，仍缺省字数；
            // Phase 104-part1：补第四十四指标“峰值击键总数”，仍缺省字数；
            // Phase 105-part1：补第四十五指标“总击键总数”，仍缺省字数；
            // Phase 127-part1：补第四十六指标“平均最慢字耗时”，仍缺省字数；
            // Phase 131-part1：补第四十七指标“平均最长连对”，仍缺省字数；
            // Phase 132-part1：补第四十八指标“平均最长连错”，仍缺省字数；
            // Phase 133-part1：补第四十九指标“峰值最长连对”，仍缺省字数；
            // 只切换本组件的绘图指标，不调 appBridge、不改范围切换。
            // ADR-466：49 项指标条约 4400px，裸放在标题行会把范围切换
            // 挤出 1024px 视口（「按月」点不到，真机同款）；包一层横向
            // Flickable，条内横向滚动，范围切换固定在行尾可达。
            // ADR-467：键盘跟随滚动——Tab/方向键走到视口外的指标项时，
            // Flickable 把该项滚回视口内（只跟当前项，不动鼠标滚轮行为）。
            Flickable {
                id: trendMetricFlickable
                objectName: "trendMetricFlickable"
                Layout.row: trendTitleGrid._trendTitleStacked ? 1 : 0
                Layout.column: trendTitleGrid._trendTitleStacked ? 0 : 1
                Layout.columnSpan: trendTitleGrid._trendTitleStacked ? 2 : 1
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredHeight: activeMetricSelector ? activeMetricSelector.implicitHeight : 0
                contentWidth: activeMetricSelector ? activeMetricSelector.implicitWidth : 0
                contentHeight: activeMetricSelector ? activeMetricSelector.implicitHeight : 0
                flickableDirection: Flickable.HorizontalFlick
                clip: true

                readonly property var activeMetricSelector: metricGroupSelectors[metricGroupIndex]

                // 把第 index 项完整滚进视口：已在视口内不动；左侧出界贴左沿，
                // 右侧出界贴右沿；两端钳制在 [0, contentWidth - width]。
                // ADR-468：index 是当前组内的位置，项取自当前组条。
                function ensureMetricVisible(index) {
                    if (typeof index !== "number"
                            || !Number.isFinite(index)
                            || Math.trunc(index) !== index
                            || index < 0 || !Number.isFinite(width)
                            || !Number.isFinite(contentWidth)
                            || width <= 0 || contentWidth <= width)
                        return
                    var sel = activeMetricSelector
                    if (!sel)
                        return
                    var item = sel.itemAt(index)
                    if (!item || item.width <= 0)
                        return
                    var p = item.mapToItem(contentItem, 0, 0)
                    var maxX = Math.max(0, contentWidth - width)
                    if (p.x < contentX)
                        contentX = Math.max(0, p.x)
                    else if (p.x + item.width > contentX + width)
                        contentX = Math.min(maxX, p.x + item.width - width)
                }

                // ADR-468：总量组（10 项，扁平下标 0/1/2/3/6/12/13/14/15/44）。
                Segmented {
                    id: trendMetricSelectorTotals
                    objectName: "trendMetricSelectorTotals"
                    Accessible.name: qsTr("总量指标")  // ADR-799：PageTabList 组名
                    visible: metricGroupIndex === 0
                    currentIndex: 0  // 默认"字数"

                    // ADR-467 同款：选中项变化与 Tab 进入时把当前项滚回视口内。
                    onCurrentIndexChanged: {
                        if (metricGroupIndex !== 0)
                            return
                        if (typeof currentIndex !== "number"
                                || Math.trunc(currentIndex) !== currentIndex
                                || currentIndex < 0
                                || currentIndex
                                    >= metricGroupFlatIndices[0].length)
                            return
                        metricGroupPositions[0] = currentIndex
                        trendMetricSelector.currentIndex = metricGroupFlatIndices[0][currentIndex]
                        trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }
                    onActiveFocusChanged: {
                        if (activeFocus)
                            trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }

                    SegmentedItem { text: qsTr("字数") }
                    SegmentedItem { text: qsTr("耗时") }
                    SegmentedItem { text: qsTr("错误字") }
                    SegmentedItem { text: qsTr("正确字") }
                    SegmentedItem { text: qsTr("场次") }
                    SegmentedItem { text: qsTr("总击键数") }
                    SegmentedItem { text: qsTr("总修正次数") }
                    SegmentedItem { text: qsTr("总退格次数") }
                    SegmentedItem { text: qsTr("总标顶次数") }
                    SegmentedItem { text: qsTr("总击键总数") }
                }

                // ADR-468：速率组（3 项，扁平下标 4/5/8）。
                Segmented {
                    id: trendMetricSelectorRates
                    objectName: "trendMetricSelectorRates"
                    Accessible.name: qsTr("速率指标")  // ADR-799：PageTabList 组名
                    visible: metricGroupIndex === 1
                    currentIndex: 0  // 默认"正确率"

                    // ADR-467 同款：选中项变化与 Tab 进入时把当前项滚回视口内。
                    onCurrentIndexChanged: {
                        if (metricGroupIndex !== 1)
                            return
                        if (typeof currentIndex !== "number"
                                || Math.trunc(currentIndex) !== currentIndex
                                || currentIndex < 0
                                || currentIndex
                                    >= metricGroupFlatIndices[1].length)
                            return
                        metricGroupPositions[1] = currentIndex
                        trendMetricSelector.currentIndex = metricGroupFlatIndices[1][currentIndex]
                        trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }
                    onActiveFocusChanged: {
                        if (activeFocus)
                            trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }

                    SegmentedItem { text: qsTr("正确率") }
                    SegmentedItem { text: qsTr("速度") }
                    SegmentedItem { text: qsTr("键准") }
                }

                // ADR-468：平均组（16 项，扁平下标 11/16/17/22/23/28/30/32/34/36/38/40/42/45/46/47）。
                Segmented {
                    id: trendMetricSelectorAverages
                    objectName: "trendMetricSelectorAverages"
                    Accessible.name: qsTr("平均指标")  // ADR-799：PageTabList 组名
                    visible: metricGroupIndex === 2
                    currentIndex: 0  // 默认"平均正确率"

                    // ADR-467 同款：选中项变化与 Tab 进入时把当前项滚回视口内。
                    onCurrentIndexChanged: {
                        if (metricGroupIndex !== 2)
                            return
                        if (typeof currentIndex !== "number"
                                || Math.trunc(currentIndex) !== currentIndex
                                || currentIndex < 0
                                || currentIndex
                                    >= metricGroupFlatIndices[2].length)
                            return
                        metricGroupPositions[2] = currentIndex
                        trendMetricSelector.currentIndex = metricGroupFlatIndices[2][currentIndex]
                        trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }
                    onActiveFocusChanged: {
                        if (activeFocus)
                            trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }

                    SegmentedItem { text: qsTr("平均正确率") }
                    SegmentedItem { text: qsTr("平均码长") }
                    SegmentedItem { text: qsTr("平均打词率") }
                    SegmentedItem { text: qsTr("平均击键") }
                    SegmentedItem { text: qsTr("平均有效速度") }
                    SegmentedItem { text: qsTr("平均错字") }
                    SegmentedItem { text: qsTr("平均修正") }
                    SegmentedItem { text: qsTr("平均退格") }
                    SegmentedItem { text: qsTr("平均标顶") }
                    SegmentedItem { text: qsTr("平均耗时") }
                    SegmentedItem { text: qsTr("平均字数") }
                    SegmentedItem { text: qsTr("平均正确字数") }
                    SegmentedItem { text: qsTr("平均击键总数") }
                    SegmentedItem { text: qsTr("平均最慢字耗时") }
                    SegmentedItem { text: qsTr("平均最长连对") }
                    SegmentedItem { text: qsTr("平均最长连错") }
                }

                // ADR-468：峰值组（17 项，扁平下标 7/9/18/20/24/25/26/27/29/31/33/35/37/39/41/43/48）。
                Segmented {
                    id: trendMetricSelectorPeaks
                    objectName: "trendMetricSelectorPeaks"
                    Accessible.name: qsTr("峰值指标")  // ADR-799：PageTabList 组名
                    visible: metricGroupIndex === 3
                    currentIndex: 0  // 默认"最高速度"

                    // ADR-467 同款：选中项变化与 Tab 进入时把当前项滚回视口内。
                    onCurrentIndexChanged: {
                        if (metricGroupIndex !== 3)
                            return
                        if (typeof currentIndex !== "number"
                                || Math.trunc(currentIndex) !== currentIndex
                                || currentIndex < 0
                                || currentIndex
                                    >= metricGroupFlatIndices[3].length)
                            return
                        metricGroupPositions[3] = currentIndex
                        trendMetricSelector.currentIndex = metricGroupFlatIndices[3][currentIndex]
                        trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }
                    onActiveFocusChanged: {
                        if (activeFocus)
                            trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }

                    SegmentedItem { text: qsTr("最高速度") }
                    SegmentedItem { text: qsTr("峰值速度") }
                    SegmentedItem { text: qsTr("峰值码长") }
                    SegmentedItem { text: qsTr("峰值击键") }
                    SegmentedItem { text: qsTr("峰值有效速度") }
                    SegmentedItem { text: qsTr("峰值正确率") }
                    SegmentedItem { text: qsTr("峰值打词率") }
                    SegmentedItem { text: qsTr("峰值键准") }
                    SegmentedItem { text: qsTr("峰值错字") }
                    SegmentedItem { text: qsTr("峰值修正") }
                    SegmentedItem { text: qsTr("峰值退格") }
                    SegmentedItem { text: qsTr("峰值标顶") }
                    SegmentedItem { text: qsTr("峰值耗时") }
                    SegmentedItem { text: qsTr("峰值字数") }
                    SegmentedItem { text: qsTr("峰值正确字数") }
                    SegmentedItem { text: qsTr("峰值击键总数") }
                    SegmentedItem { text: qsTr("峰值最长连对") }
                }

                // ADR-468：平均峰值组（3 项，扁平下标 10/19/21）。
                Segmented {
                    id: trendMetricSelectorAvgPeaks
                    objectName: "trendMetricSelectorAvgPeaks"
                    Accessible.name: qsTr("平均峰值指标")  // ADR-799：PageTabList 组名
                    visible: metricGroupIndex === 4
                    currentIndex: 0  // 默认"平均峰值速度"

                    // ADR-467 同款：选中项变化与 Tab 进入时把当前项滚回视口内。
                    onCurrentIndexChanged: {
                        if (metricGroupIndex !== 4)
                            return
                        if (typeof currentIndex !== "number"
                                || Math.trunc(currentIndex) !== currentIndex
                                || currentIndex < 0
                                || currentIndex
                                    >= metricGroupFlatIndices[4].length)
                            return
                        metricGroupPositions[4] = currentIndex
                        trendMetricSelector.currentIndex = metricGroupFlatIndices[4][currentIndex]
                        trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }
                    onActiveFocusChanged: {
                        if (activeFocus)
                            trendMetricFlickable.ensureMetricVisible(currentIndex)
                    }

                    SegmentedItem { text: qsTr("平均峰值速度") }
                    SegmentedItem { text: qsTr("平均峰值码长") }
                    SegmentedItem { text: qsTr("平均峰值击键") }
                }
            }

            // ADR-820：范围条包横向 Flickable——堆叠行里标题+范围
            // 隐式宽 470 超卡内宽 433 时范围条在视口内横滚、选中项
            // 跟随；放得下时视口=隐式宽，几何不变。
            Flickable {
                id: trendRangeFlickable
                objectName: "trendRangeFlickable"
                Layout.row: 0
                Layout.column: trendTitleGrid._trendTitleStacked ? 1 : 2
                Layout.minimumWidth: 0
                Layout.preferredWidth: trendTitleGrid._trendTitleStacked
                    ? Math.min(trendRangeSelector.implicitWidth,
                               Math.max(0, trendTitleGrid.width
                                           - trendTitleText.implicitWidth - 5))
                    : trendRangeSelector.implicitWidth
                Layout.preferredHeight: trendRangeSelector.implicitHeight
                contentWidth: trendRangeSelector.implicitWidth
                contentHeight: trendRangeSelector.implicitHeight
                flickableDirection: Flickable.HorizontalFlick
                clip: true

                function ensureRangeVisible(index) {
                    if (typeof index !== "number"
                            || !Number.isFinite(index)
                            || Math.trunc(index) !== index
                            || index < 0 || !Number.isFinite(width)
                            || !Number.isFinite(contentWidth)
                            || width <= 0 || contentWidth <= width)
                        return
                    var item = trendRangeSelector.itemAt(index)
                    if (!item || item.width <= 0)
                        return
                    var maxX = Math.max(0, contentWidth - width)
                    if (item.x < contentX)
                        contentX = Math.max(0, item.x)
                    else if (item.x + item.width > contentX + width)
                        contentX = Math.min(maxX, item.x + item.width - width)
                }

            Segmented {
                id: trendRangeSelector
                Accessible.name: qsTr("趋势范围")  // ADR-799：PageTabList 组名
                currentIndex: 1  // 默认"按天"

                SegmentedItem { text: qsTr("按小时") }
                SegmentedItem { text: qsTr("按天") }
                SegmentedItem { text: qsTr("按周") }
                SegmentedItem { text: qsTr("按月") }

                onCurrentIndexChanged: {
                    if (typeof currentIndex !== "number"
                            || Math.trunc(currentIndex) !== currentIndex
                            || currentIndex < 0 || currentIndex > 3) return
                    trendRangeFlickable.ensureRangeVisible(currentIndex)
                    var range = ["hour", "day", "week", "month"][currentIndex]
                    if (appBridge
                            && typeof appBridge.setTrendRange === "function")
                        appBridge.setTrendRange(range)
                }
                onActiveFocusChanged: {
                    if (activeFocus)
                        trendRangeFlickable.ensureRangeVisible(currentIndex)
                }
            }
            }
        }

        // ADR-469：分组切换移出标题行，单独成行——ADR-468 把它放在标题
        // 行，约 294px，指标条视口被压到约 276px（1024px 下一次只见约
        // 3 项）；单独成行后指标条独占标题行整宽（标题 + 范围切换之外），
        // 1024px 下一次约见 7 项。五组仍全可见（不是下拉），布局自己说
        // 明分组，不靠隐藏状态；卡片只多一行高（约 32px + 8px 间距），
        // 趋势图高度不动。
        // ADR-468：分组切换（总量 / 速率 / 平均 / 峰值 / 平均峰值）；
        // 切组即把该组记住的位置写回对应条并同步扁平下标（条的
        // currentIndex 不变时不触发其 onCurrentIndexChanged，故这里
        // 直接同步，不依赖条的处理器）。
        // ADR-469：Tab 链按树顺序走（指标条 → 范围切换 → 分组切换 →
        // 图表），分组按钮在链上位于指标条之后；为保住 ADR-468 的键盘
        // 短路（点分组 → Tab 进条），每颗分组按钮另挂 KeyNavigation.tab
        // 直跳当前组条的当前按钮。目标必须是 currentItem（按钮本身）：
        // 探针实测 Tab 到 TabBar 本体时焦点落在 Segmented 根上，方向键
        // 不走（ADR-467 同款：forceActiveFocus 打 TabBar 本体无效）；
        // TabBar 本体不接焦点，挂根上也无效。Shift+Tab 从条回分组走
        // 默认链（条 → 范围 → 分组），不另接线。
        RowLayout {
            Layout.fillWidth: true

            // ADR-820：分组条 200% 宽 462 超卡内宽 433，末项被挤出
            // 卡外；包横向 Flickable（与指标条/来源条同款），选中项
            // 跟随滚动。放得下时不滚动、几何不变。
            Flickable {
                id: trendMetricGroupFlickable
                objectName: "trendMetricGroupFlickable"
                Layout.fillWidth: true
                Layout.minimumWidth: 0
                Layout.preferredHeight: trendMetricGroupSelector.implicitHeight
                contentWidth: trendMetricGroupSelector.implicitWidth
                contentHeight: trendMetricGroupSelector.implicitHeight
                flickableDirection: Flickable.HorizontalFlick
                clip: true

                function ensureGroupVisible(index) {
                    if (typeof index !== "number"
                            || !Number.isFinite(index)
                            || Math.trunc(index) !== index
                            || index < 0 || !Number.isFinite(width)
                            || !Number.isFinite(contentWidth)
                            || width <= 0 || contentWidth <= width)
                        return
                    var item = trendMetricGroupSelector.itemAt(index)
                    if (!item || item.width <= 0)
                        return
                    var maxX = Math.max(0, contentWidth - width)
                    if (item.x < contentX)
                        contentX = Math.max(0, item.x)
                    else if (item.x + item.width > contentX + width)
                        contentX = Math.min(maxX, item.x + item.width - width)
                }

            Segmented {
                id: trendMetricGroupSelector
                objectName: "trendMetricGroupSelector"
                Accessible.name: qsTr("指标分组")  // ADR-799：PageTabList 组名
                currentIndex: 0  // 默认"总量"

                SegmentedItem {
                    text: qsTr("总量")
                    KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem
                }
                SegmentedItem {
                    text: qsTr("速率")
                    KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem
                }
                SegmentedItem {
                    text: qsTr("平均")
                    KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem
                }
                SegmentedItem {
                    text: qsTr("峰值")
                    KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem
                }
                SegmentedItem {
                    text: qsTr("平均峰值")
                    KeyNavigation.tab: metricGroupSelectors[metricGroupIndex].currentItem
                }

                onCurrentIndexChanged: {
                    // ADR-725：组下标/组内位置毒化不写状态不裸崩
                    // （flatIndices[99][pos] 曾直达崩溃）。
                    if (typeof currentIndex !== "number"
                            || Math.trunc(currentIndex) !== currentIndex
                            || currentIndex < 0
                            || currentIndex >= metricGroupFlatIndices.length)
                        return
                    if (!(Array.isArray(metricGroupPositions) || Object.prototype.toString.call(metricGroupPositions) === "[object V4Sequence]"))
                        metricGroupPositions = [0, 0, 0, 0, 0]
                    var pos = metricGroupPositions[currentIndex]
                    if (typeof pos !== "number" || !Number.isFinite(pos)
                            || Math.trunc(pos) !== pos || pos < 0
                            || pos >= metricGroupFlatIndices[currentIndex].length)
                        pos = 0
                    metricGroupIndex = currentIndex
                    var sel = metricGroupSelectors[currentIndex]
                    if (sel)
                        sel.currentIndex = pos
                    trendMetricSelector.currentIndex
                            = metricGroupFlatIndices[currentIndex][pos]
                    trendMetricFlickable.ensureMetricVisible(pos)
                    trendMetricGroupFlickable.ensureGroupVisible(currentIndex)
                }
                onActiveFocusChanged: {
                    if (activeFocus)
                        trendMetricGroupFlickable.ensureGroupVisible(currentIndex)
                }
            }
            }
        }

        Item {
            id: trendChart
            Layout.fillWidth: true
            Layout.preferredHeight: 180

            property var trendData: typingHistoryDailyTrend

            // ADR-725：趋势数据入口清洗——只认数组（字符串曾逐字
            // 成桶、巨数组让 49 个最大值绑定全量重算），元素逐键
            // 定型：数值只认有限真数值并钳 [0, 1e12]（Infinity 曾
            // 穿过 !isNaN 把 axisMax 撑成无穷、字符串/true 经
            // Number() 强转冒充指标），date/period 只认真字符串。
            // 下游指标表达式逐字保留，消费的已是清洗后数据。
            property var displayData: {
                if (!(Array.isArray(trendData) || Object.prototype.toString.call(trendData) === "[object V4Sequence]")) return []
                var out = []
                var n = Math.min(trendData.length, 1000)
                for (var i = 0; i < n; i++) {
                    var item = trendData[i]
                    var clean = {}
                    if (item && typeof item === "object"
                            && !(Array.isArray(item) || Object.prototype.toString.call(item) === "[object V4Sequence]")) {
                        var keys = Object.keys(item)
                        for (var k = 0; k < keys.length && k < 200; k++) {
                            var key = keys[k]
                            var v = item[key]
                            if (typeof v === "number"
                                    && Number.isFinite(v))
                                clean[key] = Math.max(0,
                                    Math.min(1000000000000, v))
                            else if ((key === "date" || key === "period")
                                    && typeof v === "string")
                                clean[key] = v.slice(0, 64)
                        }
                    }
                    out.push(clean)
                }
                return out
            }

            // ADR-628：hasData 指“区间内有场次”，不是“列表非空”——
            // 网关四路趋势（hour/day/week/month）恒返回定长零填列表
            // （无记录的桶 sessions 为 0，见 typing_history_gateway），
            // 旧的 length > 0 在真实数据路径下恒真，EmptyState 永不
            // 出现（ADR-627 已知局限）。sessions 缺失 / 非法时
            // Number() 得 NaN，> 0 为假，按无数据处理。
            property bool hasData: {
                var data = displayData || []
                for (var i = 0; i < data.length; i++) {
                    if (data[i] && Number(data[i].sessions) > 0)
                        return true
                }
                return false
            }
            // Phase 52-part1：绘图指标（0 字数 / 1 耗时），由指标
            // 切换供给；字数与耗时各走自己的最大值与轴上限，不共轴。
            // Phase 53-part1：补第三指标（2 错误字），三指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 54-part1：补第四指标（3 正确字），四指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 55-part1：补第五指标（4 正确率），五指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 56-part1：补第六指标（5 速度），六指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 61-part1：补第七指标（6 场次），七指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 62-part1：补第八指标（7 最高速度），八指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 63-part1：补第九指标（8 键准），九指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 64-part1：补第十指标（9 峰值速度），十指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 69-part1：补第十一指标（10 平均峰值速度），十一指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 71-part1：补第十二指标（11 平均正确率），十二指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 72-part1：补第十三指标（12 总击键数），十三指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 73-part1：补第十四指标（13 总修正次数），十四指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 74-part1：补第十五指标（14 总退格次数），十五指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 75-part1：补第十六指标（15 总标顶次数），十六指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 76-part1：补第十七指标（16 平均码长），十七指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 77-part1：补第十八指标（17 平均打词率），十八指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 78-part1：补第十九指标（18 峰值码长），十九指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 79-part1：补第二十指标（19 平均峰值码长），二十指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 80-part1：补第二十一指标（20 峰值击键），二十一指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 82-part1：补第二十三指标（22 平均击键），二十三指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 84-part1：补第二十四指标（23 平均有效速度），二十四指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 85-part1：补第二十五指标（24 峰值有效速度），二十五指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 86-part1：补第二十六指标（25 峰值正确率），二十六指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 87-part1：补第二十七指标（26 峰值打词率），二十七指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 88-part1：补第二十八指标（27 峰值键准），二十八指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 89-part1：补第二十九指标（28 平均错字），二十九指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 90-part1：补第三十指标（29 峰值错字），三十指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 91-part1：补第三十一指标（30 平均修正），三十一指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 92-part1：补第三十二指标（31 峰值修正），三十二指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 93-part1：补第三十三指标（32 平均退格），三十三指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 94-part1：补第三十四指标（33 峰值退格），三十四指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 95-part1：补第三十五指标（34 平均标顶），三十五指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 96-part1：补第三十六指标（35 峰值标顶），三十六指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 97-part1：补第三十七指标（36 平均耗时），三十七指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 98-part1：补第三十八指标（37 峰值耗时），三十八指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 99-part1：补第三十九指标（38 平均字数），三十九指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 100-part1：补第四十指标（39 峰值字数），四十指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 101-part1：补第四十一指标（40 平均正确字数），四十一指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 102-part1：补第四十二指标（41 峰值正确字数），四十二指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 103-part1：补第四十三指标（42 平均击键总数），四十三指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 104-part1：补第四十四指标（43 峰值击键总数），四十四指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 105-part1：补第四十五指标（44 总击键总数），四十五指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 127-part1：补第四十六指标（45 平均最慢字耗时），四十六指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 131-part1：补第四十七指标（46 平均最长连对），四十七指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 132-part1：补第四十八指标（47 平均最长连错），四十八指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            // Phase 133-part1：补第四十九指标（48 峰值最长连对），四十九指标各走
            // 自己的最大值与轴上限，不共轴、不双轴。
            property int metricIndex: trendMetricSelector.currentIndex
            property real maxChars: {
                var m = 1;
                for (var i = 0; i < displayData.length; i++)
                    if (displayData[i] && displayData[i].chars > m) m = displayData[i].chars;
                return m;
            }
            property real maxTimeSeconds: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var t = displayData[i] ? Number(displayData[i].timeSeconds) : 0;
                    if (!isNaN(t) && t > m) m = t;
                }
                return m;
            }
            // Phase 53-part1：错误字最大值，逐周期 errorChars 原值；
            // 缺失 / 非法以 0 兜底，与耗时分支同款。
            property real maxErrorChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].errorChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 54-part1：正确字最大值，逐周期 correctChars 原值；
            // 缺失 / 非法以 0 兜底，与错误字分支同款。
            property real maxCorrectChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var c = displayData[i] ? Number(displayData[i].correctChars) : 0;
                    if (!isNaN(c) && c > m) m = c;
                }
                return m;
            }
            // Phase 55-part1：正确率最大值，逐周期 accuracy 原值（%，
            // 1 位小数）；缺失 / 非法以 0 兜底，与正确字分支同款。
            property real maxAccuracy: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var a = displayData[i] ? Number(displayData[i].accuracy) : 0;
                    if (!isNaN(a) && a > m) m = a;
                }
                return m;
            }
            // Phase 56-part1：速度最大值，逐周期 speed 原值（字/分，
            // 1 位小数）；缺失 / 非法以 0 兜底，与正确率分支同款。
            property real maxSpeed: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var s = displayData[i] ? Number(displayData[i].speed) : 0;
                    if (!isNaN(s) && s > m) m = s;
                }
                return m;
            }
            // Phase 61-part1：场次最大值，逐周期 sessions 原值（int，
            // 落入该周期的记录条数）；缺失 / 非法以 0 兜底，与错误字 /
            // 正确字分支同款（计数，轴底 5、刻度取整）。
            property real maxSessions: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var n = displayData[i] ? Number(displayData[i].sessions) : 0;
                    if (!isNaN(n) && n > m) m = n;
                }
                return m;
            }
            // Phase 62-part1：最高速度最大值，逐周期 maxSpeed 原值
            // （字/分，1 位小数）；缺失 / 非法以 0 兜底，与速度分支
            // 同款（速率量纲，轴底 10、刻度一位小数）。
            property real maxMaxSpeed: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var s = displayData[i] ? Number(displayData[i].maxSpeed) : 0;
                    if (!isNaN(s) && s > m) m = s;
                }
                return m;
            }
            // Phase 63-part1：平均键准最大值，逐周期 keyAccuracy 原值
            // （%，1 位小数）；缺失 / 非法以 0 兜底，与正确率分支同款
            // （比率量纲，轴封顶 100、刻度一位小数）。
            property real maxKeyAccuracy: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var k = displayData[i] ? Number(displayData[i].keyAccuracy) : 0;
                    if (!isNaN(k) && k > m) m = k;
                }
                return m;
            }
            // Phase 64-part1：场内峰值速度最大值，逐周期 peakSpeed 原值
            // （字/分，1 位小数）；缺失 / 非法以 0 兜底，与最高速度分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxPeakSpeed: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakSpeed) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 69-part1：平均峰值速度最大值，逐周期 avgPeakSpeed 原值
            // （字/分，1 位小数）；缺失 / 非法以 0 兜底，与峰值速度分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxAvgPeakSpeed: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].avgPeakSpeed) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 71-part1：平均正确率最大值，逐周期 avgAccuracy 原值
            // （%，1 位小数）；缺失 / 非法以 0 兜底，与正确率分支同款
            // （比率量纲，轴封顶 100、刻度一位小数）。
            property real maxAvgAccuracy: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var a = displayData[i] ? Number(displayData[i].avgAccuracy) : 0;
                    if (!isNaN(a) && a > m) m = a;
                }
                return m;
            }
            // Phase 72-part1：总击键数最大值，逐周期 keyStrokes 原值
            // （次，int）；缺失 / 非法以 0 兜底，与场次分支同款
            // （计数，轴底 5、刻度取整）。
            property real maxKeyStrokes: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var k = displayData[i] ? Number(displayData[i].keyStrokes) : 0;
                    if (!isNaN(k) && k > m) m = k;
                }
                return m;
            }
            // Phase 73-part1：总修正次数最大值，逐周期 corrections 原值
            // （次，int）；缺失 / 非法以 0 兜底，与总击键数分支同款
            // （计数，轴底 5、刻度取整）。
            property real maxCorrections: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var c = displayData[i] ? Number(displayData[i].corrections) : 0;
                    if (!isNaN(c) && c > m) m = c;
                }
                return m;
            }
            // Phase 74-part1：总退格次数最大值，逐周期 backspaces 原值
            // （次，int）；缺失 / 非法以 0 兜底，与总修正次数分支同款
            // （计数，轴底 5、刻度取整）。
            property real maxBackspaces: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var b = displayData[i] ? Number(displayData[i].backspaces) : 0;
                    if (!isNaN(b) && b > m) m = b;
                }
                return m;
            }
            // Phase 75-part1：总标顶次数最大值，逐周期 biaoDings 原值
            // （次，int）；缺失 / 非法以 0 兜底，与总退格次数分支同款
            // （计数，轴底 5、刻度取整）。
            property real maxBiaoDings: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var b = displayData[i] ? Number(displayData[i].biaoDings) : 0;
                    if (!isNaN(b) && b > m) m = b;
                }
                return m;
            }
            // Phase 76-part1：平均码长最大值，逐周期 avgCodeLength 原值
            // （键/字，2 位小数）；缺失 / 非法以 0 兜底，与平均正确率分支同款
            // （比率量纲，轴底 5、刻度两位小数，无 100 上限）。
            property real maxAvgCodeLength: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var c = displayData[i] ? Number(displayData[i].avgCodeLength) : 0;
                    if (!isNaN(c) && c > m) m = c;
                }
                return m;
            }
            // Phase 77-part1：平均打词率最大值，逐周期 avgWordTypingRate 原值
            // （%，1 位小数）；缺失 / 非法以 0 兜底，与平均正确率分支同款
            // （比率量纲，轴封顶 100、刻度一位小数）。
            property real maxAvgWordTypingRate: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var w = displayData[i] ? Number(displayData[i].avgWordTypingRate) : 0;
                    if (!isNaN(w) && w > m) m = w;
                }
                return m;
            }
            // Phase 78-part1：峰值码长最大值，逐周期 peakCodeLength 原值
            // （键/字，2 位小数）；缺失 / 非法以 0 兜底，与平均码长分支同款
            // （码长量纲，轴底 5、刻度两位小数，无 100 上限）。
            property real maxPeakCodeLength: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakCodeLength) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 79-part1：平均峰值码长最大值，逐周期 avgPeakCodeLength 原值
            // （键/字，2 位小数）；缺失 / 非法以 0 兜底，与峰值码长分支同款
            // （码长量纲，轴底 5、刻度两位小数，无 100 上限）。
            property real maxAvgPeakCodeLength: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].avgPeakCodeLength) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 80-part1：峰值击键最大值，逐周期 peakKeyStroke 原值
            // （键/秒，1 位小数）；缺失 / 非法以 0 兜底，与峰值速度分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxPeakKeyStroke: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakKeyStroke) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 81-part1：平均峰值击键最大值，逐周期 avgPeakKeyStroke 原值
            // （键/秒，1 位小数）；缺失 / 非法以 0 兜底，与峰值击键分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxAvgPeakKeyStroke: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].avgPeakKeyStroke) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 82-part1：平均击键最大值，逐周期 avgKeyStroke 原值
            // （键/秒，1 位小数）；缺失 / 非法以 0 兜底，与平均峰值击键分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxAvgKeyStroke: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].avgKeyStroke) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 84-part1：平均有效速度最大值，逐周期 avgEffectiveSpeed 原值
            // （字/分，1 位小数）；缺失 / 非法以 0 兜底，与速度分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxAvgEffectiveSpeed: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].avgEffectiveSpeed) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 85-part1：峰值有效速度最大值，逐周期 peakEffectiveSpeed 原值
            // （字/分，1 位小数）；缺失 / 非法以 0 兜底，与平均有效速度分支同款
            // （速率量纲，轴底 10、刻度一位小数，无 100 上限）。
            property real maxPeakEffectiveSpeed: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakEffectiveSpeed) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 86-part1：峰值正确率最大值，逐周期 peakAccuracy 原值
            // （%，1 位小数）；缺失 / 非法以 0 兜底，与正确率分支同款
            // （比率量纲，轴封顶 100、刻度一位小数）。
            property real maxPeakAccuracy: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakAccuracy) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 87-part1：峰值打词率最大值，逐周期 peakWordTypingRate 原值
            // （%，1 位小数）；缺失 / 非法以 0 兜底，与平均打词率分支同款
            // （比率量纲，轴封顶 100、刻度一位小数）。
            property real maxPeakWordTypingRate: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakWordTypingRate) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 88-part1：峰值键准最大值，逐周期 peakKeyAccuracy 原值
            // （%，1 位小数）；缺失 / 非法以 0 兜底，与平均键准分支同款
            // （比率量纲，轴封顶 100、刻度一位小数）。
            property real maxPeakKeyAccuracy: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var p = displayData[i] ? Number(displayData[i].peakKeyAccuracy) : 0;
                    if (!isNaN(p) && p > m) m = p;
                }
                return m;
            }
            // Phase 89-part1：平均错误字数最大值，逐周期 avgErrorChars 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与平均击键分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgErrorChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgErrorChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 90-part1：峰值错误字数最大值，逐周期 peakErrorChars 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与平均错字分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakErrorChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakErrorChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 91-part1：平均修正次数最大值，逐周期 avgCorrections 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与平均错字分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgCorrections: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgCorrections) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 92-part1：峰值修正次数最大值，逐周期 peakCorrections 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与峰值错字分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakCorrections: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakCorrections) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 93-part1：平均退格次数最大值，逐周期 avgBackspaces 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与平均修正分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgBackspaces: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgBackspaces) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 94-part1：峰值退格次数最大值，逐周期 peakBackspaces 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与峰值修正分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakBackspaces: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakBackspaces) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 95-part1：平均标顶次数最大值，逐周期 avgBiaoDings 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与平均退格分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgBiaoDings: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgBiaoDings) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 96-part1：峰值标顶次数最大值，逐周期 peakBiaoDings 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与峰值退格分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakBiaoDings: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakBiaoDings) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 97-part1：平均耗时最大值，逐周期 avgTime 原值
            // （秒，1 位小数）；缺失 / 非法以 0 兜底，与平均标顶分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgTime: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgTime) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 98-part1：峰值耗时最大值，逐周期 peakTime 原值
            // （秒，1 位小数）；缺失 / 非法以 0 兜底，与峰值标顶分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakTime: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakTime) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 99-part1：平均字数最大值，逐周期 avgChars 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与平均耗时分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 100-part1：峰值字数最大值，逐周期 peakChars 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与峰值错字分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 101-part1：平均正确字数最大值，逐周期 avgCorrectChars 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与平均字数分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgCorrectChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgCorrectChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 102-part1：峰值正确字数最大值，逐周期 peakCorrectChars 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与峰值字数分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakCorrectChars: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakCorrectChars) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 103-part1：平均击键总数最大值，逐周期 avgKeyStrokeCount 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与峰值正确字数分支同款
            // （计数均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgKeyStrokeCount: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgKeyStrokeCount) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 104-part1：峰值击键总数最大值，逐周期 peakKeyStrokeCount 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与平均击键总数分支同款
            // （计数峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakKeyStrokeCount: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakKeyStrokeCount) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 105-part1：总击键总数最大值，逐周期 totalKeyStrokeCount 原值
            // （次，1 位小数）；缺失 / 非法以 0 兜底，与峰值击键总数分支同款
            // （计数总量量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxTotalKeyStrokeCount: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].totalKeyStrokeCount) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 127-part1：平均最慢字耗时最大值，逐周期 avgSlowestCharTime 原值
            // （秒，1 位小数）；缺失 / 非法以 0 兜底，与总击键总数分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgSlowestCharTime: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgSlowestCharTime) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 131-part1：平均最长连对最大值，逐周期 avgLongestCorrectStreak 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与平均最慢字耗时分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgLongestCorrectStreak: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgLongestCorrectStreak) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 132-part1：平均最长连错最大值，逐周期 avgLongestWrongStreak 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与平均最长连对分支同款
            // （均值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxAvgLongestWrongStreak: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].avgLongestWrongStreak) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            // Phase 133-part1：峰值最长连对最大值，逐周期 peakLongestCorrectStreak 原值
            // （字，1 位小数）；缺失 / 非法以 0 兜底，与平均最长连错分支同款
            // （峰值量纲，轴底 5、刻度一位小数，无 100 上限）。
            property real maxPeakLongestCorrectStreak: {
                var m = 1.0;
                for (var i = 0; i < displayData.length; i++) {
                    var e = displayData[i] ? Number(displayData[i].peakLongestCorrectStreak) : 0;
                    if (!isNaN(e) && e > m) m = e;
                }
                return m;
            }
            property real axisMax: metricIndex === 0
                ? Math.max(10, Math.ceil(maxChars * 1.15))
                : metricIndex === 1
                ? Math.max(10, Math.ceil(maxTimeSeconds * 1.15))
                : metricIndex === 2
                ? Math.max(5, Math.ceil(maxErrorChars * 1.15))
                : metricIndex === 3
                ? Math.max(5, Math.ceil(maxCorrectChars * 1.15))
                : metricIndex === 4
                ? Math.min(100, Math.max(5, Math.ceil(maxAccuracy * 1.15)))
                : metricIndex === 5
                ? Math.max(10, Math.ceil(maxSpeed * 1.15))
                : metricIndex === 6
                ? Math.max(5, Math.ceil(maxSessions * 1.15))
                : metricIndex === 7
                ? Math.max(10, Math.ceil(maxMaxSpeed * 1.15))
                : metricIndex === 8
                ? Math.min(100, Math.max(5, Math.ceil(maxKeyAccuracy * 1.15)))
                : metricIndex === 9
                ? Math.max(10, Math.ceil(maxPeakSpeed * 1.15))
                : metricIndex === 10
                ? Math.max(10, Math.ceil(maxAvgPeakSpeed * 1.15))
                : metricIndex === 11
                ? Math.min(100, Math.max(5, Math.ceil(maxAvgAccuracy * 1.15)))
                : metricIndex === 12
                ? Math.max(5, Math.ceil(maxKeyStrokes * 1.15))
                : metricIndex === 13
                ? Math.max(5, Math.ceil(maxCorrections * 1.15))
                : metricIndex === 14
                ? Math.max(5, Math.ceil(maxBackspaces * 1.15))
                : metricIndex === 15
                ? Math.max(5, Math.ceil(maxBiaoDings * 1.15))
                : metricIndex === 16
                ? Math.max(5, Math.ceil(maxAvgCodeLength * 1.15))
                : metricIndex === 17
                ? Math.min(100, Math.max(5, Math.ceil(maxAvgWordTypingRate * 1.15)))
                : metricIndex === 18
                ? Math.max(5, Math.ceil(maxPeakCodeLength * 1.15))
                : metricIndex === 19
                ? Math.max(5, Math.ceil(maxAvgPeakCodeLength * 1.15))
                : metricIndex === 20
                ? Math.max(10, Math.ceil(maxPeakKeyStroke * 1.15))
                : metricIndex === 21
                ? Math.max(10, Math.ceil(maxAvgPeakKeyStroke * 1.15))
                : metricIndex === 22
                ? Math.max(10, Math.ceil(maxAvgKeyStroke * 1.15))
                : metricIndex === 23
                ? Math.max(10, Math.ceil(maxAvgEffectiveSpeed * 1.15))
                : metricIndex === 24
                ? Math.max(10, Math.ceil(maxPeakEffectiveSpeed * 1.15))
                : metricIndex === 25
                ? Math.min(100, Math.max(5, Math.ceil(maxPeakAccuracy * 1.15)))
                : metricIndex === 26
                ? Math.min(100, Math.max(5, Math.ceil(maxPeakWordTypingRate * 1.15)))
                : metricIndex === 27
                ? Math.min(100, Math.max(5, Math.ceil(maxPeakKeyAccuracy * 1.15)))
                : metricIndex === 28
                ? Math.max(5, Math.ceil(maxAvgErrorChars * 1.15))
                : metricIndex === 29
                ? Math.max(5, Math.ceil(maxPeakErrorChars * 1.15))
                : metricIndex === 30
                ? Math.max(5, Math.ceil(maxAvgCorrections * 1.15))
                : metricIndex === 31
                ? Math.max(5, Math.ceil(maxPeakCorrections * 1.15))
                : metricIndex === 32
                ? Math.max(5, Math.ceil(maxAvgBackspaces * 1.15))
                : metricIndex === 33
                ? Math.max(5, Math.ceil(maxPeakBackspaces * 1.15))
                : metricIndex === 34
                ? Math.max(5, Math.ceil(maxAvgBiaoDings * 1.15))
                : metricIndex === 35
                ? Math.max(5, Math.ceil(maxPeakBiaoDings * 1.15))
                : metricIndex === 36
                ? Math.max(5, Math.ceil(maxAvgTime * 1.15))
                : metricIndex === 37
                ? Math.max(5, Math.ceil(maxPeakTime * 1.15))
                : metricIndex === 38
                ? Math.max(5, Math.ceil(maxAvgChars * 1.15))
                : metricIndex === 39
                ? Math.max(5, Math.ceil(maxPeakChars * 1.15))
                : metricIndex === 40
                ? Math.max(5, Math.ceil(maxAvgCorrectChars * 1.15))
                : metricIndex === 41
                ? Math.max(5, Math.ceil(maxPeakCorrectChars * 1.15))
                : metricIndex === 42
                ? Math.max(5, Math.ceil(maxAvgKeyStrokeCount * 1.15))
                : metricIndex === 43
                ? Math.max(5, Math.ceil(maxPeakKeyStrokeCount * 1.15))
                : metricIndex === 44
                ? Math.max(5, Math.ceil(maxTotalKeyStrokeCount * 1.15))
                : metricIndex === 45
                ? Math.max(5, Math.ceil(maxAvgSlowestCharTime * 1.15))
                : metricIndex === 46
                ? Math.max(5, Math.ceil(maxAvgLongestCorrectStreak * 1.15))
                : metricIndex === 47
                ? Math.max(5, Math.ceil(maxAvgLongestWrongStreak * 1.15))
                : Math.max(5, Math.ceil(maxPeakLongestCorrectStreak * 1.15))
            // Phase 55-part1：正确率刻度一位小数（与耗时同款，设置页
            // 按日趋势错误率分图亦为 "%.1f"），字数、错误字与正确字
            // 仍为整数 "%d"。
            // Phase 56-part1：速度刻度亦一位小数（字/分，1 位小数，
            // 与耗时、正确率同款）。
            // Phase 61-part1：场次刻度为整数 "%d"（计数，与字数、
            // 错误字与正确字同款），轴上限条件不改。
            // Phase 62-part1：最高速度刻度亦一位小数（字/分，1 位小数，
            // 与耗时、正确率与速度同款）。
            // Phase 63-part1：键准刻度亦一位小数（%，1 位小数，与耗时、
            // 正确率、速度与最高速度同款）。
            // Phase 64-part1：峰值速度刻度亦一位小数（字/分，1 位小数，
            // 与耗时、正确率、速度、最高速度与键准同款）。
            // Phase 69-part1：平均峰值速度刻度亦一位小数（字/分，1 位小数，
            // 与耗时、正确率、速度、最高速度、键准与峰值速度同款）。
            // Phase 71-part1：平均正确率刻度亦一位小数（%，1 位小数，
            // 与耗时、正确率、速度、最高速度、键准、峰值速度与平均峰值速度同款）。
            // Phase 72-part1：总击键数刻度为整数 "%d"（计数，与字数、
            // 错误字、正确字与场次同款），轴上限条件不改。
            // Phase 73-part1：总修正次数刻度为整数 "%d"（计数，与字数、
            // 错误字、正确字、场次与总击键数同款），轴上限条件不改。
            // Phase 74-part1：总退格次数刻度为整数 "%d"（计数，与字数、
            // 错误字、正确字、场次、总击键数与总修正次数同款），轴上限条件不改。
            // Phase 75-part1：总标顶次数刻度为整数 "%d"（计数，与字数、
            // 错误字、正确字、场次、总击键数、总修正次数与总退格次数同款），轴上限条件不改。
            // Phase 76-part1：平均码长刻度为两位小数 "%.2f"（键/字，2 位小数，
            // 与落库精度同款；其余一位小数指标仍为 "%.1f"，计数指标仍为 "%d"），轴上限条件不改。
            // Phase 77-part1：平均打词率刻度亦一位小数 "%.1f"（%，1 位小数，
            // 与耗时、正确率、速度、最高速度、键准、峰值速度、平均峰值速度与平均正确率同款），轴上限条件不改。
            // Phase 78-part1：峰值码长刻度为两位小数 "%.2f"（键/字，2 位小数，
            // 与平均码长同款；其余一位小数指标仍为 "%.1f"，计数指标仍为 "%d"），轴上限条件不改。
            // Phase 79-part1：平均峰值码长刻度为两位小数 "%.2f"（键/字，2 位小数，
            // 与峰值码长同款；其余一位小数指标仍为 "%.1f"，计数指标仍为 "%d"），轴上限条件不改。
            // Phase 80-part1：峰值击键刻度亦一位小数 "%.1f"（键/秒，1 位小数，
            // 与耗时、正确率、速度、最高速度、键准、峰值速度、平均峰值速度与平均正确率同款），轴上限条件不改。
            // Phase 81-part1：平均峰值击键刻度亦一位小数（键/秒，1 位小数，
            // 与峰值击键同款），轴上限条件不改。
            // Phase 82-part1：平均击键刻度亦一位小数（键/秒，1 位小数，
            // 与平均峰值击键同款），轴上限条件不改。
            // Phase 84-part1：平均有效速度刻度亦一位小数（字/分，1 位小数，
            // 与速度同款），轴上限条件不改。
            // Phase 85-part1：峰值有效速度刻度亦一位小数（字/分，1 位小数，
            // 与平均有效速度同款），轴上限条件不改。
            // Phase 86-part1：峰值正确率刻度亦一位小数（%，1 位小数，
            // 与正确率同款），轴上限条件不改。
            // Phase 87-part1：峰值打词率刻度亦一位小数（%，1 位小数，
            // 与平均打词率同款），轴上限条件不改。
            // Phase 88-part1：峰值键准刻度亦一位小数（%，1 位小数，
            // 与平均键准同款），轴上限条件不改。
            // Phase 89-part1：平均错误字数刻度亦一位小数（次，1 位小数，
            // 与平均击键同款），轴上限条件不改。
            // Phase 90-part1：峰值错误字数刻度亦一位小数（次，1 位小数，
            // 与平均错字同款），轴上限条件不改。
            // Phase 91-part1：平均修正次数刻度亦一位小数（次，1 位小数，
            // 与平均错字同款），轴上限条件不改。
            // Phase 92-part1：峰值修正次数刻度亦一位小数（次，1 位小数，
            // 与峰值错字同款），轴上限条件不改。
            // Phase 93-part1：平均退格次数刻度亦一位小数（次，1 位小数，
            // 与平均修正同款），轴上限条件不改。
            // Phase 94-part1：峰值退格次数刻度亦一位小数（次，1 位小数，
            // 与峰值修正同款），轴上限条件不改。
            // Phase 95-part1：平均标顶次数刻度亦一位小数（次，1 位小数，
            // 与平均退格同款），轴上限条件不改。
            // Phase 96-part1：峰值标顶次数刻度亦一位小数（次，1 位小数，
            // 与峰值退格同款），轴上限条件不改。
            // Phase 97-part1：平均耗时刻度亦一位小数（秒，1 位小数，
            // 与平均标顶同款），轴上限条件不改。
            // Phase 98-part1：峰值耗时刻度亦一位小数（秒，1 位小数，
            // 与峰值标顶同款），轴上限条件不改。
            // Phase 99-part1：平均字数刻度亦一位小数（字，1 位小数，
            // 与峰值耗时同款），轴上限条件不改。
            // Phase 100-part1：峰值字数刻度亦一位小数（字，1 位小数，
            // 与峰值错字同款），轴上限条件不改。
            // Phase 101-part1：平均正确字数刻度亦一位小数（字，1 位小数，
            // 与平均字数同款），轴上限条件不改。
            // Phase 102-part1：峰值正确字数刻度亦一位小数（字，1 位小数，
            // 与峰值错字同款），轴上限条件不改。
            // Phase 103-part1：平均击键总数刻度亦一位小数（次，1 位小数，
            // 与平均正确字数同款），轴上限条件不改。
            // Phase 104-part1：峰值击键总数刻度亦一位小数（次，1 位小数，
            // 与峰值正确字数同款），轴上限条件不改。
            // Phase 105-part1：总击键总数刻度亦一位小数（次，1 位小数，
            // 与峰值击键总数同款），轴上限条件不改。
            // Phase 127-part1：平均最慢字耗时刻度亦一位小数（秒，1 位小数，
            // 与总击键总数同款），轴上限条件不改。
            // Phase 131-part1：平均最长连对刻度亦一位小数（字，1 位小数，
            // 与平均最慢字耗时同款），轴上限条件不改。
            // Phase 132-part1：平均最长连错刻度亦一位小数（字，1 位小数，
            // 与平均最长连对同款），轴上限条件不改。
            // Phase 133-part1：峰值最长连对刻度亦一位小数（字，1 位小数，
            // 与平均最长连错同款），轴上限条件不改。
            property string axisLabelFormat: (metricIndex === 16 || metricIndex === 18 || metricIndex === 19) ? "%.2f" : (metricIndex === 1 || metricIndex === 4 || metricIndex === 5 || metricIndex === 7 || metricIndex === 8 || metricIndex === 9 || metricIndex === 10 || metricIndex === 11 || metricIndex === 17 || metricIndex === 20 || metricIndex === 21 || metricIndex === 22 || metricIndex === 23 || metricIndex === 24 || metricIndex === 25 || metricIndex === 26 || metricIndex === 27 || metricIndex === 28 || metricIndex === 29 || metricIndex === 30 || metricIndex === 31 || metricIndex === 32 || metricIndex === 33 || metricIndex === 34 || metricIndex === 35 || metricIndex === 36 || metricIndex === 37 || metricIndex === 38 || metricIndex === 39 || metricIndex === 40 || metricIndex === 41 || metricIndex === 42 || metricIndex === 43 || metricIndex === 44 || metricIndex === 45 || metricIndex === 46 || metricIndex === 47 || metricIndex === 48) ? "%.1f" : "%d"
            property int labelStride: displayData.length > 30 ? 6 : (displayData.length > 14 ? 3 : 1)
            property real plotLeft: trendChartView.plotArea ? trendChartView.plotArea.x : 42
            property real plotWidth: trendChartView.plotArea ? trendChartView.plotArea.width : Math.max(0, trendChartView.width - plotLeft - 8)
            property real axisLabelWidth: displayData.length > 14 ? 42 : 56
            property var chartValues: {
                var values = []
                for (var i = 0; i < displayData.length; i++) {
                    var item = displayData[i]
                    // Phase 52-part1：耗时取逐周期 timeSeconds 原值
                    // （秒，1 位小数），不由字数或平均速度反推；
                    // 缺失 / 非法以 0 兜底，与字数分支同款。
                    // Phase 53-part1：错误字取逐周期 errorChars 原值
                    // （int，各记录 wrongNum 相加），缺失以 0 兜底。
                    // Phase 54-part1：正确字取逐周期 correctChars 原值
                    // （int，字数减错误字数、下限钳制为 0），缺失以 0 兜底。
                    // Phase 55-part1：正确率取逐周期 accuracy 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 56-part1：速度取逐周期 speed 原值
                    // （字/分，1 位小数），缺失以 0 兜底。
                    // Phase 61-part1：场次取逐周期 sessions 原值
                    // （int，落入该周期的记录条数），缺失以 0 兜底。
                    // Phase 62-part1：最高速度取逐周期 maxSpeed 原值
                    // （字/分，1 位小数），缺失以 0 兜底。
                    // Phase 63-part1：键准取逐周期 keyAccuracy 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 64-part1：峰值速度取逐周期 peakSpeed 原值
                    // （字/分，1 位小数），缺失以 0 兜底。
                    // Phase 69-part1：平均峰值速度取逐周期 avgPeakSpeed 原值
                    // （字/分，1 位小数），缺失以 0 兜底。
                    // Phase 71-part1：平均正确率取逐周期 avgAccuracy 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 72-part1：总击键数取逐周期 keyStrokes 原值
                    // （次，int），缺失以 0 兜底。
                    // Phase 73-part1：总修正次数取逐周期 corrections 原值
                    // （次，int），缺失以 0 兜底。
                    // Phase 74-part1：总退格次数取逐周期 backspaces 原值
                    // （次，int），缺失以 0 兜底。
                    // Phase 75-part1：总标顶次数取逐周期 biaoDings 原值
                    // （次，int），缺失以 0 兜底。
                    // Phase 76-part1：平均码长取逐周期 avgCodeLength 原值
                    // （键/字，2 位小数），缺失以 0 兜底。
                    // Phase 77-part1：平均打词率取逐周期 avgWordTypingRate 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 78-part1：峰值码长取逐周期 peakCodeLength 原值
                    // （键/字，2 位小数），缺失以 0 兜底。
                    // Phase 79-part1：平均峰值码长取逐周期 avgPeakCodeLength 原值
                    // （键/字，2 位小数），缺失以 0 兜底。
                    // Phase 80-part1：峰值击键取逐周期 peakKeyStroke 原值
                    // （键/秒，1 位小数），缺失以 0 兜底。
                    // Phase 81-part1：平均峰值击键取逐周期 avgPeakKeyStroke 原值
                    // （键/秒，1 位小数），缺失以 0 兜底。
                    // Phase 82-part1：平均击键取逐周期 avgKeyStroke 原值
                    // （键/秒，1 位小数），缺失以 0 兜底。
                    // Phase 84-part1：平均有效速度取逐周期 avgEffectiveSpeed 原值
                    // （字/分，1 位小数），缺失以 0 兜底。
                    // Phase 85-part1：峰值有效速度取逐周期 peakEffectiveSpeed 原值
                    // （字/分，1 位小数），缺失以 0 兜底。
                    // Phase 86-part1：峰值正确率取逐周期 peakAccuracy 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 87-part1：峰值打词率取逐周期 peakWordTypingRate 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 88-part1：峰值键准取逐周期 peakKeyAccuracy 原值
                    // （%，1 位小数），缺失以 0 兜底。
                    // Phase 89-part1：平均错误字数取逐周期 avgErrorChars 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 90-part1：峰值错误字数取逐周期 peakErrorChars 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 91-part1：平均修正次数取逐周期 avgCorrections 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 92-part1：峰值修正次数取逐周期 peakCorrections 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 93-part1：平均退格次数取逐周期 avgBackspaces 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 94-part1：峰值退格次数取逐周期 peakBackspaces 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 95-part1：平均标顶次数取逐周期 avgBiaoDings 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 96-part1：峰值标顶次数取逐周期 peakBiaoDings 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 97-part1：平均耗时取逐周期 avgTime 原值
                    // （秒，1 位小数），缺失以 0 兜底。
                    // Phase 98-part1：峰值耗时取逐周期 peakTime 原值
                    // （秒，1 位小数），缺失以 0 兜底。
                    // Phase 99-part1：平均字数取逐周期 avgChars 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    // Phase 100-part1：峰值字数取逐周期 peakChars 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    // Phase 101-part1：平均正确字数取逐周期 avgCorrectChars 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    // Phase 102-part1：峰值正确字数取逐周期 peakCorrectChars 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    // Phase 103-part1：平均击键总数取逐周期 avgKeyStrokeCount 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 104-part1：峰值击键总数取逐周期 peakKeyStrokeCount 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 105-part1：总击键总数取逐周期 totalKeyStrokeCount 原值
                    // （次，1 位小数），缺失以 0 兜底。
                    // Phase 127-part1：平均最慢字耗时取逐周期 avgSlowestCharTime 原值
                    // （秒，1 位小数），缺失以 0 兜底。
                    // Phase 131-part1：平均最长连对取逐周期 avgLongestCorrectStreak 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    // Phase 132-part1：平均最长连错取逐周期 avgLongestWrongStreak 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    // Phase 133-part1：峰值最长连对取逐周期 peakLongestCorrectStreak 原值
                    // （字，1 位小数），缺失以 0 兜底。
                    if (metricIndex === 0)
                        values.push(item && item.chars ? Number(item.chars) : 0)
                    else if (metricIndex === 1)
                        values.push(item && item.timeSeconds ? Number(item.timeSeconds) : 0)
                    else if (metricIndex === 2)
                        values.push(item && item.errorChars ? Number(item.errorChars) : 0)
                    else if (metricIndex === 3)
                        values.push(item && item.correctChars ? Number(item.correctChars) : 0)
                    else if (metricIndex === 4)
                        values.push(item && item.accuracy ? Number(item.accuracy) : 0)
                    else if (metricIndex === 5)
                        values.push(item && item.speed ? Number(item.speed) : 0)
                    else if (metricIndex === 6)
                        values.push(item && item.sessions ? Number(item.sessions) : 0)
                    else if (metricIndex === 7)
                        values.push(item && item.maxSpeed ? Number(item.maxSpeed) : 0)
                    else if (metricIndex === 8)
                        values.push(item && item.keyAccuracy ? Number(item.keyAccuracy) : 0)
                    else if (metricIndex === 9)
                        values.push(item && item.peakSpeed ? Number(item.peakSpeed) : 0)
                    else if (metricIndex === 10)
                        values.push(item && item.avgPeakSpeed ? Number(item.avgPeakSpeed) : 0)
                    else if (metricIndex === 11)
                        values.push(item && item.avgAccuracy ? Number(item.avgAccuracy) : 0)
                    else if (metricIndex === 12)
                        values.push(item && item.keyStrokes ? Number(item.keyStrokes) : 0)
                    else if (metricIndex === 13)
                        values.push(item && item.corrections ? Number(item.corrections) : 0)
                    else if (metricIndex === 14)
                        values.push(item && item.backspaces ? Number(item.backspaces) : 0)
                    else if (metricIndex === 15)
                        values.push(item && item.biaoDings ? Number(item.biaoDings) : 0)
                    else if (metricIndex === 16)
                        values.push(item && item.avgCodeLength ? Number(item.avgCodeLength) : 0)
                    else if (metricIndex === 17)
                        values.push(item && item.avgWordTypingRate ? Number(item.avgWordTypingRate) : 0)
                    else if (metricIndex === 18)
                        values.push(item && item.peakCodeLength ? Number(item.peakCodeLength) : 0)
                    else if (metricIndex === 19)
                        values.push(item && item.avgPeakCodeLength ? Number(item.avgPeakCodeLength) : 0)
                    else if (metricIndex === 20)
                        values.push(item && item.peakKeyStroke ? Number(item.peakKeyStroke) : 0)
                    else if (metricIndex === 21)
                        values.push(item && item.avgPeakKeyStroke ? Number(item.avgPeakKeyStroke) : 0)
                    else if (metricIndex === 22)
                        values.push(item && item.avgKeyStroke ? Number(item.avgKeyStroke) : 0)
                    else if (metricIndex === 23)
                        values.push(item && item.avgEffectiveSpeed ? Number(item.avgEffectiveSpeed) : 0)
                    else if (metricIndex === 24)
                        values.push(item && item.peakEffectiveSpeed ? Number(item.peakEffectiveSpeed) : 0)
                    else if (metricIndex === 25)
                        values.push(item && item.peakAccuracy ? Number(item.peakAccuracy) : 0)
                    else if (metricIndex === 26)
                        values.push(item && item.peakWordTypingRate ? Number(item.peakWordTypingRate) : 0)
                    else if (metricIndex === 27)
                        values.push(item && item.peakKeyAccuracy ? Number(item.peakKeyAccuracy) : 0)
                    else if (metricIndex === 28)
                        values.push(item && item.avgErrorChars ? Number(item.avgErrorChars) : 0)
                    else if (metricIndex === 29)
                        values.push(item && item.peakErrorChars ? Number(item.peakErrorChars) : 0)
                    else if (metricIndex === 30)
                        values.push(item && item.avgCorrections ? Number(item.avgCorrections) : 0)
                    else if (metricIndex === 31)
                        values.push(item && item.peakCorrections ? Number(item.peakCorrections) : 0)
                    else if (metricIndex === 32)
                        values.push(item && item.avgBackspaces ? Number(item.avgBackspaces) : 0)
                    else if (metricIndex === 33)
                        values.push(item && item.peakBackspaces ? Number(item.peakBackspaces) : 0)
                    else if (metricIndex === 34)
                        values.push(item && item.avgBiaoDings ? Number(item.avgBiaoDings) : 0)
                    else if (metricIndex === 35)
                        values.push(item && item.peakBiaoDings ? Number(item.peakBiaoDings) : 0)
                    else if (metricIndex === 36)
                        values.push(item && item.avgTime ? Number(item.avgTime) : 0)
                    else if (metricIndex === 37)
                        values.push(item && item.peakTime ? Number(item.peakTime) : 0)
                    else if (metricIndex === 38)
                        values.push(item && item.avgChars ? Number(item.avgChars) : 0)
                    else if (metricIndex === 39)
                        values.push(item && item.peakChars ? Number(item.peakChars) : 0)
                    else if (metricIndex === 40)
                        values.push(item && item.avgCorrectChars ? Number(item.avgCorrectChars) : 0)
                    else if (metricIndex === 41)
                        values.push(item && item.peakCorrectChars ? Number(item.peakCorrectChars) : 0)
                    else if (metricIndex === 42)
                        values.push(item && item.avgKeyStrokeCount ? Number(item.avgKeyStrokeCount) : 0)
                    else if (metricIndex === 43)
                        values.push(item && item.peakKeyStrokeCount ? Number(item.peakKeyStrokeCount) : 0)
                    else if (metricIndex === 44)
                        values.push(item && item.totalKeyStrokeCount ? Number(item.totalKeyStrokeCount) : 0)
                    else if (metricIndex === 45)
                        values.push(item && item.avgSlowestCharTime ? Number(item.avgSlowestCharTime) : 0)
                    else if (metricIndex === 46)
                        values.push(item && item.avgLongestCorrectStreak ? Number(item.avgLongestCorrectStreak) : 0)
                    else if (metricIndex === 47)
                        values.push(item && item.avgLongestWrongStreak ? Number(item.avgLongestWrongStreak) : 0)
                    else
                        values.push(item && item.peakLongestCorrectStreak ? Number(item.peakLongestCorrectStreak) : 0)
                }
                return values
            }
            property var chartCategories: {
                var categories = []
                for (var i = 0; i < displayData.length; i++)
                    categories.push(String(i + 1))
                return categories
            }

            // ADR-799：ChartView 无无障碍接口，柱值读屏全静默（横轴
            // 日期标签已由 ADR-798 可读，值没有）。摘要给读屏：当前
            // 指标名（取当前组条选中项文字，与可见选中态同源）+ 周期
            // 数 + 最高 + 最近，精度与纵轴刻度同款（axisLabelFormat）。
            property string accessibleSummary: {
                var values = chartValues
                if (!hasData || !values || values.length === 0)
                    return qsTr("暂无趋势数据")
                var sel = metricGroupSelectors[metricGroupIndex]
                var metric = sel && sel.currentItem ? sel.currentItem.text : ""
                var max = 0
                for (var i = 0; i < values.length; i++)
                    if (isFinite(values[i]) && values[i] > max)
                        max = values[i]
                var digits = axisLabelFormat === "%.2f" ? 2
                        : (axisLabelFormat === "%.1f" ? 1 : 0)
                var latest = values[values.length - 1]
                return qsTr("%1，共 %2 个周期，最高 %3，最近 %4")
                    .arg(metric).arg(values.length)
                    .arg(Number(max).toFixed(digits))
                    .arg(Number(isFinite(latest) ? latest : 0).toFixed(digits))
            }

            function formatAxisLabel(item, index) {
                if (typeof index !== "number" || !Number.isFinite(index)
                        || Math.trunc(index) !== index || index < 0)
                    index = 0
                if (!item || typeof item.date !== "string" || !item.date)
                    return String(index + 1)
                if (labelStride > 1 && index % labelStride !== 0 && index !== displayData.length - 1)
                    return " "
                var dateText = item.date
                var period = item && item.period ? item.period : "day"
                if (period === "hour" && dateText.length >= 13)
                    return dateText.substring(11, 13) + qsTr("时")
                if (period === "week") {
                    var weekIndex = dateText.indexOf("-W")
                    return weekIndex >= 0 ? qsTr("第%1周").arg(dateText.substring(weekIndex + 2)) : dateText
                }
                if (period === "month" && dateText.length >= 7)
                    return dateText.substring(5, 7) + qsTr("月")
                if (dateText.length >= 10)
                    return dateText.substring(5, 10)
                return dateText
            }

            ChartView {
                id: trendChartView
                Accessible.role: Accessible.Graphic  // ADR-799
                Accessible.name: qsTr("打字趋势图")
                Accessible.description: trendChart.accessibleSummary
                anchors.fill: parent
                anchors.bottomMargin: 28
                visible: trendChart.hasData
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
                    id: trendAxisX
                    categories: trendChart.chartCategories
                    labelsColor: "transparent"
                    lineVisible: false
                }

                ValueAxis {
                    id: trendAxisY
                    min: 0
                    max: trendChart.axisMax
                    tickCount: 4
                    labelFormat: trendChart.axisLabelFormat
                    labelsColor: Theme.currentTheme.colors.textSecondaryColor
                    gridLineColor: Theme.currentTheme.colors.dividerBorderColor
                    lineVisible: false
                }

                BarSeries {
                    axisX: trendAxisX
                    axisY: trendAxisY
                    barWidth: trendChart.displayData.length > 30 ? 0.45 : 0.72
                    labelsVisible: false

                    BarSet {
                        label: trendChart.metricIndex === 0
                            ? qsTr("字数")
                            : trendChart.metricIndex === 1
                            ? qsTr("耗时")
                            : trendChart.metricIndex === 2
                            ? qsTr("错误字")
                            : trendChart.metricIndex === 3
                            ? qsTr("正确字")
                            : trendChart.metricIndex === 4
                            ? qsTr("正确率")
                            : trendChart.metricIndex === 5
                            ? qsTr("速度")
                            : trendChart.metricIndex === 6
                            ? qsTr("场次")
                            : trendChart.metricIndex === 7
                            ? qsTr("最高速度")
                            : trendChart.metricIndex === 8
                            ? qsTr("键准")
                            : trendChart.metricIndex === 9
                            ? qsTr("峰值速度")
                            : trendChart.metricIndex === 10
                            ? qsTr("平均峰值速度")
                            : trendChart.metricIndex === 11
                            ? qsTr("平均正确率")
                            : trendChart.metricIndex === 12
                            ? qsTr("总击键数")
                            : trendChart.metricIndex === 13
                            ? qsTr("总修正次数")
                            : trendChart.metricIndex === 14
                            ? qsTr("总退格次数")
                            : trendChart.metricIndex === 15
                            ? qsTr("总标顶次数")
                            : trendChart.metricIndex === 16
                            ? qsTr("平均码长")
                            : trendChart.metricIndex === 17
                            ? qsTr("平均打词率")
                            : trendChart.metricIndex === 18
                            ? qsTr("峰值码长")
                            : trendChart.metricIndex === 19
                            ? qsTr("平均峰值码长")
                            : trendChart.metricIndex === 20
                            ? qsTr("峰值击键")
                            : trendChart.metricIndex === 21
                            ? qsTr("平均峰值击键")
                            : trendChart.metricIndex === 22
                            ? qsTr("平均击键")
                            : trendChart.metricIndex === 23
                            ? qsTr("平均有效速度")
                            : trendChart.metricIndex === 24
                            ? qsTr("峰值有效速度")
                            : trendChart.metricIndex === 25
                            ? qsTr("峰值正确率")
                            : trendChart.metricIndex === 26
                            ? qsTr("峰值打词率")
                            : trendChart.metricIndex === 27
                            ? qsTr("峰值键准")
                            : trendChart.metricIndex === 28
                            ? qsTr("平均错字")
                            : trendChart.metricIndex === 29
                            ? qsTr("峰值错字")
                            : trendChart.metricIndex === 30
                            ? qsTr("平均修正")
                            : trendChart.metricIndex === 31
                            ? qsTr("峰值修正")
                            : trendChart.metricIndex === 32
                            ? qsTr("平均退格")
                            : trendChart.metricIndex === 33
                            ? qsTr("峰值退格")
                            : trendChart.metricIndex === 34
                            ? qsTr("平均标顶")
                            : trendChart.metricIndex === 35
                            ? qsTr("峰值标顶")
                            : trendChart.metricIndex === 36
                            ? qsTr("平均耗时")
                            : trendChart.metricIndex === 37
                            ? qsTr("峰值耗时")
                            : trendChart.metricIndex === 38
                            ? qsTr("平均字数")
                            : trendChart.metricIndex === 39
                            ? qsTr("峰值字数")
                            : trendChart.metricIndex === 40
                            ? qsTr("平均正确字数")
                            : trendChart.metricIndex === 41
                            ? qsTr("峰值正确字数")
                            : trendChart.metricIndex === 42
                            ? qsTr("平均击键总数")
                            : trendChart.metricIndex === 43
                            ? qsTr("峰值击键总数")
                            : trendChart.metricIndex === 44
                            ? qsTr("总击键总数")
                            : trendChart.metricIndex === 45
                            ? qsTr("平均最慢字耗时")
                            : trendChart.metricIndex === 46
                            ? qsTr("平均最长连对")
                            : trendChart.metricIndex === 47
                            ? qsTr("平均最长连错")
                            : qsTr("峰值最长连对")
                        values: trendChart.chartValues
                        // Phase 53-part1：错误字系列用警示色（与 Phase 34
                        // 错误字数折线图同款 systemCriticalColor），
                        // 字数 / 耗时仍用主色。
                        // Phase 54-part1：正确字系列用成功色（与 Phase 35
                        // 正确字数折线图同款 systemSuccessColor），
                        // 字数 / 耗时仍用主色。
                        // Phase 55-part1：正确率系列用主色（比率量纲，不再
                        // 另设专色；与字数 / 耗时同款 primaryColor）。
                        // Phase 56-part1：速度系列亦用主色（速率量纲，不再
                        // 另设专色；与字数 / 耗时 / 正确率同款 primaryColor）。
                        // Phase 61-part1：场次系列亦用主色（计数，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度同款 primaryColor）。
                        // Phase 62-part1：最高速度系列亦用主色（速率量纲，
                        // 不另设专色；与字数 / 耗时 / 正确率 / 速度同款 primaryColor）。
                        // Phase 63-part1：键准系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 最高速度同款 primaryColor）。
                        // Phase 64-part1：峰值速度系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 最高速度 / 键准同款 primaryColor）。
                        // Phase 69-part1：平均峰值速度系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 最高速度 / 键准 / 峰值速度同款 primaryColor）。
                        // Phase 71-part1：平均正确率系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度同款 primaryColor）。
                        // Phase 72-part1：总击键数系列亦用主色（计数，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率同款 primaryColor）。
                        // Phase 73-part1：总修正次数系列亦用主色（计数，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数同款 primaryColor）。
                        // Phase 74-part1：总退格次数系列亦用主色（计数，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数同款 primaryColor）。
                        // Phase 75-part1：总标顶次数系列亦用主色（计数，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数同款 primaryColor）。
                        // Phase 76-part1：平均码长系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数同款 primaryColor）。
                        // Phase 77-part1：平均打词率系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长同款 primaryColor）。
                        // Phase 78-part1：峰值码长系列亦用主色（码长量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率同款 primaryColor）。
                        // Phase 79-part1：平均峰值码长系列亦用主色（码长量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长同款 primaryColor）。
                        // Phase 80-part1：峰值击键系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长同款 primaryColor）。
                        // Phase 81-part1：平均峰值击键系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键同款 primaryColor）。
                        // Phase 82-part1：平均击键系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键同款 primaryColor）。
                        // Phase 84-part1：平均有效速度系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键同款 primaryColor）。
                        // Phase 85-part1：峰值有效速度系列亦用主色（速率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度同款 primaryColor）。
                        // Phase 86-part1：峰值正确率系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度同款 primaryColor）。
                        // Phase 87-part1：峰值打词率系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率同款 primaryColor）。
                        // Phase 88-part1：峰值键准系列亦用主色（比率量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率同款 primaryColor）。
                        // Phase 89-part1：平均错误字数系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准同款 primaryColor）。
                        // Phase 90-part1：峰值错误字数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字同款 primaryColor）。
                        // Phase 91-part1：平均修正次数系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字同款 primaryColor）。
                        // Phase 92-part1：峰值修正次数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正同款 primaryColor）。
                        // Phase 93-part1：平均退格次数系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正同款 primaryColor）。
                        // Phase 94-part1：峰值退格次数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格同款 primaryColor）。
                        // Phase 95-part1：平均标顶次数系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格同款 primaryColor）。
                        // Phase 96-part1：峰值标顶次数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶同款 primaryColor）。
                        // Phase 97-part1：平均耗时系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶同款 primaryColor）。
                        // Phase 98-part1：峰值耗时系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时同款 primaryColor）。
                        // Phase 99-part1：平均字数系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时同款 primaryColor）。
                        // Phase 100-part1：峰值字数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数同款 primaryColor）。
                        // Phase 101-part1：平均正确字数系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数同款 primaryColor）。
                        // Phase 102-part1：峰值正确字数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数同款 primaryColor）。
                        // Phase 103-part1：平均击键总数系列亦用主色（计数均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数同款 primaryColor）。
                        // Phase 104-part1：峰值击键总数系列亦用主色（计数峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数同款 primaryColor）。
                        // Phase 105-part1：总击键总数系列亦用主色（计数总量量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数同款 primaryColor）。
                        // Phase 127-part1：平均最慢字耗时系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数同款 primaryColor）。
                        // Phase 132-part1：平均最长连错系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对同款 primaryColor）。
                        // Phase 133-part1：峰值最长连对系列亦用主色（峰值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错同款 primaryColor）。
                        // Phase 131-part1：平均最长连对系列亦用主色（均值量纲，不另设
                        // 专色；与字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时同款 primaryColor）。
                        color: trendChart.metricIndex === 2
                            ? Theme.currentTheme.colors.systemCriticalColor
                            : trendChart.metricIndex === 3
                            ? Theme.currentTheme.colors.systemSuccessColor
                            : Theme.currentTheme.colors.primaryColor
                        borderColor: trendChart.metricIndex === 2
                            ? Theme.currentTheme.colors.systemCriticalColor
                            : trendChart.metricIndex === 3
                            ? Theme.currentTheme.colors.systemSuccessColor
                            : Theme.currentTheme.colors.primaryColor
                    }
                }
            }

            Item {
                anchors.fill: parent
                visible: trendChart.hasData

                Repeater {
                    model: trendChart.displayData

                    Text {
                        width: trendChart.axisLabelWidth
                        height: 24
                        x: trendChart.plotLeft
                            + ((index + 0.5) / Math.max(1, trendChart.displayData.length)) * trendChart.plotWidth
                            - width / 2
                        y: parent.height - height
                        typography: Typography.Caption
                        color: Theme.currentTheme.colors.textSecondaryColor
                        horizontalAlignment: Text.AlignHCenter
                        verticalAlignment: Text.AlignVCenter
                        elide: Text.ElideRight
                        text: trendChart.formatAxisLabel(modelData, index)
                    }
                }
            }

            // 无数据占位
            EmptyState {
                anchors.centerIn: parent
                text: qsTr("暂无趋势数据")
                visible: !parent.hasData
            }
        }
    }
}
