import QtQuick 2.15
import QtQuick.Layouts 1.15
import RinUI
import "../components"

// 字符统计快照同步区块（Phase 7-part1，见 ADR-135；恢复入口见
// Phase 7-part3，ADR-137）：把 Phase 6 的离线快照 CLI 闭环接到设置页。
// 导出 / 导入 / 恢复均经 appBridge 转发到 CharStatsAdapter；文件选择
// 由 Bridge 的系统对话框完成，本组件只做按钮、状态文案与信号接线，
// 不持有同步本体。恢复是整表替换，故分两步：先预览拿删除清单，
// 确认对话框确认后才真正恢复，且确认时恒写恢复前备份（快照路径 +
// ".before-restore.json"），备份失败则取消恢复。
// 约定与 NetworkSection 一致：根为 ColumnLayout，标题行在组件内，
// 桥接经上下文 appBridge 直引，不另设 bridge 属性。
ColumnLayout {
    spacing: 4

    property string statusText: qsTr("尚未同步：导出快照后拿到另一台设备导入即可合并")
    property string pendingRestorePath: ""
    property int pendingRestoreDeleted: 0
    property int pendingRestoreRestored: 0
    property string pendingRestoreCharsText: ""
    // 学习分析报告（Phase 8-part2，见 ADR-140）：只读展示，与 CLI
    // report 子命令同一口径；报告本身不写盘、不改库。
    // Phase 8-part3，见 ADR-150：参数面板（榜单字数 / 最低次数）
    // 只改本次生成用的参数，不改报告口径；空榜文案用本次参数。
    // Phase 8-part4，见 ADR-151：报告导出按钮（同一参数面板取值，
    // 经 Bridge 系统保存对话框导出 JSON）；查看本身仍不写盘，
    // 只有点导出才写所选路径那一份文件，导出失败不清空已展示报告。
    property string reportStatusText: qsTr("尚未生成：点“查看学习报告”即可只读聚合本机统计")
    property int reportMinCountShown: 5
    property bool reportLoaded: false
    property string reportTotalsText: ""
    property string reportWeakestText: ""
    property string reportSlowestText: ""
    property string reportMostText: ""
    property string reportBucketsText: ""
    // 按日趋势（Phase 9-part2，见 ADR-154）：只读展示最近 N 天的
    // 每日总量，与 CLI daily 子命令同一口径；查看不改库、不写盘。
    // 无记录的天不补 0、不进列表，展示文本只含当日有日行的天。
    // Phase 10-part1，见 ADR-158：展示区新增 DailyTrendChart
    // 折线图（击键 / 错误双线，同一 days 列表，不补 0）。
    // Phase 10-part2，见 ADR-159：展示区再加两张质量分图
    // （错误率 / 平均耗时各一线，分图不共轴，同一 days 列表）。
    property string dailyTrendStatusText: qsTr("尚未生成：点“查看按日趋势”即可只读聚合最近 30 天")
    property int dailyTrendDaysShown: 30
    property bool dailyTrendLoaded: false
    property string dailyTrendText: ""
    // 按日趋势折线图（Phase 10-part1，见 ADR-158）：存放
    // Loaded 信号的 days 列表原样下发给 DailyTrendChart，只读
    // 展示；失败时清空，避免旧图残留。
    property var dailyTrendDays: []
    // 按日单字榜单（Phase 9-part3，见 ADR-155）：只读展示今日单字
    // 三榜，与 CLI daily-ranking 子命令同一口径；查看不改库、不写盘。
    // Phase 10-part3，见 ADR-160：展示区新增 DailyRankingBarChart
    // 柱状图三张（最弱 / 最慢 / 练得最多各一图，分图不合图）。
    // Phase 9-part4，见 ADR-156：趋势卡与榜单卡内各加导出按钮
    // （按面板参数调 Bridge 系统保存对话框槽，导出成功与失败只改
    // 状态行、不碰展示区，导出失败走专用 exportFailed 信号）。
    // QML 只给今日入口（不设日期文本框，见 ADR-154 同款理由），
    // 指定某日仍走 CLI daily-ranking --day；失败只改状态行、不碰
    // 已展示的趋势区与报告区（榜单的状态行、展示区、Loaded 标志
    // 各自独立，互不清空）。
    property string dailyRankingStatusText: qsTr("尚未生成：点“查看今日单字榜单”即可只读聚合今日单字三榜")
    property int dailyRankingMinCountShown: 5
    property bool dailyRankingLoaded: false
    property string dailyRankingTotalsText: ""
    property string dailyRankingWeakestText: ""
    property string dailyRankingSlowestText: ""
    property string dailyRankingMostText: ""
    property string dailyRankingBucketsText: ""
    // Phase 10-part3，见 ADR-160：存放 Loaded 信号的三榜原样
    // 下发给 DailyRankingBarChart，只读展示；失败时清空，避免旧图残留。
    property var dailyRankingWeakestEntries: []
    property var dailyRankingSlowestEntries: []
    property var dailyRankingMostEntries: []

    function _formatReportEntries(entries, mode) {
        if (!entries || entries.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(reportMinCountShown)
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (mode === "error")
                parts.push(e.ch + " " + e.errorRate + "%（" + e.charCount + "次）")
            else if (mode === "slow")
                parts.push(e.ch + " " + e.avgMs + "ms（" + e.charCount + "次）")
            else
                parts.push(e.ch + " " + e.charCount + "次")
        }
        return parts.join("、")
    }

    function _formatDailyRankingEntries(entries, mode) {
        if (!entries || entries.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(dailyRankingMinCountShown)
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (mode === "error")
                parts.push(e.ch + " " + e.errorRate + "%（" + e.charCount + "次）")
            else if (mode === "slow")
                parts.push(e.ch + " " + e.avgMs + "ms（" + e.charCount + "次）")
            else
                parts.push(e.ch + " " + e.charCount + "次")
        }
        return parts.join("、")
    }

    function _formatDailyTrend(days) {
        if (!days || days.length === 0)
            return qsTr("该区间内暂无日记录")
        var parts = []
        for (var i = 0; i < days.length; i++) {
            var d = days[i]
            parts.push(d.day + "：" + d.total_keystrokes + "次击键、"
                + d.total_errors + "错、错误率" + d.error_rate + "%、平均"
                + d.avg_ms + "ms、" + d.distinct_chars + "字")
        }
        return parts.join("\n")
    }

    SettingSectionHeader {
        text: qsTr("字符统计同步")
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导出快照")
        icon.name: "ic_fluent_arrow_upload_20_regular"
        description: qsTr("把本机字符统计导出为快照 JSON；增量导出只含上次同步后变化的字，并推进同步水位")

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("导出全量快照")
                onClicked: {
                    if (appBridge) appBridge.exportCharStatsSnapshot(false)
                }
            }

            Button {
                text: qsTr("导出增量快照")
                onClicked: {
                    if (appBridge) appBridge.exportCharStatsSnapshot(true)
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导入快照")
        icon.name: "ic_fluent_arrow_download_20_regular"
        description: qsTr("从另一台设备导出的快照合并进本机（同字取极值、重复导入幂等）；先预览可只看变化不写盘")

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("预览导入")
                onClicked: {
                    if (appBridge) appBridge.importCharStatsSnapshot(true)
                }
            }

            Button {
                text: qsTr("导入合并")
                highlighted: true
                onClicked: {
                    if (appBridge) appBridge.importCharStatsSnapshot(false)
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("恢复快照")
        icon.name: "ic_fluent_arrow_reset_20_regular"
        description: qsTr("用全量快照整表替换本机统计（快照里没有的字会被删除）；先预览删除清单，确认后才恢复，恢复前自动写一份备份")

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("预览恢复")
                onClicked: {
                    if (appBridge) appBridge.restoreCharStatsSnapshot()
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("学习分析报告")
        icon.name: "ic_fluent_document_text_20_regular"
        description: qsTr("只读聚合本机统计：总量 + 三榜 + 错误率分桶；查看不改库，导出才按当前参数写一份 JSON；改参数后点按钮重新生成或导出")

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    id: reportTopNSpinBox
                    from: 1
                    to: 50
                    value: 10
                }

                Text {
                    typography: Typography.Caption
                    text: qsTr("条")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("最低次数")
                }

                SpinBox {
                    id: reportMinCountSpinBox
                    from: 1
                    to: 100
                    value: 5
                }

                Text {
                    typography: Typography.Caption
                    text: qsTr("次")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看学习报告")
                    highlighted: true
                    onClicked: {
                        if (appBridge) appBridge.buildCharStatsReport(reportTopNSpinBox.value, reportMinCountSpinBox.value)
                    }
                }

                Button {
                    text: qsTr("导出报告 JSON")
                    onClicked: {
                        if (appBridge) appBridge.exportCharStatsReport(reportTopNSpinBox.value, reportMinCountSpinBox.value)
                    }
                }
            }
        }
    }

    // 报告展示区（放卡片外：SettingCard 内容槽为横向右区，放不下
    // 多行榜单；与底部同步状态行同款全宽文本行）。
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        visible: reportLoaded

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: reportTotalsText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("最弱（错误率最高）：%1").arg(reportWeakestText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("最慢（平均耗时最高）：%1").arg(reportSlowestText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("练得最多：%1").arg(reportMostText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("错误率分桶（零错 / 低 / 中 / 高）：%1").arg(reportBucketsText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: reportStatusText
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("按日趋势")
        icon.name: "ic_fluent_calendar_20_regular"
        description: qsTr("只读聚合最近 N 天的每日总量：击键、错误、错误率、平均耗时与当日字数；查看不改库，无记录的天不进列表")

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("最近天数")
                }

                SpinBox {
                    id: dailyTrendDaysSpinBox
                    from: 1
                    to: 90
                    value: 30
                }

                Text {
                    typography: Typography.Caption
                    text: qsTr("天")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看按日趋势")
                    highlighted: true
                    onClicked: {
                        if (appBridge) appBridge.buildCharStatsDailyTrend(dailyTrendDaysSpinBox.value)
                    }
                }

                Button {
                    text: qsTr("导出按日趋势 JSON")
                    onClicked: {
                        if (appBridge) appBridge.exportCharStatsDailyTrend(dailyTrendDaysSpinBox.value)
                    }
                }
            }
        }
    }

    // 趋势展示区（放卡片外，与报告展示区同款全宽文本行；
    // Phase 10-part1：折线图在前、逐日文本明细在后，同一
    // dailyTrendLoaded 门控，失败时整区隐藏；Phase 10-part2：
    // 计数图后接错误率 / 平均耗时两张质量分图，再接文本明细）。
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        visible: dailyTrendLoaded

        DailyTrendChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            trendDays: dailyTrendDays
        }

        // Phase 10-part2，见 ADR-159：质量分图在计数图之后、
        // 逐日文本明细之前，共享 dailyTrendLoaded 门控与同一
        // dailyTrendDays 列表；错误率与平均耗时量纲不同，各自
        // 一线一轴，不共轴、不双轴。
        DailyTrendMetricChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            trendDays: dailyTrendDays
            metricField: "error_rate"
        }

        DailyTrendMetricChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            trendDays: dailyTrendDays
            metricField: "avg_ms"
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyTrendText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: dailyTrendStatusText
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("今日单字榜单")
        icon.name: "ic_fluent_calendar_20_regular"
        description: qsTr("只读聚合今日单字三榜：最弱（错误率最高）、最慢（平均耗时最高）、练得最多，及错误率分桶；查看不改库，无记录的今日只显示空榜")

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    id: dailyRankingTopNSpinBox
                    from: 1
                    to: 50
                    value: 10
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("最低次数")
                }

                SpinBox {
                    id: dailyRankingMinCountSpinBox
                    from: 1
                    to: 100
                    value: 5
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看今日单字榜单")
                    highlighted: true
                    onClicked: {
                        if (appBridge) appBridge.buildCharStatsDailyRanking("", dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)
                    }
                }

                Button {
                    text: qsTr("导出今日单字榜单 JSON")
                    onClicked: {
                        if (appBridge) appBridge.exportCharStatsDailyRanking("", dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)
                    }
                }
            }
        }
    }

    // 榜单展示区（放卡片外，与报告展示区同款全宽文本行；
    // Phase 10-part3：柱状图在前、文本明细在后）。
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        visible: dailyRankingLoaded

        // Phase 10-part3，见 ADR-160：榜单柱状图在前、文本明细
        // 在后，共享 dailyRankingLoaded 门控与同一 Loaded payload；
        // 三榜量纲不同（% / ms / 次），各一图一轴，不合图、不双轴。
        DailyRankingBarChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            rankingEntries: dailyRankingWeakestEntries
            metricField: "errorRate"
            chartTitle: qsTr("最弱（错误率最高）")
        }

        DailyRankingBarChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            rankingEntries: dailyRankingSlowestEntries
            metricField: "avgMs"
            chartTitle: qsTr("最慢（平均耗时最高）")
        }

        DailyRankingBarChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            rankingEntries: dailyRankingMostEntries
            metricField: "charCount"
            chartTitle: qsTr("练得最多")
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyRankingTotalsText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("最弱（错误率最高）：%1").arg(dailyRankingWeakestText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("最慢（平均耗时最高）：%1").arg(dailyRankingSlowestText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("练得最多：%1").arg(dailyRankingMostText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("错误率分桶（零错 / 低 / 中 / 高）：%1").arg(dailyRankingBucketsText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: dailyRankingStatusText
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    Dialog {
        id: restoreConfirmDialog
        title: qsTr("确认恢复字符统计？")
        modal: true
        width: 420

        contentItem: ColumnLayout {
            spacing: 12

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("恢复会把本机统计整表替换为快照内容：共 %1 字，其中 %2 字会被删除（快照里没有的字）。恢复前会自动备份当前统计，备份失败则取消恢复。")
                    .arg(pendingRestoreRestored)
                    .arg(pendingRestoreDeleted)
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: pendingRestoreDeleted > 0
                text: qsTr("将被删除的字：%1").arg(pendingRestoreCharsText)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("备份将写入：%1").arg(pendingRestorePath + ".before-restore.json")
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            RowLayout {
                spacing: 8
                Layout.alignment: Qt.AlignRight

                Button {
                    text: qsTr("取消")
                    onClicked: restoreConfirmDialog.close()
                }

                Button {
                    text: qsTr("确认恢复")
                    onClicked: {
                        if (appBridge) appBridge.restoreCharStatsSnapshotFrom(pendingRestorePath, pendingRestorePath + ".before-restore.json")
                        restoreConfirmDialog.close()
                    }
                }
            }
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: statusText
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    Connections {
        target: appBridge
        function onCharStatsSyncExported(data) {
            statusText = qsTr("导出成功：%1快照，%2 字 → %3")
                .arg(data.kind === "delta" ? qsTr("增量") : qsTr("全量"))
                .arg(data.entries)
                .arg(data.path)
        }
        function onCharStatsSyncImported(data) {
            var prefix = data.dry_run ? qsTr("预览（未写盘）：") : qsTr("导入成功：")
            statusText = prefix + qsTr("共 %1 字，新增 %2 字，变化 %3 字")
                .arg(data.imported)
                .arg(data.new)
                .arg(data.changed)
        }
        function onCharStatsSyncFailed(message) {
            statusText = qsTr("同步失败：%1").arg(message)
        }
        function onCharStatsSyncRestorePreviewed(data) {
            pendingRestorePath = data.path
            pendingRestoreDeleted = data.deleted
            pendingRestoreRestored = data.restored
            var chars = data.deleted_chars
            if (!chars || chars.length === 0) {
                pendingRestoreCharsText = qsTr("无")
            } else {
                pendingRestoreCharsText = chars.slice(0, 20).join("、")
                if (chars.length > 20)
                    pendingRestoreCharsText += qsTr(" 等 %1 字").arg(chars.length)
            }
            restoreConfirmDialog.open()
        }
        function onCharStatsSyncRestored(data) {
            statusText = qsTr("恢复成功：共 %1 字，删除 %2 字，恢复前备份 → %3")
                .arg(data.restored)
                .arg(data.deleted)
                .arg(data.backup_path)
        }
        function onCharStatsReportLoaded(data) {
            reportMinCountShown = reportMinCountSpinBox.value
            var totals = data.totals || {}
            reportTotalsText = qsTr("共 %1 字，%2 次击键，%3 次错误，错误率 %4%，平均耗时 %5ms")
                .arg(totals.distinct_chars || 0)
                .arg(totals.total_keystrokes || 0)
                .arg(totals.total_errors || 0)
                .arg(totals.error_rate || 0)
                .arg(totals.avg_ms || 0)
            reportWeakestText = _formatReportEntries(data.weakest_by_error_rate, "error")
            reportSlowestText = _formatReportEntries(data.slowest_by_avg_ms, "slow")
            reportMostText = _formatReportEntries(data.most_practiced, "count")
            var buckets = data.error_rate_buckets || {}
            reportBucketsText = (buckets.zero || 0) + " / " + (buckets.low || 0)
                + " / " + (buckets.medium || 0) + " / " + (buckets.high || 0)
            reportLoaded = true
            reportStatusText = qsTr("报告已生成（只读，未改库）")
        }
        function onCharStatsReportFailed(message) {
            reportLoaded = false
            reportStatusText = qsTr("报告生成失败：%1").arg(message)
        }
        function onCharStatsReportExported(data) {
            reportStatusText = qsTr("报告已导出：%1（榜单 %2 条，最低 %3 次）")
                .arg(data.path)
                .arg(data.top_n)
                .arg(data.min_count)
        }
        function onCharStatsReportExportFailed(message) {
            reportStatusText = qsTr("报告导出失败：%1").arg(message)
        }
        function onCharStatsDailyTrendLoaded(data) {
            dailyTrendDaysShown = dailyTrendDaysSpinBox.value
            dailyTrendDays = data.days || []
            dailyTrendText = _formatDailyTrend(data.days)
            dailyTrendLoaded = true
            dailyTrendStatusText = qsTr("按日趋势已生成（只读，未改库）：%1 至 %2，共 %3 天有记录")
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.day_count)
        }
        function onCharStatsDailyTrendFailed(message) {
            dailyTrendLoaded = false
            dailyTrendDays = []
            dailyTrendStatusText = qsTr("按日趋势生成失败：%1").arg(message)
        }
        function onCharStatsDailyTrendExported(data) {
            dailyTrendStatusText = qsTr("按日趋势已导出：%1（%2 至 %3，共 %4 天有记录）")
                .arg(data.path)
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.day_count)
        }
        function onCharStatsDailyTrendExportFailed(message) {
            dailyTrendStatusText = qsTr("按日趋势导出失败：%1").arg(message)
        }
        function onCharStatsDailyRankingLoaded(data) {
            dailyRankingMinCountShown = dailyRankingMinCountSpinBox.value
            var totals = data.totals || {}
            dailyRankingTotalsText = qsTr("%1：共 %2 字，%3 次击键，%4 次错误，错误率 %5%，平均耗时 %6ms")
                .arg(data.day || "")
                .arg(totals.distinct_chars || 0)
                .arg(totals.total_keystrokes || 0)
                .arg(totals.total_errors || 0)
                .arg(totals.error_rate || 0)
                .arg(totals.avg_ms || 0)
            dailyRankingWeakestEntries = data.weakest_by_error_rate || []
            dailyRankingSlowestEntries = data.slowest_by_avg_ms || []
            dailyRankingMostEntries = data.most_practiced || []
            dailyRankingWeakestText = _formatDailyRankingEntries(data.weakest_by_error_rate, "error")
            dailyRankingSlowestText = _formatDailyRankingEntries(data.slowest_by_avg_ms, "slow")
            dailyRankingMostText = _formatDailyRankingEntries(data.most_practiced, "count")
            var buckets = data.error_rate_buckets || {}
            dailyRankingBucketsText = (buckets.zero || 0) + " / " + (buckets.low || 0)
                + " / " + (buckets.medium || 0) + " / " + (buckets.high || 0)
            dailyRankingLoaded = true
            dailyRankingStatusText = qsTr("今日单字榜单已生成（只读，未改库）")
        }
        function onCharStatsDailyRankingFailed(message) {
            dailyRankingLoaded = false
            dailyRankingWeakestEntries = []
            dailyRankingSlowestEntries = []
            dailyRankingMostEntries = []
            dailyRankingStatusText = qsTr("今日单字榜单生成失败：%1").arg(message)
        }
        function onCharStatsDailyRankingExported(data) {
            dailyRankingStatusText = qsTr("今日单字榜单已导出：%1（%2，榜单 %3 条，最低 %4 次）")
                .arg(data.path)
                .arg(data.day)
                .arg(data.top_n)
                .arg(data.min_count)
        }
        function onCharStatsDailyRankingExportFailed(message) {
            dailyRankingStatusText = qsTr("今日单字榜单导出失败：%1").arg(message)
        }
    }
}
