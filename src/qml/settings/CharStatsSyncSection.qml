import QtQuick 2.15
import QtQuick.Controls 2.15 as QQC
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
    id: root
    objectName: "charStatsSyncSection"
    spacing: 4

    property string statusText: ""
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
    property string reportStatusText: ""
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
    // 每日总量：击键、错误、错误率、平均耗时与当日字数；逐日文本明细每行末尾追加总耗时（Phase 49-part1，见 ADR-245）；无记录的天不进列表。
    property string dailyTrendStatusText: ""
    property int dailyTrendDaysShown: 30
    property bool dailyTrendLoaded: false
    property string dailyTrendText: ""
    // 按日趋势折线图（Phase 10-part1，见 ADR-158）：存放
    // Loaded 信号的 days 列表原样下发给 DailyTrendChart，只读
    // 展示；失败时清空，避免旧图残留。
    property var dailyTrendDays: []
    // 按日单字榜单（Phase 9-part3，见 ADR-155）：只读展示某日单字
    // 三榜，与 CLI daily-ranking 子命令同一口径；查看不改库、不写盘。
    // Phase 10-part3，见 ADR-160：展示区新增 DailyRankingBarChart
    // 柱状图三张（最弱 / 最慢 / 练得最多各一图，分图不合图）。
    // Phase 9-part4，见 ADR-156：趋势卡与榜单卡内各加导出按钮
    // （按面板参数调 Bridge 系统保存对话框槽，导出成功与失败只改
    // 状态行、不碰展示区，导出失败走专用 exportFailed 信号）。
    // Phase 14-part1，见 ADR-170：榜单卡在今日按钮之外新增日期框
    // 与指定日按钮（日期框留空即今天；今日按钮与调用原样保留，
    // 指定日复用同一 Adapter / Bridge / 处理器与展示区，不新增
    // 后端口径）；失败只改状态行并清空榜单展示区（与既有
    // Failed 处理器一致），不碰趋势区与报告区。
    property string dailyRankingStatusText: ""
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
    // 按日明细传输（Phase 11-part2，见 ADR-163）：导出最近 N 天的
    // 明细载体（与 CLI daily-export 同口径），或从另一台设备的
    // 明细文件加法导入。导入分两步：先预览拿合并报告，确认
    // 对话框确认后才真实合并；加法合并没有减法逆操作、也不
    // 设备份，确认对话框必须明示“导入后无法撤销”。已导入过
    // 的文件预览时 already_imported 为真，不弹确认对话框，
    // 真实导入将是 no-op。导出失败走专用 exportFailed 信号，
    // 不碰导入预览状态；预览 / 导入失败共用 failed 信号，只改
    // 本卡状态行。
    property string dailyDetailStatusText: ""
    property int dailyDetailDaysShown: 30
    // 守卫导出（Phase 12-part2，见 ADR-166）：blocked 时才记下
    // 待放行的路径与天数，“仍要导出”按钮用同一路径直接放行，
    // 不再弹一次保存对话框；成功或失败后清掉，避免旧路径被误放行。
    property bool dailyDetailGuardBlocked: false
    property string pendingGuardedDailyDetailPath: ""
    property int pendingGuardedDailyDetailDays: 30
    property string pendingDailyDetailPath: ""
    property int pendingDailyDetailImported: 0
    property int pendingDailyDetailNew: 0
    property int pendingDailyDetailChanged: 0
    property string pendingDailyDetailChangedRowsText: ""
    // Phase 23-part1，见 ADR-188：待导入文件与既往回执区间的重叠
    // 预警文案（空串 = 无重叠或已导入文件，不显示预警行）。
    property string pendingDailyDetailOverlapText: ""
    // 按日明细恢复（Phase 21-part1，见 ADR-184）：与 CLI
    // daily-restore 同款语义——先预览拿载体声明区间与本机现有
    // 行数，确认对话框确认后才原子替换该区间日行；回执与账本
    // 一律不动，恢复后重导同一文件仍被回执挡住。失败复用导入
    // 侧 failed 信号，只改本卡状态行，不碰传输卡的预览状态。
    property string dailyDetailRestoreStatusText: ""
    property string pendingDailyDetailRestorePath: ""
    property string pendingDailyDetailRestoreStartDay: ""
    property string pendingDailyDetailRestoreEndDay: ""
    property int pendingDailyDetailRestoreIncoming: 0
    property int pendingDailyDetailRestoreExisting: 0
    // 按日明细删除（Phase 24-part2，见 ADR-191）：与 CLI
    // daily-delete 同款语义——先预览拿区间内本机现有行数与有
    // 记录的天，确认对话框确认后才原子删除该区间日行；回执与
    // 账本一律不动，删除不是撤销导入，删后重导同一文件仍被回执
    // 挡住。删前务必先用传输卡导出该区间备份：删错后可用恢复卡
    // 把备份写回该区间。预览不 flush，会话内未落库的当日行不在
    // 预览计数内，删除报告的行数才是权威值。
    property string dailyDetailDeleteStatusText: qsTr("尚未删除：填起止日期（YYYY-MM-DD，闭区间），先预览区间内现有行数，确认后才删除；删前请先用传输卡导出该区间备份")
    property string pendingDailyDetailDeleteStartDay: ""
    property string pendingDailyDetailDeleteEndDay: ""
    property int pendingDailyDetailDeleteExisting: 0
    property string pendingDailyDetailDeleteDaysText: ""
    // 按日明细区间汇总（Phase 25-part2，见 ADR-194）：只读查看
    // 起止日期闭区间的总量（与 CLI daily-summary 同口径，见
    // ADR-193）；查看先 flush 再读日表，会话内未落库的当日击键
    // 也计入，汇总值即当前权威值，不是预览值。无日仓时仍展示
    // 零汇总，不得把零汇总读成“无日仓”；失败时清空展示区，
    // 只改本卡状态行，不碰删除卡与传输卡的状态。
    property string dailyRangeSummaryStatusText: ""
    property bool dailyRangeSummaryLoaded: false
    property string dailyRangeSummaryText: ""
    // 按日明细区间单字榜单（Phase 27-part2，见 ADR-199）：只读查看
    // 起止日期闭区间的跨日聚合三榜（与 CLI daily-range-ranking
    // 同口径，见 ADR-198；totals 与区间汇总同源，条目不含单日
    // 极值）。查看先 flush 再读日表，会话内未落库的当日击键
    // 也计入，榜单值即当前权威值，不是预览值。无日仓时仍展示
    // 空榜，不得把空榜读成“无日仓”；失败时清空展示区，只改
    // 本卡状态行，不碰区间汇总卡的状态。展示区复用 Phase 10
    // DailyRankingBarChart（三榜各一图，分图不合图），放卡片外
    // 与今日榜单展示区同款全宽布局；导出失败走专用
    // ExportFailed 处理器，只改状态行、不碰已展示榜单。
    property string dailyRangeRankingStatusText: ""
    property int dailyRangeRankingMinCountShown: 5
    property bool dailyRangeRankingLoaded: false
    property string dailyRangeRankingTotalsText: ""
    property string dailyRangeRankingWeakestText: ""
    property string dailyRangeRankingSlowestText: ""
    property string dailyRangeRankingMostText: ""
    property string dailyRangeRankingBucketsText: ""
    property var dailyRangeRankingWeakestEntries: []
    property var dailyRangeRankingSlowestEntries: []
    property var dailyRangeRankingMostEntries: []
    // 按日明细双区间对比（Phase 28-part2，见 ADR-202）：只读查看
    // 基准区间与对比区间（与 CLI daily-range-comparison 同口径，
    // 见 ADR-201；totals_delta 为对比区间减基准区间，两变化榜
    // 只收两区间均达标且错误率有变化的字）。查看先 flush 再读
    // 日表，会话内未落库的当日击键也计入，对比值即当前权威值，
    // 不是预览值。无日仓时仍展示空对比，不得把空对比读成
    // “无日仓”；失败时清空展示区，只改本卡状态行，不碰区间
    // 榜单卡的状态。展示区不复用 Phase 10 DailyRankingBarChart：
    // 变化榜的量纲是带符号的百分点差值（进步为负），而该组件
    // 纵轴从 0 起、只画非负量，套用会把进步画成负柱或截断，
    // 且单柱画不出基准 / 对比两端点；故用文本明细同时给出
    // 两端错误率与差值。Phase 32-part1，见 ADR-211：展示区在
    // 总量差之后、变化榜文本明细之前再加 DailyRangeComparisonDeltaChart
    // 发散图（零线居中、进步向左成功色、退步向右警示色，单行文本
    // 同时给出两端错误率与差值，补齐单柱丢两端点的问题），与
    // 文本明细共享 dailyRangeComparisonLoaded 门控与同一 Loaded
    // payload 的两榜列表。导出失败走专用 ExportFailed 处理器，
    // 只改状态行、不碰已展示对比。
    // 区间对比卡原描述（ADR-447 删文案后移入注释）：变化榜另有发散图（进步向左、退步向右，零线居中，单行同时给出两端错误率与差值）。
    property string dailyRangeComparisonStatusText: ""
    property int dailyRangeComparisonMinCountShown: 5
    property bool dailyRangeComparisonLoaded: false
    property string dailyRangeComparisonBaseText: ""
    property string dailyRangeComparisonCompareText: ""
    property string dailyRangeComparisonDeltaText: ""
    property string dailyRangeComparisonImprovedText: ""
    property string dailyRangeComparisonWorsenedText: ""
    property var dailyRangeComparisonImprovedEntries: []
    property var dailyRangeComparisonWorsenedEntries: []
    // 按日明细单字历史轨迹（Phase 29-part2，见 ADR-205）：只读
    // 展示某字在闭区间内的逐日轨迹，与 CLI daily-char-history
    // 同口径。Phase 30-part1，见 ADR-207：展示区在逐日文本明细
    // 之前加错误率折线图，画法定为断点语义——无记录天不画点、
    // 不连线、不补零，孤立单日只画点；练了但全对（0%）的点与
    // 无记录天的空白可区分。Phase 31-part1，见 ADR-209：
    // 错误率图之后再加平均耗时 / 击键数两张量纲分图，同断点
    // 语义、同门控、同一 series，分图不合图、不双轴。轨迹不设
    // min_count 门槛，练 1 次的字也有轨迹；查看与导出均不写库、
    // 不记账、不记回执。
    // 导出失败走专用 ExportFailed 处理器，只改状态行、不碰已
    // 展示轨迹与折线图。
    // 单字历史轨迹卡原描述（ADR-447 删文案后移入注释）：展示区为正确字数折线图、错误字数折线图、错误率折线图、平均耗时折线图、击键数折线图加逐日文本明细，另有耗时区间图与当日总耗时图。
    // 各图量纲各异、分图不合图，折线图按断点语义画，无记录天不画点、不连线、不补零，孤立单日只画点，耗时区间图的最快线在 minMs 为 0 的天断开（0 表示当日无正确击键，不是 0ms）。
    // 文本明细里无记录天明示“无记录”，与练了但全对 / 全错可区分，有记录天行末追加总耗时（Phase 47-part1，见 ADR-241）；汇总行末尾追加总耗时（Phase 48-part1，见 ADR-243）。
    // 错误字数图在错误率图之前，先看绝对错误量、再看错误率，以免百分比掩盖量级；正确字数图在错误字数图之前，先看练对量、再看错误量；当日总耗时图在耗时区间图之后，先看单次快慢与波动、再看当日总投入。
    property string dailyCharHistoryStatusText: ""
    property bool dailyCharHistoryLoaded: false
    property string dailyCharHistoryTotalsText: ""
    property string dailyCharHistorySeriesText: ""
    // Phase 30-part1，见 ADR-207：存放 Loaded 信号的 series 列表
    // 原样下发给 DailyCharHistoryChart，只读展示错误率折线图
    // （断点语义）；失败时清空，避免旧图残留，导出成功 / 失败
    // 只改状态行、不碰已展示轨迹与折线图。
    property var dailyCharHistorySeries: []
    // 导出区间账本列表（Phase 13-part1，见 ADR-168）：只读查看
    // 本机账本（与 CLI daily-export-ledger 同口径，QML 缺省只展示
    // 指纹前 12 位）；查看不写盘、不记账、不改库。无账本能力时
    // loaded 仍为假，状态行明示“无账本能力”，不得把空列表读成
    // “无重叠导出”；失败时清空旧列表，避免旧账本残留。
    // Phase 15-part1（见 ADR-173）：账本卡另有完整指纹开关
    // （dailyExportLedgerFullFingerprint，缺省关）与账本导出按钮；
    // 导出失败走专用 ExportFailed 处理器，只改状态行、不碰已展示
    // 的账本列表。
    property var dailyExportLedgerEntries: []
    property bool dailyExportLedgerLoaded: false
    property bool dailyExportLedgerFullFingerprint: false
    property string dailyExportLedgerStatusText: ""
    // 按日明细导入回执列表（Phase 16-part1，见 ADR-175）：只读查看
    // 本机回执（Service.list_daily_import_receipts 同口径）；查看不
    // 写盘、不记账、不改库。无回执能力时 loaded 仍为假，状态行明示
    // “无回执能力”，不得把空列表读成“未导入过”；失败时清空旧列表，
    // 避免旧回执残留。指纹缺省只展示前 12 位，与账本卡同款。
    // Phase 17-part1（见 ADR-177）：回执卡另有完整指纹开关
    // （dailyImportReceiptsFullFingerprint，缺省关）与回执导出按钮；
    // 导出失败走专用 ExportFailed 处理器，只改状态行、不碰已展示
    // 的回执列表。
    // 导入回执卡原描述（ADR-447 删文案后移入注释）：回执只防同一文件重复导入，不防区间重叠的不同文件。
    property var dailyImportReceiptsEntries: []
    property bool dailyImportReceiptsLoaded: false
    property bool dailyImportReceiptsFullFingerprint: false
    property string dailyImportReceiptsStatusText: ""

    // ADR-452（R4 第三遍，I15）：每卡进行中标志——此前 15 张卡 43 个按钮
    // 全无进行中守卫，桥接调用全是 GUI 线程同步（文件对话框 + 同步文件
    // I/O，信号在调用内同步发出），操作期间无即时反馈、快速双击可重复
    // 触发导出 / 导入。改：每卡一个标志，按钮禁用 + 行内 20px 固定占位
    // 转圈（ADR-451 I14 同款）；调用经 Qt.callLater 递延一帧。
    // ADR-459（I15a，改 ADR-452 的清标志契约）：入口走 worker 后信号
    // 不再在调用内同步发出，标志改由结果信号清——成功 / 失败信号首行
    // 即清本卡标志。对话框槽返回是否派发：取消 / 未选 / 无桥接时不发
    // 信号，callLater 内见 dispatched 为假才立即清标志；直通槽恒派发，
    // callLater 内只在无桥接时清标志。ADR-461：失败信号按卡拆分
    // （ExportFailed / ImportFailed / RestoreFailed），各清本卡标志——
    // 此前共用 charStatsSyncFailed 时其一失败会提前清掉另一在飞卡的
    // 标志（见 ADR-459 已知局限）；预览与真实恢复共用 RestoreFailed，
    // 两步同属恢复卡同一确认流程。
    // ADR-458（R4 第三遍，I15b）：同卡参数输入（SpinBox / TextField，
    // 共 25 个）绑同一标志禁用——调用已在 callLater 内取值，一帧窗口
    // 内改值不影响本次调用，但进行中可编辑会误导用户以为能改本次
    // 参数；禁用只跟标志走，不另加状态。无参数的卡（快照 / 恢复 /
    // 账本 / 回执）无输入可绑；两处纯本地指纹开关同 ADR-452 一样
    // 不进守卫。
    property bool snapshotBusy: false
    property bool snapshotImportBusy: false
    property bool snapshotRestoreBusy: false
    property bool dailyDetailBusy: false
    property bool dailyDetailRestoreBusy: false
    property bool dailyDetailDeleteBusy: false
    property bool dailyRangeSummaryBusy: false
    property bool dailyRangeRankingBusy: false
    property bool dailyRangeComparisonBusy: false
    property bool dailyCharHistoryBusy: false
    property bool dailyExportLedgerBusy: false
    property bool dailyImportReceiptsBusy: false
    property bool reportBusy: false
    property bool dailyTrendBusy: false
    property bool dailyRankingBusy: false

    // Phase 45-part1，见 ADR-237：每项末尾追加条目总耗时（累计
    // total_ms 原值取整 1 位），既有三档文案顺序不动；与区间榜单
    // _formatDailyRangeRankingEntries 同款追加口径。
    function _formatReportEntries(entries, mode) {
        if (!entries || entries.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(reportMinCountShown)
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (mode === "error")
                parts.push(e.ch + " " + e.errorRate + "%（" + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms）")
            else if (mode === "slow")
                parts.push(e.ch + " " + e.avgMs + "ms（" + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms）")
            else
                parts.push(e.ch + " " + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms")
        }
        return parts.join("、")
    }

    // Phase 45-part1，见 ADR-237：每项末尾追加条目总耗时（当日
    // total_ms 原值取整 1 位），既有三档文案顺序不动；与区间榜单
    // _formatDailyRangeRankingEntries 同款追加口径。
    function _formatDailyRankingEntries(entries, mode) {
        if (!entries || entries.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(dailyRankingMinCountShown)
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (mode === "error")
                parts.push(e.ch + " " + e.errorRate + "%（" + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms）")
            else if (mode === "slow")
                parts.push(e.ch + " " + e.avgMs + "ms（" + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms）")
            else
                parts.push(e.ch + " " + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms")
        }
        return parts.join("、")
    }

    // Phase 27-part2，见 ADR-199：与 _formatDailyRankingEntries
    // 同款条目文案，空榜提示取本卡的最低次数（不用今日榜单的
    // dailyRankingMinCountShown，以免两卡参数不同时文案串位）。
    // Phase 43-part1，见 ADR-233：每项末尾追加条目总耗时（区间内
    // 该字 total_ms 原值加总，1 位小数），既有三档文案顺序不动。
    function _formatDailyRangeRankingEntries(entries, mode) {
        if (!entries || entries.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(dailyRangeRankingMinCountShown)
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            if (mode === "error")
                parts.push(e.ch + " " + e.errorRate + "%（" + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms）")
            else if (mode === "slow")
                parts.push(e.ch + " " + e.avgMs + "ms（" + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms）")
            else
                parts.push(e.ch + " " + e.charCount + "次，总耗时 " + (e.totalMs || 0) + "ms")
        }
        return parts.join("、")
    }

    // Phase 28-part2，见 ADR-202：变化榜条目文案，空榜提示取
    // 本卡的最低次数（不用区间榜单卡的 dailyRangeRankingMinCountShown，
    // 以免两卡参数不同时文案串位）。每项同时给出基准 / 对比两端
    // 错误率与差值（百分点，带符号），只给差值会丢口径。
    function _formatDailyRangeComparisonEntries(entries) {
        if (!entries || entries.length === 0)
            return qsTr("暂无达标字（需两区间均至少 %1 次才进榜）").arg(dailyRangeComparisonMinCountShown)
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            var delta = e.deltaErrorRate >= 0 ? "+" + e.deltaErrorRate : "" + e.deltaErrorRate
            parts.push(e.ch + " " + e.baseErrorRate + "% → " + e.compareErrorRate + "%（" + delta + "百分点，基准 " + e.baseCount + "次 / 对比 " + e.compareCount + "次，基准总耗时 " + e.baseTotalMs + "ms / 对比总耗时 " + e.compareTotalMs + "ms）")
        }
        return parts.join("、")
    }

    // Phase 29-part2，见 ADR-205：逐日轨迹条目文案。无记录天
    // 明示“无记录”，不与 0% 错误率的有记录天混同；有记录天
    // 同时给出击键 / 错误 / 错误率 / 平均耗时五项（Phase 47-part1，
    // 见 ADR-241：行末追加总耗时，series 单日项原值取整 1 位，
    // 不由平均值反推，缺失以 0 兜底），拐点定位靠逐日数值对比，
    // 不靠折线形状。
    function _formatDailyCharHistorySeries(series) {
        if (!series || series.length === 0)
            return qsTr("暂无轨迹（区间内无记录天）")
        var parts = []
        for (var i = 0; i < series.length; i++) {
            var d = series[i]
            if (!d.hasRecord)
                parts.push(d.day + "：无记录")
            else
                parts.push(d.day + "：" + d.charCount + "次，错误 " + d.errorCharCount + "次，错误率 " + d.errorRate + "%，平均 " + d.avgMs + "ms，总耗时 " + (d.totalMs || 0) + "ms")
        }
        return parts.join("\n")
    }

    function _formatDailyExportLedger(entries, fullFingerprint) {
        if (!entries || entries.length === 0)
            return qsTr("暂无守卫导出记录（尚未有记账的守卫导出）")
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            var fp = e.fingerprint ? String(e.fingerprint) : ""
            if (!fullFingerprint)
                fp = fp.substring(0, 12) + "…"
            parts.push(e.start_day + " 至 " + e.end_day + "（共 " + e.row_count
                + " 行，导出于 " + e.exported_at + "，指纹 " + fp + "）")
        }
        return parts.join("\n")
    }

    function _formatDailyImportReceipts(entries, fullFingerprint) {
        if (!entries || entries.length === 0)
            return qsTr("暂无导入回执（尚未成功导入过按日明细）")
        var parts = []
        for (var i = 0; i < entries.length; i++) {
            var e = entries[i]
            var fp = e.fingerprint ? String(e.fingerprint) : ""
            if (!fullFingerprint)
                fp = fp.substring(0, 12) + "…"
            parts.push(qsTr("导入于 %1（共 %2 行，指纹 %3）").arg(e.imported_at).arg(e.row_count).arg(fp))
        }
        return parts.join("\n")
    }

    // Phase 49-part1，见 ADR-245：每行末追加当日总耗时（days 单日项
    // Phase 38 已含 total_ms 原值取整 1 位），既有五项顺序不动；
    // 与单字轨迹文本明细（Phase 47-part1）同款行末追加口径，
    // 只是字段为蛇形 total_ms（趋势 days 项）而非驼峰 totalMs。
    function _formatDailyTrend(days) {
        if (!days || days.length === 0)
            return qsTr("该区间内暂无日记录")
        var parts = []
        for (var i = 0; i < days.length; i++) {
            var d = days[i]
            parts.push(d.day + "：" + d.total_keystrokes + "次击键、"
                + d.total_errors + "错、错误率" + d.error_rate + "%、平均"
                + d.avg_ms + "ms、" + d.distinct_chars + "字、总耗时 "
                + (d.total_ms || 0) + "ms")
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

        RowLayout {
            spacing: 8

            Button {
                objectName: "exportSnapshotFullButton"
                text: qsTr("导出全量快照")
                enabled: !root.snapshotBusy
                onClicked: {
                    if (root.snapshotBusy) return
                    root.snapshotBusy = true
                    Qt.callLater(function() {
                        var dispatched = appBridge ? appBridge.exportCharStatsSnapshot(false) : false
                        if (!dispatched) root.snapshotBusy = false
                    })
                }
            }

            Button {
                objectName: "exportSnapshotDeltaButton"
                text: qsTr("导出增量快照")
                enabled: !root.snapshotBusy
                onClicked: {
                    if (root.snapshotBusy) return
                    root.snapshotBusy = true
                    Qt.callLater(function() {
                        var dispatched = appBridge ? appBridge.exportCharStatsSnapshot(true) : false
                        if (!dispatched) root.snapshotBusy = false
                    })
                }
            }

            // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
            // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
            Item {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20

                BusyIndicator {
                    objectName: "snapshotBusyIndicator"
                    anchors.centerIn: parent
                    width: 16
                    height: 16
                    running: root.snapshotBusy
                    visible: running
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导入快照")
        icon.name: "ic_fluent_arrow_download_20_regular"

        RowLayout {
            spacing: 8

            Button {
                text: qsTr("预览导入")
                enabled: !root.snapshotImportBusy
                onClicked: {
                    if (root.snapshotImportBusy) return
                    root.snapshotImportBusy = true
                    Qt.callLater(function() {
                        var dispatched = appBridge ? appBridge.importCharStatsSnapshot(true) : false
                        if (!dispatched) root.snapshotImportBusy = false
                    })
                }
            }

            Button {
                text: qsTr("导入合并")
                enabled: !root.snapshotImportBusy
                highlighted: true
                onClicked: {
                    if (root.snapshotImportBusy) return
                    root.snapshotImportBusy = true
                    Qt.callLater(function() {
                        var dispatched = appBridge ? appBridge.importCharStatsSnapshot(false) : false
                        if (!dispatched) root.snapshotImportBusy = false
                    })
                }
            }

            // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
            // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
            Item {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20

                BusyIndicator {
                    objectName: "snapshotImportBusyIndicator"
                    anchors.centerIn: parent
                    width: 16
                    height: 16
                    running: root.snapshotImportBusy
                    visible: running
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
                enabled: !root.snapshotRestoreBusy
                onClicked: {
                    if (root.snapshotRestoreBusy) return
                    root.snapshotRestoreBusy = true
                    Qt.callLater(function() {
                        var dispatched = appBridge ? appBridge.restoreCharStatsSnapshot() : false
                        if (!dispatched) root.snapshotRestoreBusy = false
                    })
                }
            }

            // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
            // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
            Item {
                Layout.preferredWidth: 20
                Layout.preferredHeight: 20

                BusyIndicator {
                    objectName: "snapshotRestoreBusyIndicator"
                    anchors.centerIn: parent
                    width: 16
                    height: 16
                    running: root.snapshotRestoreBusy
                    visible: running
                }
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("按日明细传输")
        icon.name: "ic_fluent_arrow_sync_20_regular"
        description: qsTr("导出最近 N 天的单字明细（可跨设备还原单字榜单），或从另一台设备的明细文件加法导入；加法合并不可撤销，导入前请先预览核对")

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("最近天数")
                }

                SpinBox {
                    id: dailyDetailDaysSpinBox
                    objectName: "dailyDetailDaysSpinBox"
                    enabled: !root.dailyDetailBusy
                    from: 1
                    to: 365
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
                    text: qsTr("导出按日明细")
                    enabled: !root.dailyDetailBusy
                    onClicked: {
                        if (root.dailyDetailBusy) return
                        root.dailyDetailBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyDetail(dailyDetailDaysSpinBox.value) : false
                            if (!dispatched) root.dailyDetailBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("守卫导出按日明细")
                    enabled: !root.dailyDetailBusy
                    onClicked: {
                        if (root.dailyDetailBusy) return
                        root.dailyDetailBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyDetailGuarded(dailyDetailDaysSpinBox.value) : false
                            if (!dispatched) root.dailyDetailBusy = false
                        })
                    }
                }

                Button {
                    visible: dailyDetailGuardBlocked
                    text: qsTr("仍要导出（放行重叠）")
                    enabled: !root.dailyDetailBusy
                    onClicked: {
                        if (root.dailyDetailBusy) return
                        root.dailyDetailBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.exportCharStatsDailyDetailGuardedTo(pendingGuardedDailyDetailPath, pendingGuardedDailyDetailDays, true)
                            else root.dailyDetailBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("预览明细导入")
                    enabled: !root.dailyDetailBusy
                    onClicked: {
                        if (root.dailyDetailBusy) return
                        root.dailyDetailBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.previewCharStatsDailyDetailImport() : false
                            if (!dispatched) root.dailyDetailBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyDetailBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyDetailBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: dailyDetailStatusText
                visible: dailyDetailStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("按日明细恢复")
        icon.name: "ic_fluent_arrow_counterclockwise_20_regular"
        description: qsTr("用按日明细文件原子替换其声明区间的日行（区间内文件没有的行会被删除）；先预览区间与行数，确认后才恢复。回执与账本不动，恢复不是撤销导入——恢复后重导同一文件仍会被回执挡住")

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("预览明细恢复")
                    enabled: !root.dailyDetailRestoreBusy
                    onClicked: {
                        if (root.dailyDetailRestoreBusy) return
                        root.dailyDetailRestoreBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.restoreCharStatsDailyDetail() : false
                            if (!dispatched) root.dailyDetailRestoreBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyDetailRestoreBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyDetailRestoreBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: dailyDetailRestoreStatusText
                visible: dailyDetailRestoreStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("按日明细删除")
        icon.name: "ic_fluent_delete_20_regular"
        description: qsTr("原子删除起止日期闭区间内的日行；先预览区间内现有行数与有记录的天，确认后才删除。回执与账本不动，删除不是撤销导入——删后重导同一文件仍会被回执挡住；删前请先用传输卡导出该区间备份，删错后可用恢复卡把备份写回该区间")

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    id: dailyDetailDeleteStartDayTextField
                    objectName: "dailyDetailDeleteStartDayTextField"
                    enabled: !root.dailyDetailDeleteBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    id: dailyDetailDeleteEndDayTextField
                    objectName: "dailyDetailDeleteEndDayTextField"
                    enabled: !root.dailyDetailDeleteBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("预览明细删除")
                    enabled: !root.dailyDetailDeleteBusy
                    onClicked: {
                        if (root.dailyDetailDeleteBusy) return
                        root.dailyDetailDeleteBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.previewCharStatsDailyDetailDelete(dailyDetailDeleteStartDayTextField.text.trim(), dailyDetailDeleteEndDayTextField.text.trim())
                            else root.dailyDetailDeleteBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyDetailDeleteBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyDetailDeleteBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: dailyDetailDeleteStatusText
                visible: dailyDetailDeleteStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("区间汇总")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    id: dailyRangeSummaryStartDayTextField
                    objectName: "dailyRangeSummaryStartDayTextField"
                    enabled: !root.dailyRangeSummaryBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    id: dailyRangeSummaryEndDayTextField
                    objectName: "dailyRangeSummaryEndDayTextField"
                    enabled: !root.dailyRangeSummaryBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看区间汇总")
                    enabled: !root.dailyRangeSummaryBusy
                    onClicked: {
                        if (root.dailyRangeSummaryBusy) return
                        root.dailyRangeSummaryBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.loadCharStatsDailyRangeSummary(dailyRangeSummaryStartDayTextField.text.trim(), dailyRangeSummaryEndDayTextField.text.trim())
                            else root.dailyRangeSummaryBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出区间汇总")
                    enabled: !root.dailyRangeSummaryBusy
                    onClicked: {
                        if (root.dailyRangeSummaryBusy) return
                        root.dailyRangeSummaryBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyRangeSummary(dailyRangeSummaryStartDayTextField.text.trim(), dailyRangeSummaryEndDayTextField.text.trim()) : false
                            if (!dispatched) root.dailyRangeSummaryBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyRangeSummaryBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyRangeSummaryBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: dailyRangeSummaryLoaded
                text: dailyRangeSummaryText
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: dailyRangeSummaryStatusText
                visible: dailyRangeSummaryStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("区间单字榜单")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    id: dailyRangeRankingStartDayTextField
                    objectName: "dailyRangeRankingStartDayTextField"
                    enabled: !root.dailyRangeRankingBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    id: dailyRangeRankingEndDayTextField
                    objectName: "dailyRangeRankingEndDayTextField"
                    enabled: !root.dailyRangeRankingBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }
            }

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    id: dailyRangeRankingTopNSpinBox
                    objectName: "dailyRangeRankingTopNSpinBox"
                    enabled: !root.dailyRangeRankingBusy
                    from: 1
                    to: 50
                    value: 10
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("最低次数")
                }

                SpinBox {
                    id: dailyRangeRankingMinCountSpinBox
                    objectName: "dailyRangeRankingMinCountSpinBox"
                    enabled: !root.dailyRangeRankingBusy
                    from: 1
                    to: 100
                    value: 5
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看区间单字榜单")
                    enabled: !root.dailyRangeRankingBusy
                    onClicked: {
                        if (root.dailyRangeRankingBusy) return
                        root.dailyRangeRankingBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.loadCharStatsDailyRangeRanking(dailyRangeRankingStartDayTextField.text.trim(), dailyRangeRankingEndDayTextField.text.trim(), dailyRangeRankingTopNSpinBox.value, dailyRangeRankingMinCountSpinBox.value)
                            else root.dailyRangeRankingBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出区间单字榜单")
                    enabled: !root.dailyRangeRankingBusy
                    onClicked: {
                        if (root.dailyRangeRankingBusy) return
                        root.dailyRangeRankingBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyRangeRanking(dailyRangeRankingStartDayTextField.text.trim(), dailyRangeRankingEndDayTextField.text.trim(), dailyRangeRankingTopNSpinBox.value, dailyRangeRankingMinCountSpinBox.value) : false
                            if (!dispatched) root.dailyRangeRankingBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyRangeRankingBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyRangeRankingBusy
                        visible: running
                    }
                }
            }
        }
    }

    // 区间榜单展示区（放卡片外，与今日榜单展示区同款全宽布局；
    // Phase 27-part2，见 ADR-199：柱状图在前、文本明细在后，
    // 共享 dailyRangeRankingLoaded 门控与同一 Loaded payload；
    // 三榜量纲不同（% / ms / 次），各一图一轴，不合图、不双轴）。
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        visible: dailyRangeRankingLoaded

        DailyRankingBarChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            rankingEntries: dailyRangeRankingWeakestEntries
            metricField: "errorRate"
            chartTitle: qsTr("最弱（错误率最高）")
        }

        DailyRankingBarChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            rankingEntries: dailyRangeRankingSlowestEntries
            metricField: "avgMs"
            chartTitle: qsTr("最慢（平均耗时最高）")
        }

        DailyRankingBarChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            rankingEntries: dailyRangeRankingMostEntries
            metricField: "charCount"
            chartTitle: qsTr("练得最多")
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyRangeRankingTotalsText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("最弱（错误率最高）：%1").arg(dailyRangeRankingWeakestText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("最慢（平均耗时最高）：%1").arg(dailyRangeRankingSlowestText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("练得最多：%1").arg(dailyRangeRankingMostText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("错误率分桶（零错 / 低 / 中 / 高）：%1").arg(dailyRangeRankingBucketsText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: dailyRangeRankingStatusText
        visible: dailyRangeRankingStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("区间对比")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("基准区间")
                }

                TextField {
                    id: dailyRangeComparisonBaseStartDayTextField
                    objectName: "dailyRangeComparisonBaseStartDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    id: dailyRangeComparisonBaseEndDayTextField
                    objectName: "dailyRangeComparisonBaseEndDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }
            }

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("对比区间")
                }

                TextField {
                    id: dailyRangeComparisonCompareStartDayTextField
                    objectName: "dailyRangeComparisonCompareStartDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    id: dailyRangeComparisonCompareEndDayTextField
                    objectName: "dailyRangeComparisonCompareEndDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }
            }

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    id: dailyRangeComparisonTopNSpinBox
                    objectName: "dailyRangeComparisonTopNSpinBox"
                    enabled: !root.dailyRangeComparisonBusy
                    from: 1
                    to: 50
                    value: 10
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("最低次数")
                }

                SpinBox {
                    id: dailyRangeComparisonMinCountSpinBox
                    objectName: "dailyRangeComparisonMinCountSpinBox"
                    enabled: !root.dailyRangeComparisonBusy
                    from: 1
                    to: 100
                    value: 5
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看区间对比")
                    enabled: !root.dailyRangeComparisonBusy
                    onClicked: {
                        if (root.dailyRangeComparisonBusy) return
                        root.dailyRangeComparisonBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.loadCharStatsDailyRangeComparison(dailyRangeComparisonBaseStartDayTextField.text.trim(), dailyRangeComparisonBaseEndDayTextField.text.trim(), dailyRangeComparisonCompareStartDayTextField.text.trim(), dailyRangeComparisonCompareEndDayTextField.text.trim(), dailyRangeComparisonTopNSpinBox.value, dailyRangeComparisonMinCountSpinBox.value)
                            else root.dailyRangeComparisonBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出区间对比")
                    enabled: !root.dailyRangeComparisonBusy
                    onClicked: {
                        if (root.dailyRangeComparisonBusy) return
                        root.dailyRangeComparisonBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyRangeComparison(dailyRangeComparisonBaseStartDayTextField.text.trim(), dailyRangeComparisonBaseEndDayTextField.text.trim(), dailyRangeComparisonCompareStartDayTextField.text.trim(), dailyRangeComparisonCompareEndDayTextField.text.trim(), dailyRangeComparisonTopNSpinBox.value, dailyRangeComparisonMinCountSpinBox.value) : false
                            if (!dispatched) root.dailyRangeComparisonBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyRangeComparisonBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyRangeComparisonBusy
                        visible: running
                    }
                }
            }
        }
    }

    // 区间对比展示区（放卡片外，与区间榜单展示区同款全宽布局；
    // Phase 28-part2，见 ADR-202：文本明细在前，不画柱状图——
    // 变化榜量纲为带符号百分点差值，与 Phase 10 柱状图的 0 基线
    // 纵轴不兼容，且单柱画不出基准 / 对比两端点。Phase 32-part1，
    // 见 ADR-211：总量差之后、变化榜文本明细之前加发散图，条
    // 本身只画差值方向与大小，两端点由单行文本补齐）。
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        visible: dailyRangeComparisonLoaded

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyRangeComparisonBaseText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyRangeComparisonCompareText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyRangeComparisonDeltaText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        // Phase 32-part1，见 ADR-211：发散图在总量差之后、变化榜
        // 文本明细之前，共享 dailyRangeComparisonLoaded 门控与同一
        // Loaded payload 的两榜列表；高度随行数算出，不固定 212。
        DailyRangeComparisonDeltaChart {
            id: dailyRangeComparisonDeltaChart
            Layout.fillWidth: true
            Layout.leftMargin: 16
            Layout.preferredHeight: dailyRangeComparisonDeltaChart.preferredChartHeight
            improvedEntries: dailyRangeComparisonImprovedEntries
            worsenedEntries: dailyRangeComparisonWorsenedEntries
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("进步最大（错误率下降）：%1").arg(dailyRangeComparisonImprovedText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: qsTr("退步最多（错误率上升）：%1").arg(dailyRangeComparisonWorsenedText)
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: dailyRangeComparisonStatusText
        visible: dailyRangeComparisonStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("单字历史轨迹")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("字")
                }

                TextField {
                    id: dailyCharHistoryCharTextField
                    objectName: "dailyCharHistoryCharTextField"
                    enabled: !root.dailyCharHistoryBusy
                    implicitWidth: 80
                    maximumLength: 1
                    placeholderText: qsTr("单个字")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    id: dailyCharHistoryStartDayTextField
                    objectName: "dailyCharHistoryStartDayTextField"
                    enabled: !root.dailyCharHistoryBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    id: dailyCharHistoryEndDayTextField
                    objectName: "dailyCharHistoryEndDayTextField"
                    enabled: !root.dailyCharHistoryBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看单字轨迹")
                    enabled: !root.dailyCharHistoryBusy
                    onClicked: {
                        if (root.dailyCharHistoryBusy) return
                        root.dailyCharHistoryBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.loadCharStatsDailyCharHistory(dailyCharHistoryCharTextField.text.trim(), dailyCharHistoryStartDayTextField.text.trim(), dailyCharHistoryEndDayTextField.text.trim())
                            else root.dailyCharHistoryBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出单字轨迹")
                    enabled: !root.dailyCharHistoryBusy
                    onClicked: {
                        if (root.dailyCharHistoryBusy) return
                        root.dailyCharHistoryBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyCharHistory(dailyCharHistoryCharTextField.text.trim(), dailyCharHistoryStartDayTextField.text.trim(), dailyCharHistoryEndDayTextField.text.trim()) : false
                            if (!dispatched) root.dailyCharHistoryBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyCharHistoryBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyCharHistoryBusy
                        visible: running
                    }
                }
            }
        }
    }

    // 单字历史轨迹展示区（放卡片外，与区间对比展示区同款全宽
    // 布局；Phase 29-part2，见 ADR-205：逐日文本明细不丢
    // hasRecord 语义；Phase 30-part1，见 ADR-207：错误率折线图
    // 在前、逐日文本明细在后，共享 dailyCharHistoryLoaded 门控；
    // Phase 31-part1，见 ADR-209：错误率图之后、文本明细之前
    // 再加平均耗时图与击键数图，三图同门控、同一 series；
    // Phase 33-part1，见 ADR-213：逐日文本明细之后再加耗时区间图
    // （最快 / 平均 / 最慢三线同轴毫秒），同门控、同一 series——
    // 放在文本明细之后而不是三图之间，是有意的：Phase 31 门禁锁死
    // 的三图顺序（错误率 → 平均耗时 → 击键数 → 文本明细）与计数
    // 原样不动，新图只作同一展示区内的补充，不插队改旧顺序。
    // Phase 36-part1，见 ADR-219：当日总耗时图放在耗时区间图之后，同门
    // 控、同一 series——放在区间图之后而不是六图之间，同样是有意的：
    // 六图相对顺序与区块计数原样不动，新图只作同一展示区内的补充。
    // Phase 34-part1，见 ADR-215：错误字数图放在错误率图之前，同门
    // 控、同一 series——放在三图之前而不是三图之间，同样是有意的：
    // 三图相对顺序与计数原样不动，区间图仍在文本明细之后；先看
    // 绝对错误量、再看错误率，百分比不掩盖量级（Phase 35-part1 起
    // 正确字数图在其之前，错误字数图不再是展示区最前一张，见
    // ADR-217）。
    ColumnLayout {
        Layout.fillWidth: true
        spacing: 4
        visible: dailyCharHistoryLoaded

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyCharHistoryTotalsText
            typography: Typography.Body
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        // Phase 35-part1，见 ADR-217：正确字数图在展示区最前、
        // 错误字数图之前，同一展示区内，共享 dailyCharHistoryLoaded
        // 门控与同一 dailyCharHistorySeries；正确字数（字）单线、
        // 成功色（正确量是“越多越好”，与击键数图同款），断点语义
        // 与错误率图同款，有记录且全错的天画在 0 刻度上；放在最前
        // 而不是三图之间，是有意的：Phase 34 门禁锁死的五图相对
        // 顺序与区块计数原样不动，新图只作同一展示区内的补充，
        // 不插队改旧顺序；先看练对量、再看错误量。
        DailyCharHistoryCorrectCountChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
        }

        // Phase 34-part1，见 ADR-215：错误字数图在错误率图之前、
        // 同一展示区内，共享 dailyCharHistoryLoaded 门控与同一
        // dailyCharHistorySeries；错误字数（字）单线、警示色，
        // 断点语义与错误率图同款，有记录且全对的天画在 0 刻度上。
        DailyCharHistoryErrorCountChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
        }

        DailyCharHistoryChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
        }

        // Phase 31-part1，见 ADR-209：量纲分图在错误率图之后、
        // 逐日文本明细之前，共享 dailyCharHistoryLoaded 门控与
        // 同一 dailyCharHistorySeries；平均耗时与击键数量纲不同，
        // 各一图一轴，不合图、不双轴，占位天同断点语义。
        DailyCharHistoryMetricChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
            metricField: "avgMs"
        }

        DailyCharHistoryMetricChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
            metricField: "charCount"
        }

        Text {
            Layout.fillWidth: true
            Layout.leftMargin: 16
            wrapMode: Text.WordWrap
            text: dailyCharHistorySeriesText
            typography: Typography.Caption
            color: Theme.currentTheme.colors.textSecondaryColor
        }

        // Phase 33-part1，见 ADR-213：耗时区间图在逐日文本明细之后、
        // 同一展示区内，共享 dailyCharHistoryLoaded 门控与同一
        // dailyCharHistorySeries；三线同轴毫秒（最快 / 平均 / 最慢），
        // minMs 为 0 的天最快线断开（该值表示当日无正确击键，不是 0ms）。
        DailyCharHistoryRangeChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
        }

        // Phase 36-part1，见 ADR-219：当日总耗时图在耗时区间图之后、
        // 同一展示区内，共享 dailyCharHistoryLoaded 门控与同一
        // dailyCharHistorySeries；总耗时（ms）单线、主色，断点语义
        // 与错误率图同款。放在区间图之后而不是六图之间，是有意的：
        // Phase 35 门禁锁死的六图相对顺序与区块计数原样不动，新图
        // 只作同一展示区内的补充，不插队改旧顺序；先看单次快慢与
        // 波动，再看当日总投入。
        DailyCharHistoryTotalTimeChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            historySeries: dailyCharHistorySeries
        }
    }

    Text {
        Layout.fillWidth: true
        Layout.leftMargin: 16
        wrapMode: Text.WordWrap
        text: dailyCharHistoryStatusText
        visible: dailyCharHistoryStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导出区间账本")
        icon.name: "ic_fluent_document_text_20_regular"

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看导出区间账本")
                    enabled: !root.dailyExportLedgerBusy
                    onClicked: {
                        if (root.dailyExportLedgerBusy) return
                        root.dailyExportLedgerBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.loadCharStatsDailyExportLedger()
                            else root.dailyExportLedgerBusy = false
                        })
                    }
                }

                Button {
                    text: dailyExportLedgerFullFingerprint ? qsTr("只显示指纹前 12 位") : qsTr("显示完整指纹")
                    onClicked: {
                        dailyExportLedgerFullFingerprint = !dailyExportLedgerFullFingerprint
                    }
                }

                Button {
                    text: qsTr("导出账本")
                    enabled: !root.dailyExportLedgerBusy
                    onClicked: {
                        if (root.dailyExportLedgerBusy) return
                        root.dailyExportLedgerBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyExportLedger() : false
                            if (!dispatched) root.dailyExportLedgerBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyExportLedgerBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyExportLedgerBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: dailyExportLedgerLoaded
                text: _formatDailyExportLedger(dailyExportLedgerEntries, dailyExportLedgerFullFingerprint)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: dailyExportLedgerStatusText
                visible: dailyExportLedgerStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导入回执")
        icon.name: "ic_fluent_document_text_20_regular"

        ColumnLayout {
            spacing: 8

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看导入回执")
                    enabled: !root.dailyImportReceiptsBusy
                    onClicked: {
                        if (root.dailyImportReceiptsBusy) return
                        root.dailyImportReceiptsBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.loadCharStatsDailyImportReceipts()
                            else root.dailyImportReceiptsBusy = false
                        })
                    }
                }

                Button {
                    text: dailyImportReceiptsFullFingerprint ? qsTr("只显示指纹前 12 位") : qsTr("显示完整指纹")
                    onClicked: {
                        dailyImportReceiptsFullFingerprint = !dailyImportReceiptsFullFingerprint
                    }
                }

                Button {
                    text: qsTr("导出回执")
                    enabled: !root.dailyImportReceiptsBusy
                    onClicked: {
                        if (root.dailyImportReceiptsBusy) return
                        root.dailyImportReceiptsBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyImportReceipts() : false
                            if (!dispatched) root.dailyImportReceiptsBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyImportReceiptsBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyImportReceiptsBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: dailyImportReceiptsLoaded
                text: _formatDailyImportReceipts(dailyImportReceiptsEntries, dailyImportReceiptsFullFingerprint)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: dailyImportReceiptsStatusText
                visible: dailyImportReceiptsStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("学习分析报告")
        icon.name: "ic_fluent_document_text_20_regular"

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
                    objectName: "reportTopNSpinBox"
                    enabled: !root.reportBusy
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
                    objectName: "reportMinCountSpinBox"
                    enabled: !root.reportBusy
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
                    enabled: !root.reportBusy
                    highlighted: true
                    onClicked: {
                        if (root.reportBusy) return
                        root.reportBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.buildCharStatsReport(reportTopNSpinBox.value, reportMinCountSpinBox.value)
                            else root.reportBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出报告 JSON")
                    enabled: !root.reportBusy
                    onClicked: {
                        if (root.reportBusy) return
                        root.reportBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsReport(reportTopNSpinBox.value, reportMinCountSpinBox.value) : false
                            if (!dispatched) root.reportBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "reportBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.reportBusy
                        visible: running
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
        visible: reportStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("按日趋势")
        icon.name: "ic_fluent_calendar_20_regular"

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
                    objectName: "dailyTrendDaysSpinBox"
                    enabled: !root.dailyTrendBusy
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

                Text {
                    typography: Typography.Body
                    text: qsTr("截止日期")
                }

                TextField {
                    id: dailyTrendEndDayTextField
                    objectName: "dailyTrendEndDayTextField"
                    enabled: !root.dailyTrendBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD，留空为今天")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看按日趋势")
                    enabled: !root.dailyTrendBusy
                    highlighted: true
                    onClicked: {
                        if (root.dailyTrendBusy) return
                        root.dailyTrendBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.buildCharStatsDailyTrend(dailyTrendDaysSpinBox.value)
                            else root.dailyTrendBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出按日趋势 JSON")
                    enabled: !root.dailyTrendBusy
                    onClicked: {
                        if (root.dailyTrendBusy) return
                        root.dailyTrendBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyTrend(dailyTrendDaysSpinBox.value) : false
                            if (!dispatched) root.dailyTrendBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyTrendBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyTrendBusy
                        visible: running
                    }
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看截止日趋势")
                    enabled: !root.dailyTrendBusy
                    onClicked: {
                        if (root.dailyTrendBusy) return
                        root.dailyTrendBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.buildCharStatsDailyTrend(dailyTrendDaysSpinBox.value, dailyTrendEndDayTextField.text.trim())
                            else root.dailyTrendBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出截止日趋势 JSON")
                    enabled: !root.dailyTrendBusy
                    onClicked: {
                        if (root.dailyTrendBusy) return
                        root.dailyTrendBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyTrend(dailyTrendDaysSpinBox.value, dailyTrendEndDayTextField.text.trim()) : false
                            if (!dispatched) root.dailyTrendBusy = false
                        })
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

        // Phase 37-part1，见 ADR-221：不同字数分图在平均耗时图之后、
        // 逐日文本明细之前，同一展示区内，共享 dailyTrendLoaded
        // 门控与同一 dailyTrendDays 列表；不同字数（字）单线、
        // 成功色（广度是“越多越好”，与击键数图的总量不同、与
        // 错误率图的百分比和平均耗时图的毫秒各一轴），刻度取整、
        // 轴底 5 字、1.15 裕度。放在最后而不是两张质量分图之间，
        // 是有意的：Phase 10 门禁锁死的三图相对顺序原样不动，
        // 新图只作同一展示区内的补充；先看总量与质量，再看广度。
        DailyTrendMetricChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            trendDays: dailyTrendDays
            metricField: "distinct_chars"
        }

        // Phase 38-part1，见 ADR-223：当日总耗时分图在不同字数图之后、
        // 逐日文本明细之前，同一展示区内，共享 dailyTrendLoaded
        // 门控与同一 dailyTrendDays 列表；总耗时（ms）单线、主色
        // （时长量，与平均耗时图同款主色、不同图各一轴），刻度
        // 一位小数、轴底 10ms、1.15 裕度。放在最后而不是平均耗时
        // 图之间，是有意的：Phase 10 / Phase 37 门禁锁死的四图相对
        // 顺序原样不动，新图只作同一展示区内的补充；先看总量、
        // 质量与广度，再看总投入。
        DailyTrendMetricChart {
            Layout.fillWidth: true
            Layout.preferredHeight: 212
            trendDays: dailyTrendDays
            metricField: "total_ms"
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
        visible: dailyTrendStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("今日单字榜单")
        icon.name: "ic_fluent_calendar_20_regular"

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
                    objectName: "dailyRankingTopNSpinBox"
                    enabled: !root.dailyRankingBusy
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
                    objectName: "dailyRankingMinCountSpinBox"
                    enabled: !root.dailyRankingBusy
                    from: 1
                    to: 100
                    value: 5
                }
            }

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("日期")
                }

                TextField {
                    id: dailyRankingDayTextField
                    objectName: "dailyRankingDayTextField"
                    enabled: !root.dailyRankingBusy
                    implicitWidth: 160
                    placeholderText: qsTr("YYYY-MM-DD，留空为今天")
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看今日单字榜单")
                    enabled: !root.dailyRankingBusy
                    highlighted: true
                    onClicked: {
                        if (root.dailyRankingBusy) return
                        root.dailyRankingBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.buildCharStatsDailyRanking("", dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)
                            else root.dailyRankingBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出今日单字榜单 JSON")
                    enabled: !root.dailyRankingBusy
                    onClicked: {
                        if (root.dailyRankingBusy) return
                        root.dailyRankingBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyRanking("", dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value) : false
                            if (!dispatched) root.dailyRankingBusy = false
                        })
                    }
                }

                // ADR-452（R4 第三遍，I15）：进行中转圈——占位固定 20 px，
                // 出现 / 消失不推挤两边按钮（ADR-451 I14 同款）。
                Item {
                    Layout.preferredWidth: 20
                    Layout.preferredHeight: 20

                    BusyIndicator {
                        objectName: "dailyRankingBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyRankingBusy
                        visible: running
                    }
                }
            }

            RowLayout {
                spacing: 8

                Button {
                    text: qsTr("查看指定日单字榜单")
                    enabled: !root.dailyRankingBusy
                    onClicked: {
                        if (root.dailyRankingBusy) return
                        root.dailyRankingBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.buildCharStatsDailyRanking(dailyRankingDayTextField.text.trim(), dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value)
                            else root.dailyRankingBusy = false
                        })
                    }
                }

                Button {
                    text: qsTr("导出指定日单字榜单 JSON")
                    enabled: !root.dailyRankingBusy
                    onClicked: {
                        if (root.dailyRankingBusy) return
                        root.dailyRankingBusy = true
                        Qt.callLater(function() {
                            var dispatched = appBridge ? appBridge.exportCharStatsDailyRanking(dailyRankingDayTextField.text.trim(), dailyRankingTopNSpinBox.value, dailyRankingMinCountSpinBox.value) : false
                            if (!dispatched) root.dailyRankingBusy = false
                        })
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
        visible: dailyRankingStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    Dialog {
        id: restoreConfirmDialog
        title: qsTr("确认恢复字符统计？")
        modal: true
        // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
        // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
        focus: true
        // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
        // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
        // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
        closePolicy: QQC.Popup.CloseOnEscape
        width: 420

        contentItem: ColumnLayout {
            // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
            // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
            // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
            Keys.onEscapePressed: function(event) { restoreConfirmDialog.close(); event.accepted = true }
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
                    enabled: !root.snapshotRestoreBusy
                    onClicked: {
                        if (root.snapshotRestoreBusy) return
                        root.snapshotRestoreBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.restoreCharStatsSnapshotFrom(pendingRestorePath, pendingRestorePath + ".before-restore.json")
                            else root.snapshotRestoreBusy = false
                        })
                        restoreConfirmDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: dailyDetailConfirmDialog
        title: qsTr("确认导入按日明细？")
        modal: true
        // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
        // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
        focus: true
        // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
        // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
        // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
        closePolicy: QQC.Popup.CloseOnEscape
        width: 420

        contentItem: ColumnLayout {
            // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
            // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
            // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
            Keys.onEscapePressed: function(event) { dailyDetailConfirmDialog.close(); event.accepted = true }
            spacing: 12

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("导入会把该文件的单字明细按加法合并进本机日表：共 %1 行，新增 %2 行，已存在行变化 %3 行。加法合并无法撤销，导错文件无法靠“再导一次”撤销；导错后的补救是先导出本机明细作备份，再用“按日明细恢复”卡把区间写回备份值。")
                    .arg(pendingDailyDetailImported)
                    .arg(pendingDailyDetailNew)
                    .arg(pendingDailyDetailChanged)
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: pendingDailyDetailChangedRowsText !== ""
                text: qsTr("将变化的行：%1").arg(pendingDailyDetailChangedRowsText)
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                visible: pendingDailyDetailOverlapText !== ""
                text: pendingDailyDetailOverlapText
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            RowLayout {
                spacing: 8
                Layout.alignment: Qt.AlignRight

                Button {
                    text: qsTr("取消")
                    onClicked: dailyDetailConfirmDialog.close()
                }

                Button {
                    text: qsTr("确认导入")
                    enabled: !root.dailyDetailBusy
                    highlighted: true
                    onClicked: {
                        if (root.dailyDetailBusy) return
                        root.dailyDetailBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.importCharStatsDailyDetailImportFrom(pendingDailyDetailPath)
                            else root.dailyDetailBusy = false
                        })
                        dailyDetailConfirmDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: dailyDetailRestoreConfirmDialog
        title: qsTr("确认恢复按日明细？")
        modal: true
        // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
        // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
        focus: true
        // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
        // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
        // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
        closePolicy: QQC.Popup.CloseOnEscape
        width: 420

        contentItem: ColumnLayout {
            // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
            // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
            // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
            Keys.onEscapePressed: function(event) { dailyDetailRestoreConfirmDialog.close(); event.accepted = true }
            spacing: 12

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("恢复会用该文件原子替换 %1 至 %2 的日行：文件共 %3 行，本机该区间现有 %4 行（文件里没有的行会被删除）。回执与账本不动，恢复不是撤销导入。")
                    .arg(pendingDailyDetailRestoreStartDay)
                    .arg(pendingDailyDetailRestoreEndDay)
                    .arg(pendingDailyDetailRestoreIncoming)
                    .arg(pendingDailyDetailRestoreExisting)
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            RowLayout {
                spacing: 8
                Layout.alignment: Qt.AlignRight

                Button {
                    text: qsTr("取消")
                    onClicked: dailyDetailRestoreConfirmDialog.close()
                }

                Button {
                    text: qsTr("确认恢复")
                    enabled: !root.dailyDetailRestoreBusy
                    highlighted: true
                    onClicked: {
                        if (root.dailyDetailRestoreBusy) return
                        root.dailyDetailRestoreBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.restoreCharStatsDailyDetailFrom(pendingDailyDetailRestorePath)
                            else root.dailyDetailRestoreBusy = false
                        })
                        dailyDetailRestoreConfirmDialog.close()
                    }
                }
            }
        }
    }

    Dialog {
        id: dailyDetailDeleteConfirmDialog
        title: qsTr("确认删除按日明细？")
        modal: true
        // HCI H9（ADR-433）：打开即获焦点——键盘用户不用先点框内控件
        // 就能 Tab 进对话框、Esc 关对话框（见下 closePolicy；ADR-448 补三件套）。
        focus: true
        // HCI H9（ADR-433）：RinUI Dialog 默认 closePolicy 是 NoAutoClose，
        // Esc 不关窗；Dialog 是 Popup 不是 Item，不能直接挂 Keys；
        // Esc 只靠 closePolicy + 内容根的 Keys 兜底。
        closePolicy: QQC.Popup.CloseOnEscape
        width: 420

        contentItem: ColumnLayout {
            // ADR-448（R4 第三遍，I1）：Esc 关窗兜底——closePolicy 只在
            // 对话框本身获焦时生效；框内控件获焦时按 Esc，事件经冒泡到达
            // 内容根（Item，可挂 Keys），在这里关窗（H9 同款）。
            Keys.onEscapePressed: function(event) { dailyDetailDeleteConfirmDialog.close(); event.accepted = true }
            spacing: 12

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                text: qsTr("删除会删掉 %1 至 %2 的日行：本机该区间现有 %3 行（有记录的天：%4）。回执与账本不动，删除不是撤销导入；删后重导同一文件仍会被回执挡住。删错只能靠事先导出的备份经恢复卡写回——确认已备份后再删除。")
                    .arg(pendingDailyDetailDeleteStartDay)
                    .arg(pendingDailyDetailDeleteEndDay)
                    .arg(pendingDailyDetailDeleteExisting)
                    .arg(pendingDailyDetailDeleteDaysText)
                typography: Typography.Body
                color: Theme.currentTheme.colors.textSecondaryColor
            }

            RowLayout {
                spacing: 8
                Layout.alignment: Qt.AlignRight

                Button {
                    text: qsTr("取消")
                    onClicked: dailyDetailDeleteConfirmDialog.close()
                }

                Button {
                    text: qsTr("确认删除")
                    enabled: !root.dailyDetailDeleteBusy
                    highlighted: true
                    onClicked: {
                        if (root.dailyDetailDeleteBusy) return
                        root.dailyDetailDeleteBusy = true
                        Qt.callLater(function() {
                            if (appBridge) appBridge.deleteCharStatsDailyDetailFrom(pendingDailyDetailDeleteStartDay, pendingDailyDetailDeleteEndDay)
                            else root.dailyDetailDeleteBusy = false
                        })
                        dailyDetailDeleteConfirmDialog.close()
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
        visible: statusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    Connections {
        target: appBridge
        function onCharStatsSyncExported(data) {
            root.snapshotBusy = false
            statusText = qsTr("导出成功：%1快照，%2 字 → %3")
                .arg(data.kind === "delta" ? qsTr("增量") : qsTr("全量"))
                .arg(data.entries)
                .arg(data.path)
        }
        function onCharStatsSyncImported(data) {
            root.snapshotImportBusy = false
            var prefix = data.dry_run ? qsTr("预览（未写盘）：") : qsTr("导入成功：")
            statusText = prefix + qsTr("共 %1 字，新增 %2 字，变化 %3 字")
                .arg(data.imported)
                .arg(data.new)
                .arg(data.changed)
        }
        function onCharStatsSyncExportFailed(message) {
            root.snapshotBusy = false
            statusText = qsTr("同步失败：%1").arg(message)
        }
        function onCharStatsSyncImportFailed(message) {
            root.snapshotImportBusy = false
            statusText = qsTr("同步失败：%1").arg(message)
        }
        function onCharStatsSyncRestoreFailed(message) {
            root.snapshotRestoreBusy = false
            statusText = qsTr("同步失败：%1").arg(message)
        }
        function onCharStatsSyncRestorePreviewed(data) {
            root.snapshotRestoreBusy = false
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
            root.snapshotRestoreBusy = false
            statusText = qsTr("恢复成功：共 %1 字，删除 %2 字，恢复前备份 → %3")
                .arg(data.restored)
                .arg(data.deleted)
                .arg(data.backup_path)
        }
        function onCharStatsReportLoaded(data) {
            root.reportBusy = false
            reportMinCountShown = reportMinCountSpinBox.value
            var totals = data.totals || {}
            reportTotalsText = qsTr("共 %1 字，%2 次击键，%3 次错误，错误率 %4%，平均耗时 %5ms，总耗时 %6ms")
                .arg(totals.distinct_chars || 0)
                .arg(totals.total_keystrokes || 0)
                .arg(totals.total_errors || 0)
                .arg(totals.error_rate || 0)
                .arg(totals.avg_ms || 0)
                .arg(totals.total_ms || 0)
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
            root.reportBusy = false
            reportLoaded = false
            reportStatusText = qsTr("报告生成失败：%1").arg(message)
        }
        function onCharStatsReportExported(data) {
            root.reportBusy = false
            reportStatusText = qsTr("报告已导出：%1（榜单 %2 条，最低 %3 次）")
                .arg(data.path)
                .arg(data.top_n)
                .arg(data.min_count)
        }
        function onCharStatsReportExportFailed(message) {
            root.reportBusy = false
            reportStatusText = qsTr("报告导出失败：%1").arg(message)
        }
        function onCharStatsDailyTrendLoaded(data) {
            root.dailyTrendBusy = false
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
            root.dailyTrendBusy = false
            dailyTrendLoaded = false
            dailyTrendDays = []
            dailyTrendStatusText = qsTr("按日趋势生成失败：%1").arg(message)
        }
        function onCharStatsDailyTrendExported(data) {
            root.dailyTrendBusy = false
            dailyTrendStatusText = qsTr("按日趋势已导出：%1（%2 至 %3，共 %4 天有记录）")
                .arg(data.path)
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.day_count)
        }
        function onCharStatsDailyTrendExportFailed(message) {
            root.dailyTrendBusy = false
            dailyTrendStatusText = qsTr("按日趋势导出失败：%1").arg(message)
        }
        function onCharStatsDailyRankingLoaded(data) {
            root.dailyRankingBusy = false
            dailyRankingMinCountShown = dailyRankingMinCountSpinBox.value
            var totals = data.totals || {}
            dailyRankingTotalsText = qsTr("%1：共 %2 字，%3 次击键，%4 次错误，错误率 %5%，平均耗时 %6ms，总耗时 %7ms")
                .arg(data.day || "")
                .arg(totals.distinct_chars || 0)
                .arg(totals.total_keystrokes || 0)
                .arg(totals.total_errors || 0)
                .arg(totals.error_rate || 0)
                .arg(totals.avg_ms || 0)
                .arg(totals.total_ms || 0)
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
            root.dailyRankingBusy = false
            dailyRankingLoaded = false
            dailyRankingWeakestEntries = []
            dailyRankingSlowestEntries = []
            dailyRankingMostEntries = []
            dailyRankingStatusText = qsTr("今日单字榜单生成失败：%1").arg(message)
        }
        function onCharStatsDailyRankingExported(data) {
            root.dailyRankingBusy = false
            dailyRankingStatusText = qsTr("今日单字榜单已导出：%1（%2，榜单 %3 条，最低 %4 次）")
                .arg(data.path)
                .arg(data.day)
                .arg(data.top_n)
                .arg(data.min_count)
        }
        function onCharStatsDailyRankingExportFailed(message) {
            root.dailyRankingBusy = false
            dailyRankingStatusText = qsTr("今日单字榜单导出失败：%1").arg(message)
        }
        function onCharStatsDailyDetailExported(data) {
            root.dailyDetailBusy = false
            dailyDetailDaysShown = dailyDetailDaysSpinBox.value
            dailyDetailStatusText = qsTr("按日明细已导出：%1（%2 至 %3，共 %4 行）")
                .arg(data.path)
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.entry_count)
        }
        function onCharStatsDailyDetailExportFailed(message) {
            root.dailyDetailBusy = false
            dailyDetailStatusText = qsTr("按日明细导出失败：%1").arg(message)
        }
        function onCharStatsDailyDetailGuardedExported(data) {
            root.dailyDetailBusy = false
            dailyDetailGuardBlocked = false
            pendingGuardedDailyDetailPath = ""
            dailyDetailDaysShown = dailyDetailDaysSpinBox.value
            if (data.recorded) {
                dailyDetailStatusText = qsTr("守卫导出已记账：%1（%2 至 %3，共 %4 行）")
                    .arg(data.path)
                    .arg(data.start_day)
                    .arg(data.end_day)
                    .arg(data.entry_count)
            } else if (!data.ledger_supported) {
                dailyDetailStatusText = qsTr("守卫导出成功（本机无账本能力，未记账）：%1（%2 至 %3，共 %4 行）")
                    .arg(data.path)
                    .arg(data.start_day)
                    .arg(data.end_day)
                    .arg(data.entry_count)
            } else if (data.entry_count === 0) {
                dailyDetailStatusText = qsTr("守卫导出成功（空区间，未记账）：%1（%2 至 %3，共 %4 行）")
                    .arg(data.path)
                    .arg(data.start_day)
                    .arg(data.end_day)
                    .arg(data.entry_count)
            } else {
                dailyDetailStatusText = qsTr("守卫导出成功（该区间已在账本中，不重复记账）：%1（%2 至 %3，共 %4 行）")
                    .arg(data.path)
                    .arg(data.start_day)
                    .arg(data.end_day)
                    .arg(data.entry_count)
            }
        }
        function onCharStatsDailyDetailGuardBlocked(data) {
            root.dailyDetailBusy = false
            dailyDetailGuardBlocked = true
            pendingGuardedDailyDetailPath = data.path
            pendingGuardedDailyDetailDays = data.days
            var rows = data.overlapping
            var text = ""
            if (rows && rows.length > 0) {
                var parts = []
                for (var i = 0; i < rows.length; i++)
                    parts.push(qsTr("%1 至 %2（共 %3 行）").arg(rows[i].start_day).arg(rows[i].end_day).arg(rows[i].row_count))
                text = parts.join("、")
            }
            dailyDetailStatusText = qsTr("守卫导出已拒绝写盘：区间与已导出区间重叠（%1），对方导入会重复加法；确认补导请点“仍要导出”放行").arg(text)
        }
        function onCharStatsDailyDetailGuardedExportFailed(message) {
            root.dailyDetailBusy = false
            dailyDetailGuardBlocked = false
            pendingGuardedDailyDetailPath = ""
            dailyDetailStatusText = qsTr("守卫导出失败：%1").arg(message)
        }
        function onCharStatsDailyExportLedgerLoaded(data) {
            root.dailyExportLedgerBusy = false
            if (!data.ledger_supported) {
                dailyExportLedgerLoaded = false
                dailyExportLedgerEntries = []
                dailyExportLedgerStatusText = qsTr("本机无账本能力（旧库或无日仓），账本列表不可用；这不等于“无重叠导出”")
                return
            }
            dailyExportLedgerLoaded = true
            dailyExportLedgerEntries = data.entries
            if (!data.entries || data.entries.length === 0)
                dailyExportLedgerStatusText = qsTr("暂无守卫导出记录（尚未有记账的守卫导出）")
            else
                dailyExportLedgerStatusText = qsTr("导出区间账本已加载：共 %1 条").arg(data.entries.length)
        }
        function onCharStatsDailyExportLedgerFailed(message) {
            root.dailyExportLedgerBusy = false
            dailyExportLedgerLoaded = false
            dailyExportLedgerEntries = []
            dailyExportLedgerStatusText = qsTr("导出区间账本查看失败：%1").arg(message)
        }
        function onCharStatsDailyExportLedgerExported(data) {
            root.dailyExportLedgerBusy = false
            if (!data.ledger_supported)
                dailyExportLedgerStatusText = qsTr("导出区间账本已导出（本机无账本能力，文件为空账本视图）：%1").arg(data.path)
            else
                dailyExportLedgerStatusText = qsTr("导出区间账本已导出：%1（共 %2 条，含完整指纹）").arg(data.path).arg(data.entry_count)
        }
        function onCharStatsDailyExportLedgerExportFailed(message) {
            root.dailyExportLedgerBusy = false
            dailyExportLedgerStatusText = qsTr("导出区间账本导出失败：%1").arg(message)
        }
        function onCharStatsDailyImportReceiptsLoaded(data) {
            root.dailyImportReceiptsBusy = false
            if (!data.receipt_supported) {
                dailyImportReceiptsLoaded = false
                dailyImportReceiptsEntries = []
                dailyImportReceiptsStatusText = qsTr("本机无回执能力（旧库或无日仓），回执列表不可用；这不等于“未导入过”")
                return
            }
            dailyImportReceiptsLoaded = true
            dailyImportReceiptsEntries = data.entries
            if (!data.entries || data.entries.length === 0)
                dailyImportReceiptsStatusText = qsTr("暂无导入回执（尚未成功导入过按日明细）")
            else
                dailyImportReceiptsStatusText = qsTr("导入回执已加载：共 %1 条").arg(data.entries.length)
        }
        function onCharStatsDailyImportReceiptsFailed(message) {
            root.dailyImportReceiptsBusy = false
            dailyImportReceiptsLoaded = false
            dailyImportReceiptsEntries = []
            dailyImportReceiptsStatusText = qsTr("导入回执查看失败：%1").arg(message)
        }
        function onCharStatsDailyImportReceiptsExported(data) {
            root.dailyImportReceiptsBusy = false
            if (!data.receipt_supported)
                dailyImportReceiptsStatusText = qsTr("导入回执已导出（本机无回执能力，文件为空回执视图）：%1").arg(data.path)
            else
                dailyImportReceiptsStatusText = qsTr("导入回执已导出：%1（共 %2 条，含完整指纹）").arg(data.path).arg(data.entry_count)
        }
        function onCharStatsDailyImportReceiptsExportFailed(message) {
            root.dailyImportReceiptsBusy = false
            dailyImportReceiptsStatusText = qsTr("导入回执导出失败：%1").arg(message)
        }
        function onCharStatsDailyDetailImportPreviewed(data) {
            root.dailyDetailBusy = false
            if (data.already_imported) {
                dailyDetailStatusText = qsTr("该文件已导入过，真实导入将是 no-op，未重复合并")
                pendingDailyDetailOverlapText = ""
                return
            }
            pendingDailyDetailPath = data.path
            pendingDailyDetailImported = data.imported
            pendingDailyDetailNew = data.new
            pendingDailyDetailChanged = data.changed
            var rows = data.changed_rows
            if (!rows || rows.length === 0) {
                pendingDailyDetailChangedRowsText = qsTr("无")
            } else {
                pendingDailyDetailChangedRowsText = rows.slice(0, 20).join("、")
                if (rows.length > 20)
                    pendingDailyDetailChangedRowsText += qsTr(" 等 %1 行").arg(rows.length)
            }
            // Phase 23-part1，见 ADR-188：重叠预警只提示、不拦截——
            // 重叠天可能是另一台设备的正常数据，也可能是同一设备的
            // 重复导出，回执不记设备来源故无法区分，由用户确认。
            var overlap = data.overlap_days
            if (!overlap || overlap.length === 0) {
                pendingDailyDetailOverlapText = ""
            } else {
                var shown = overlap.slice(0, 20).join("、")
                if (overlap.length > 20)
                    shown += qsTr(" 等 %1 天").arg(overlap.length)
                pendingDailyDetailOverlapText = qsTr("注意：其中 %1 天此前已导入过其他按日明细文件（%2），加法合并会把这些天的计数再次累加；请确认这不是同一设备的重复导出，确认无误再导入。").arg(overlap.length).arg(shown)
            }
            dailyDetailConfirmDialog.open()
        }
        function onCharStatsDailyDetailImported(data) {
            root.dailyDetailBusy = false
            if (data.already_imported) {
                dailyDetailStatusText = qsTr("该文件已导入过，未重复合并")
            } else {
                dailyDetailStatusText = qsTr("按日明细导入成功：共 %1 行，新增 %2 行，变化 %3 行")
                    .arg(data.imported)
                    .arg(data.new)
                    .arg(data.changed)
            }
        }
        function onCharStatsDailyDetailFailed(message) {
            root.dailyDetailBusy = false
            dailyDetailStatusText = qsTr("按日明细导入失败：%1").arg(message)
        }
        function onCharStatsDailyDetailRestorePreviewed(data) {
            root.dailyDetailRestoreBusy = false
            if (!data.daily_repository) {
                dailyDetailRestoreStatusText = qsTr("按日明细恢复不可用：本机无日仓，无法恢复区间日行")
                return
            }
            pendingDailyDetailRestorePath = data.path
            pendingDailyDetailRestoreStartDay = data.start_day
            pendingDailyDetailRestoreEndDay = data.end_day
            pendingDailyDetailRestoreIncoming = data.incoming
            pendingDailyDetailRestoreExisting = data.existing
            dailyDetailRestoreConfirmDialog.open()
        }
        function onCharStatsDailyDetailRestored(data) {
            root.dailyDetailRestoreBusy = false
            dailyDetailRestoreStatusText = qsTr("按日明细恢复成功：%1 至 %2 已写回 %3 行（回执与账本未动）")
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.restored)
        }
        function onCharStatsDailyDetailRestoreFailed(message) {
            root.dailyDetailRestoreBusy = false
            dailyDetailRestoreStatusText = qsTr("按日明细恢复失败：%1").arg(message)
        }
        function onCharStatsDailyDetailDeletePreviewed(data) {
            root.dailyDetailDeleteBusy = false
            if (!data.daily_repository) {
                dailyDetailDeleteStatusText = qsTr("按日明细删除不可用：本机无日仓，无法删除区间日行")
                return
            }
            pendingDailyDetailDeleteStartDay = data.start_day
            pendingDailyDetailDeleteEndDay = data.end_day
            pendingDailyDetailDeleteExisting = data.existing_rows
            var days = data.days_with_rows
            if (!days || days.length === 0) {
                pendingDailyDetailDeleteDaysText = qsTr("无")
            } else {
                pendingDailyDetailDeleteDaysText = days.slice(0, 20).join("、")
                if (days.length > 20)
                    pendingDailyDetailDeleteDaysText += qsTr(" 等 %1 天").arg(days.length)
            }
            dailyDetailDeleteConfirmDialog.open()
        }
        function onCharStatsDailyDetailDeleted(data) {
            root.dailyDetailDeleteBusy = false
            dailyDetailDeleteStatusText = qsTr("按日明细删除成功：%1 至 %2 已删除 %3 行（回执与账本未动，删后重导仍会被回执挡住）")
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.deleted)
        }
        function onCharStatsDailyDetailDeleteFailed(message) {
            root.dailyDetailDeleteBusy = false
            dailyDetailDeleteStatusText = qsTr("按日明细删除失败：%1").arg(message)
        }
        function onCharStatsDailyRangeSummaryLoaded(data) {
            root.dailyRangeSummaryBusy = false
            dailyRangeSummaryLoaded = true
            dailyRangeSummaryText = qsTr("%1 至 %2：共 %3 天，有记录 %4 天，无记录 %5 天，去重 %6 字，击键 %7 次，错误 %8 次，错误率 %9%，平均耗时 %10ms，总耗时 %11ms")
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.days_in_range)
                .arg(data.days_with_records)
                .arg(data.days_without_records)
                .arg(data.distinct_chars)
                .arg(data.total_keystrokes)
                .arg(data.total_errors)
                .arg(data.error_rate)
                .arg(data.avg_ms)
                .arg(data.total_ms)
            dailyRangeSummaryStatusText = qsTr("区间汇总已更新（只读聚合，不写库、不记账、不记回执）")
        }
        function onCharStatsDailyRangeSummaryFailed(message) {
            root.dailyRangeSummaryBusy = false
            dailyRangeSummaryLoaded = false
            dailyRangeSummaryText = ""
            dailyRangeSummaryStatusText = qsTr("区间汇总失败：%1").arg(message)
        }
        function onCharStatsDailyRangeSummaryExported(data) {
            root.dailyRangeSummaryBusy = false
            dailyRangeSummaryStatusText = qsTr("区间汇总已导出：%1（%2 至 %3，只读聚合，不写库、不记账、不记回执）").arg(data.path).arg(data.start_day).arg(data.end_day)
        }
        function onCharStatsDailyRangeSummaryExportFailed(message) {
            root.dailyRangeSummaryBusy = false
            dailyRangeSummaryStatusText = qsTr("区间汇总导出失败：%1").arg(message)
        }
        function onCharStatsDailyRangeRankingLoaded(data) {
            root.dailyRangeRankingBusy = false
            dailyRangeRankingMinCountShown = dailyRangeRankingMinCountSpinBox.value
            var totals = data.totals || {}
            dailyRangeRankingTotalsText = qsTr("%1 至 %2：共 %3 字，%4 次击键，%5 次错误，错误率 %6%，平均耗时 %7ms（有记录 %8 天），总耗时 %9ms")
                .arg(data.start_day || "")
                .arg(data.end_day || "")
                .arg(totals.distinct_chars || 0)
                .arg(totals.total_keystrokes || 0)
                .arg(totals.total_errors || 0)
                .arg(totals.error_rate || 0)
                .arg(totals.avg_ms || 0)
                .arg(data.days_with_records || 0)
                .arg(totals.total_ms || 0)
            dailyRangeRankingWeakestEntries = data.weakest_by_error_rate || []
            dailyRangeRankingSlowestEntries = data.slowest_by_avg_ms || []
            dailyRangeRankingMostEntries = data.most_practiced || []
            dailyRangeRankingWeakestText = _formatDailyRangeRankingEntries(data.weakest_by_error_rate, "error")
            dailyRangeRankingSlowestText = _formatDailyRangeRankingEntries(data.slowest_by_avg_ms, "slow")
            dailyRangeRankingMostText = _formatDailyRangeRankingEntries(data.most_practiced, "count")
            var buckets = data.error_rate_buckets || {}
            dailyRangeRankingBucketsText = (buckets.zero || 0) + " / " + (buckets.low || 0)
                + " / " + (buckets.medium || 0) + " / " + (buckets.high || 0)
            dailyRangeRankingLoaded = true
            dailyRangeRankingStatusText = qsTr("区间单字榜单已生成（只读，未改库）")
        }
        function onCharStatsDailyRangeRankingFailed(message) {
            root.dailyRangeRankingBusy = false
            dailyRangeRankingLoaded = false
            dailyRangeRankingWeakestEntries = []
            dailyRangeRankingSlowestEntries = []
            dailyRangeRankingMostEntries = []
            dailyRangeRankingStatusText = qsTr("区间单字榜单生成失败：%1").arg(message)
        }
        function onCharStatsDailyRangeRankingExported(data) {
            root.dailyRangeRankingBusy = false
            dailyRangeRankingStatusText = qsTr("区间单字榜单已导出：%1（%2 至 %3，榜单 %4 条，最低 %5 次）")
                .arg(data.path)
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.top_n)
                .arg(data.min_count)
        }
        function onCharStatsDailyRangeRankingExportFailed(message) {
            root.dailyRangeRankingBusy = false
            dailyRangeRankingStatusText = qsTr("区间单字榜单导出失败：%1").arg(message)
        }
        function onCharStatsDailyRangeComparisonLoaded(data) {
            root.dailyRangeComparisonBusy = false
            dailyRangeComparisonMinCountShown = dailyRangeComparisonMinCountSpinBox.value
            var base = data.base || {}
            var compare = data.compare || {}
            var delta = data.totals_delta || {}
            dailyRangeComparisonBaseText = qsTr("基准 %1 至 %2：共 %3 天，有记录 %4 天，去重 %5 字，击键 %6 次，错误 %7 次，错误率 %8%，平均耗时 %9ms，总耗时 %10ms")
                .arg(base.start_day || "")
                .arg(base.end_day || "")
                .arg(base.days_in_range || 0)
                .arg(base.days_with_records || 0)
                .arg(base.distinct_chars || 0)
                .arg(base.total_keystrokes || 0)
                .arg(base.total_errors || 0)
                .arg(base.error_rate || 0)
                .arg(base.avg_ms || 0)
                .arg(base.total_ms || 0)
            dailyRangeComparisonCompareText = qsTr("对比 %1 至 %2：共 %3 天，有记录 %4 天，去重 %5 字，击键 %6 次，错误 %7 次，错误率 %8%，平均耗时 %9ms，总耗时 %10ms")
                .arg(compare.start_day || "")
                .arg(compare.end_day || "")
                .arg(compare.days_in_range || 0)
                .arg(compare.days_with_records || 0)
                .arg(compare.distinct_chars || 0)
                .arg(compare.total_keystrokes || 0)
                .arg(compare.total_errors || 0)
                .arg(compare.error_rate || 0)
                .arg(compare.avg_ms || 0)
                .arg(compare.total_ms || 0)
            var deltaKeys = (delta.total_keystrokes || 0) >= 0 ? "+" + (delta.total_keystrokes || 0) : "" + (delta.total_keystrokes || 0)
            var deltaErrors = (delta.total_errors || 0) >= 0 ? "+" + (delta.total_errors || 0) : "" + (delta.total_errors || 0)
            var deltaChars = (delta.distinct_chars || 0) >= 0 ? "+" + (delta.distinct_chars || 0) : "" + (delta.distinct_chars || 0)
            var deltaRate = (delta.error_rate_pp || 0) >= 0 ? "+" + (delta.error_rate_pp || 0) : "" + (delta.error_rate_pp || 0)
            var deltaAvg = (delta.avg_ms || 0) >= 0 ? "+" + (delta.avg_ms || 0) : "" + (delta.avg_ms || 0)
            var deltaTotal = (delta.total_ms || 0) >= 0 ? "+" + (delta.total_ms || 0) : "" + (delta.total_ms || 0)
            dailyRangeComparisonDeltaText = qsTr("总量差（对比 − 基准）：去重 %1 字，击键 %2 次，错误 %3 次，错误率 %4 百分点，平均耗时 %5ms，总耗时 %6ms")
                .arg(deltaChars)
                .arg(deltaKeys)
                .arg(deltaErrors)
                .arg(deltaRate)
                .arg(deltaAvg)
                .arg(deltaTotal)
            dailyRangeComparisonImprovedText = _formatDailyRangeComparisonEntries(data.most_improved)
            dailyRangeComparisonWorsenedText = _formatDailyRangeComparisonEntries(data.most_worsened)
            dailyRangeComparisonImprovedEntries = data.most_improved || []
            dailyRangeComparisonWorsenedEntries = data.most_worsened || []
            dailyRangeComparisonLoaded = true
            dailyRangeComparisonStatusText = qsTr("区间对比已生成（只读，未改库）")
        }
        function onCharStatsDailyRangeComparisonFailed(message) {
            root.dailyRangeComparisonBusy = false
            dailyRangeComparisonLoaded = false
            dailyRangeComparisonBaseText = ""
            dailyRangeComparisonCompareText = ""
            dailyRangeComparisonDeltaText = ""
            dailyRangeComparisonImprovedText = ""
            dailyRangeComparisonWorsenedText = ""
            dailyRangeComparisonImprovedEntries = []
            dailyRangeComparisonWorsenedEntries = []
            dailyRangeComparisonStatusText = qsTr("区间对比失败：%1").arg(message)
        }
        function onCharStatsDailyRangeComparisonExported(data) {
            root.dailyRangeComparisonBusy = false
            dailyRangeComparisonStatusText = qsTr("区间对比已导出：%1（基准 %2 至 %3，对比 %4 至 %5，榜单 %6 条，最低 %7 次）")
                .arg(data.path)
                .arg(data.base_start_day)
                .arg(data.base_end_day)
                .arg(data.compare_start_day)
                .arg(data.compare_end_day)
                .arg(data.top_n)
                .arg(data.min_count)
        }
        function onCharStatsDailyRangeComparisonExportFailed(message) {
            root.dailyRangeComparisonBusy = false
            dailyRangeComparisonStatusText = qsTr("区间对比导出失败：%1").arg(message)
        }
        function onCharStatsDailyCharHistoryLoaded(data) {
            root.dailyCharHistoryBusy = false
            var totals = data.totals || {}
            dailyCharHistoryTotalsText = qsTr("“%1” %2 至 %3：共 %4 天，有记录 %5 天，无记录 %6 天，首记 %7，末记 %8，击键 %9 次，错误 %10 次，错误率 %11%，平均耗时 %12ms，总耗时 %13ms")
                .arg(data.char || "")
                .arg(data.start_day || "")
                .arg(data.end_day || "")
                .arg(data.days_in_range || 0)
                .arg(data.days_with_records || 0)
                .arg(data.days_without_records || 0)
                .arg(data.first_record_day || qsTr("无"))
                .arg(data.last_record_day || qsTr("无"))
                .arg(totals.total_keystrokes || 0)
                .arg(totals.total_errors || 0)
                .arg(totals.error_rate || 0)
                .arg(totals.avg_ms || 0)
                .arg(totals.total_ms || 0)
            dailyCharHistorySeriesText = _formatDailyCharHistorySeries(data.series)
            dailyCharHistorySeries = data.series || []
            dailyCharHistoryLoaded = true
            dailyCharHistoryStatusText = qsTr("单字轨迹已生成（只读，未改库）")
        }
        function onCharStatsDailyCharHistoryFailed(message) {
            root.dailyCharHistoryBusy = false
            dailyCharHistoryLoaded = false
            dailyCharHistoryTotalsText = ""
            dailyCharHistorySeriesText = ""
            dailyCharHistorySeries = []
            dailyCharHistoryStatusText = qsTr("单字轨迹失败：%1").arg(message)
        }
        function onCharStatsDailyCharHistoryExported(data) {
            root.dailyCharHistoryBusy = false
            dailyCharHistoryStatusText = qsTr("单字轨迹已导出：%1（“%2” %3 至 %4，共 %5 天，有记录 %6 天，击键 %7 次）")
                .arg(data.path)
                .arg(data.char)
                .arg(data.start_day)
                .arg(data.end_day)
                .arg(data.days_in_range)
                .arg(data.days_with_records)
                .arg(data.total_keystrokes)
        }
        function onCharStatsDailyCharHistoryExportFailed(message) {
            root.dailyCharHistoryBusy = false
            dailyCharHistoryStatusText = qsTr("单字轨迹导出失败：%1").arg(message)
        }
    }
}
