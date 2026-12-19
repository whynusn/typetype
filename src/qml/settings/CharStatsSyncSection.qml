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

    // ADR-818：多控件行（日期/计数）换行开关。文字放大或窄窗时
    // 行的最小宽超过卡片内容宽，整列被撑出卡外（200%×560 结束
    // 框溢窗 45px、计数框 57–89px；100%×560 报告行亦伸出卡外，
    // 只是没出窗）。内容宽按卡片形态估：堆叠（卡宽<520，ADR-817）
    // 扣左右 padding 30，非堆叠再扣标题列下限 110 与列距 16。
    // 需求宽取最宽两行：报告行（两计数框固定 124×2 + 间距 40 +
    // 标签/单位文字约 140×倍率）与单字历史行（固定 100 + 文字与
    // 两日期框下限约 284×倍率）。不够时行改两列（报告行三列）
    // 上下排，标签与控件的对应关系由同行位置表达，不加说明文字。
    readonly property bool wrapRows: width > 0
        && (width < 520 ? width - 30 : width - 156)
            < Math.max(288 + 140 * Utils.textScale,
                       100 + 284 * Utils.textScale)

    // ADR-861：快照三卡各有状态行（此前共用 statusText 一行、
    // 挂在全部 15 张卡之后，顶部操作的结果要滚到底才看得见；
    // 其余卡状态都在卡内）。结果紧跟各自按钮，位置即归属。
    property string snapshotExportStatusText: ""
    property string snapshotImportStatusText: ""
    property string snapshotRestoreStatusText: ""
    property string pendingRestorePath: ""
    // ADR-845：干跑预览过的快照文件——「导入合并」优先
    // 合并它（预览后不必再开对话框重选同一文件）；无预览时
    // 合并按钮仍走对话框。合并成功后清，失败保留可重试。
    // ADR-860：待合并是列表（批量预览逐份进、手动单份
    // 预览同样进、同路径不重复）；pendingSnapshotImportPath
    // 恒为列表首项（旧承接面兼容），合并一次合全部。
    property string pendingSnapshotImportPath: ""
    property var pendingSnapshotImportPaths: []

    function _setPendingSnapshotPaths(paths) {
        root.pendingSnapshotImportPaths = paths;
        root.pendingSnapshotImportPath =
            paths.length > 0 ? paths[0] : "";
    }

    function _addPendingSnapshotPath(path) {
        if (!path || root.pendingSnapshotImportPaths.indexOf(path) >= 0)
            return;
        root._setPendingSnapshotPaths(
            root.pendingSnapshotImportPaths.concat([path]));
    }

    function _removePendingSnapshotPath(path) {
        var kept = [];
        for (var i = 0; i < root.pendingSnapshotImportPaths.length; i++) {
            if (root.pendingSnapshotImportPaths[i] !== path)
                kept.push(root.pendingSnapshotImportPaths[i]);
        }
        root._setPendingSnapshotPaths(kept);
    }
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


    // ADR-725：直达面形状收口——只认有限 number / 严格数字串，
    // bool/数组/对象/十六进制串不强转；data 非对象入口早退不写
    // 状态（busy 标志已先清），数组入口清洗+截断，bool 只认真 bool。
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
    function _cleanEntries(value, limit) {
        var kept = []
        if (!(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]"))
            return kept
        var count = Math.min(value.length, limit)
        for (var i = 0; i < count; i++) {
            if (_isEntry(value[i]))
                kept.push(value[i])
        }
        return kept
    }
    function _cleanTextList(value, limit) {
        var kept = []
        if (!(Array.isArray(value) || Object.prototype.toString.call(value) === "[object V4Sequence]"))
            return kept
        var count = Math.min(value.length, limit)
        for (var i = 0; i < count; i++) {
            if (typeof value[i] === "string")
                kept.push(value[i])
        }
        return kept
    }
    function _textValue(value) {
        return typeof value === "string" ? value : ""
    }
    function _displayNumber(value, minValue, maxValue) {
        var v = _finiteNumber(value)
        return (Number.isFinite(v) && v >= minValue && v <= maxValue) ? v : 0
    }
    function _countDisplay(value) { return _displayNumber(value, 0, 1000000000000) }
    function _rateDisplay(value) { return _displayNumber(value, 0, 100) }
    function _msDisplay(value) { return _displayNumber(value, 0, 1000000000000000) }
    function _signedDisplay(value, cap) { return _displayNumber(value, -cap, cap) }
    function _validCount(value) {
        var v = _finiteNumber(value)
        return (Number.isFinite(v) && v >= 0 && v <= 1000000000) ? Math.floor(v) : -1
    }

    // Phase 45-part1，见 ADR-237：每项末尾追加条目总耗时（累计
    // total_ms 原值取整 1 位），既有三档文案顺序不动；与区间榜单
    // _formatDailyRangeRankingEntries 同款追加口径。
    function _formatReportEntries(entries, mode) {
        var cleaned = _cleanEntries(entries, 500)
        if (cleaned.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(reportMinCountShown)
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var e = cleaned[i]
            if (mode === "error")
                parts.push(_textValue(e.ch) + " " + _rateDisplay(e.errorRate) + "%（" + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms）")
            else if (mode === "slow")
                parts.push(_textValue(e.ch) + " " + _msDisplay(e.avgMs) + "ms（" + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms）")
            else
                parts.push(_textValue(e.ch) + " " + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms")
        }
        return parts.join("、")
    }

    // Phase 45-part1，见 ADR-237：每项末尾追加条目总耗时（当日
    // total_ms 原值取整 1 位），既有三档文案顺序不动；与区间榜单
    // _formatDailyRangeRankingEntries 同款追加口径。
    function _formatDailyRankingEntries(entries, mode) {
        var cleaned = _cleanEntries(entries, 500)
        if (cleaned.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(dailyRankingMinCountShown)
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var e = cleaned[i]
            if (mode === "error")
                parts.push(_textValue(e.ch) + " " + _rateDisplay(e.errorRate) + "%（" + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms）")
            else if (mode === "slow")
                parts.push(_textValue(e.ch) + " " + _msDisplay(e.avgMs) + "ms（" + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms）")
            else
                parts.push(_textValue(e.ch) + " " + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms")
        }
        return parts.join("、")
    }

    // Phase 27-part2，见 ADR-199：与 _formatDailyRankingEntries
    // 同款条目文案，空榜提示取本卡的最低次数（不用今日榜单的
    // dailyRankingMinCountShown，以免两卡参数不同时文案串位）。
    // Phase 43-part1，见 ADR-233：每项末尾追加条目总耗时（区间内
    // 该字 total_ms 原值加总，1 位小数），既有三档文案顺序不动。
    function _formatDailyRangeRankingEntries(entries, mode) {
        var cleaned = _cleanEntries(entries, 500)
        if (cleaned.length === 0)
            return qsTr("暂无达标字（需至少 %1 次才进榜）").arg(dailyRangeRankingMinCountShown)
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var e = cleaned[i]
            if (mode === "error")
                parts.push(_textValue(e.ch) + " " + _rateDisplay(e.errorRate) + "%（" + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms）")
            else if (mode === "slow")
                parts.push(_textValue(e.ch) + " " + _msDisplay(e.avgMs) + "ms（" + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms）")
            else
                parts.push(_textValue(e.ch) + " " + _countDisplay(e.charCount) + "次，总耗时 " + _msDisplay(e.totalMs) + "ms")
        }
        return parts.join("、")
    }

    // Phase 28-part2，见 ADR-202：变化榜条目文案，空榜提示取
    // 本卡的最低次数（不用区间榜单卡的 dailyRangeRankingMinCountShown，
    // 以免两卡参数不同时文案串位）。每项同时给出基准 / 对比两端
    // 错误率与差值（百分点，带符号），只给差值会丢口径。
    function _formatDailyRangeComparisonEntries(entries) {
        var cleaned = _cleanEntries(entries, 500)
        if (cleaned.length === 0)
            return qsTr("暂无达标字（需两区间均至少 %1 次才进榜）").arg(dailyRangeComparisonMinCountShown)
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var e = cleaned[i]
            var deltaValue = _signedDisplay(e.deltaErrorRate, 100)
            var delta = deltaValue >= 0 ? "+" + deltaValue : "" + deltaValue
            parts.push(_textValue(e.ch) + " " + _rateDisplay(e.baseErrorRate) + "% → " + _rateDisplay(e.compareErrorRate) + "%（" + delta + "百分点，基准 " + _countDisplay(e.baseCount) + "次 / 对比 " + _countDisplay(e.compareCount) + "次，基准总耗时 " + _msDisplay(e.baseTotalMs) + "ms / 对比总耗时 " + _msDisplay(e.compareTotalMs) + "ms）")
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
        var cleaned = _cleanEntries(series, 366)
        if (cleaned.length === 0)
            return qsTr("暂无轨迹（区间内无记录天）")
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var d = cleaned[i]
            if (d.hasRecord !== true)
                parts.push(_textValue(d.day) + "：无记录")
            else
                parts.push(_textValue(d.day) + "：" + _countDisplay(d.charCount) + "次，错误 " + _countDisplay(d.errorCharCount) + "次，错误率 " + _rateDisplay(d.errorRate) + "%，平均 " + _msDisplay(d.avgMs) + "ms，总耗时 " + _msDisplay(d.totalMs) + "ms")
        }
        return parts.join("\n")
    }

    function _formatDailyExportLedger(entries, fullFingerprint) {
        var cleaned = _cleanEntries(entries, 1000)
        if (cleaned.length === 0)
            return qsTr("暂无守卫导出记录（尚未有记账的守卫导出）")
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var e = cleaned[i]
            var fp = _textValue(e.fingerprint)
            if (fullFingerprint !== true)
                fp = fp.substring(0, 12) + "…"
            parts.push(_textValue(e.start_day) + " 至 " + _textValue(e.end_day) + "（共 " + _countDisplay(e.row_count)
                + " 行，导出于 " + _textValue(e.exported_at) + "，指纹 " + fp + "）")
        }
        return parts.join("\n")
    }

    function _formatDailyImportReceipts(entries, fullFingerprint) {
        var cleaned = _cleanEntries(entries, 1000)
        if (cleaned.length === 0)
            return qsTr("暂无导入回执（尚未成功导入过按日明细）")
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var e = cleaned[i]
            var fp = _textValue(e.fingerprint)
            if (fullFingerprint !== true)
                fp = fp.substring(0, 12) + "…"
            parts.push(qsTr("导入于 %1（共 %2 行，指纹 %3）").arg(_textValue(e.imported_at)).arg(_countDisplay(e.row_count)).arg(fp))
        }
        return parts.join("\n")
    }

    // Phase 49-part1，见 ADR-245：每行末追加当日总耗时（days 单日项
    // Phase 38 已含 total_ms 原值取整 1 位），既有五项顺序不动；
    // 与单字轨迹文本明细（Phase 47-part1）同款行末追加口径，
    // 只是字段为蛇形 total_ms（趋势 days 项）而非驼峰 totalMs。
    function _formatDailyTrend(days) {
        var cleaned = _cleanEntries(days, 366)
        if (cleaned.length === 0)
            return qsTr("该区间内暂无日记录")
        var parts = []
        for (var i = 0; i < cleaned.length; i++) {
            var d = cleaned[i]
            parts.push(_textValue(d.day) + "：" + _countDisplay(d.total_keystrokes) + "次击键、"
                + _countDisplay(d.total_errors) + "错、错误率" + _rateDisplay(d.error_rate) + "%、平均"
                + _msDisplay(d.avg_ms) + "ms、" + _countDisplay(d.distinct_chars) + "字、总耗时 "
                + _msDisplay(d.total_ms) + "ms")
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

        ColumnLayout {
            spacing: 8

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("正在导出快照…")
                        objectName: "snapshotBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.snapshotBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                announceOnChange: true
                text: snapshotExportStatusText
                visible: snapshotExportStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("导入快照")
        icon.name: "ic_fluent_arrow_download_20_regular"

        ColumnLayout {
            spacing: 8

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                            // ADR-845/860：已预览过的文件直接合并
                            // 全部待合并列表，不重选；无待合并仍
                            // 走对话框选择（ADR-862 可多选批量）。
                            var dispatched = false
                            if (appBridge
                                    && root.pendingSnapshotImportPaths.length > 0
                                    && typeof appBridge.importCharStatsSnapshotsFrom === "function") {
                                dispatched = appBridge.importCharStatsSnapshotsFrom(
                                    root.pendingSnapshotImportPaths)
                            } else if (appBridge && root.pendingSnapshotImportPath.length > 0) {
                                appBridge.importCharStatsSnapshotFrom(root.pendingSnapshotImportPath, false)
                                dispatched = true
                            } else if (appBridge) {
                                dispatched = appBridge.importCharStatsSnapshot(false)
                            }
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
                        Accessible.name: qsTr("正在导入快照…")
                        objectName: "snapshotImportBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.snapshotImportBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                announceOnChange: true
                text: snapshotImportStatusText
                visible: snapshotImportStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        title: qsTr("恢复快照")
        icon.name: "ic_fluent_arrow_reset_20_regular"
        description: qsTr("用全量快照整表替换本机统计（快照里没有的字会被删除）；先预览删除清单，确认后才恢复，恢复前自动写一份备份")

        ColumnLayout {
            spacing: 8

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
                        Accessible.name: qsTr("正在恢复快照…")
                        objectName: "snapshotRestoreBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.snapshotRestoreBusy
                        visible: running
                    }
                }
            }

            Text {
                Layout.fillWidth: true
                wrapMode: Text.WordWrap
                announceOnChange: true
                text: snapshotRestoreStatusText
                visible: snapshotRestoreStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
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
                    Accessible.name: qsTr("按日明细传输·最近天数")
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

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 5
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("按日明细传输处理中…")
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
                announceOnChange: true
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
                        Accessible.name: qsTr("正在恢复按日明细…")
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
                announceOnChange: true
                text: dailyDetailRestoreStatusText
                visible: dailyDetailRestoreStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("按日明细删除")
        icon.name: "ic_fluent_delete_20_regular"
        description: qsTr("原子删除起止日期闭区间内的日行；先预览区间内现有行数与有记录的天，确认后才删除。回执与账本不动，删除不是撤销导入——删后重导同一文件仍会被回执挡住；删前请先用传输卡导出该区间备份，删错后可用恢复卡把备份写回该区间")

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换两列
                Layout.fillWidth: true  // ADR-816
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    Accessible.name: qsTr("按日明细删除·开始日期")
                    id: dailyDetailDeleteStartDayTextField
                    objectName: "dailyDetailDeleteStartDayTextField"
                    enabled: !root.dailyDetailDeleteBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    Accessible.name: qsTr("按日明细删除·结束日期")
                    id: dailyDetailDeleteEndDayTextField
                    objectName: "dailyDetailDeleteEndDayTextField"
                    enabled: !root.dailyDetailDeleteBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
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
                        Accessible.name: qsTr("正在删除按日明细…")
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
                announceOnChange: true
                text: dailyDetailDeleteStatusText
                visible: dailyDetailDeleteStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("区间汇总")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换两列
                Layout.fillWidth: true  // ADR-816
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    Accessible.name: qsTr("区间汇总·开始日期")
                    id: dailyRangeSummaryStartDayTextField
                    objectName: "dailyRangeSummaryStartDayTextField"
                    enabled: !root.dailyRangeSummaryBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    Accessible.name: qsTr("区间汇总·结束日期")
                    id: dailyRangeSummaryEndDayTextField
                    objectName: "dailyRangeSummaryEndDayTextField"
                    enabled: !root.dailyRangeSummaryBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("区间汇总处理中…")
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
                announceOnChange: true
                text: dailyRangeSummaryStatusText
                visible: dailyRangeSummaryStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("区间单字榜单")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换两列
                Layout.fillWidth: true  // ADR-816
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    Accessible.name: qsTr("区间单字榜单·开始日期")
                    id: dailyRangeRankingStartDayTextField
                    objectName: "dailyRangeRankingStartDayTextField"
                    enabled: !root.dailyRangeRankingBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    Accessible.name: qsTr("区间单字榜单·结束日期")
                    id: dailyRangeRankingEndDayTextField
                    objectName: "dailyRangeRankingEndDayTextField"
                    enabled: !root.dailyRangeRankingBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：窄/大字时换列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    Accessible.name: qsTr("区间单字榜单·榜单字数")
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
                    Accessible.name: qsTr("区间单字榜单·最低次数")
                    id: dailyRangeRankingMinCountSpinBox
                    objectName: "dailyRangeRankingMinCountSpinBox"
                    enabled: !root.dailyRangeRankingBusy
                    from: 1
                    to: 100
                    value: 5
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("区间单字榜单处理中…")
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
        announceOnChange: true
        text: dailyRangeRankingStatusText
        visible: dailyRangeRankingStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("区间对比")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换两列
                Layout.fillWidth: true  // ADR-816
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("基准区间")
                }

                TextField {
                    Accessible.name: qsTr("区间对比·基准区间开始日期")
                    id: dailyRangeComparisonBaseStartDayTextField
                    objectName: "dailyRangeComparisonBaseStartDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    Accessible.name: qsTr("区间对比·基准区间结束日期")
                    id: dailyRangeComparisonBaseEndDayTextField
                    objectName: "dailyRangeComparisonBaseEndDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：窄/大字时换两列
                Layout.fillWidth: true  // ADR-816
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("对比区间")
                }

                TextField {
                    Accessible.name: qsTr("区间对比·对比区间开始日期")
                    id: dailyRangeComparisonCompareStartDayTextField
                    objectName: "dailyRangeComparisonCompareStartDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    Accessible.name: qsTr("区间对比·对比区间结束日期")
                    id: dailyRangeComparisonCompareEndDayTextField
                    objectName: "dailyRangeComparisonCompareEndDayTextField"
                    enabled: !root.dailyRangeComparisonBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：窄/大字时换列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    Accessible.name: qsTr("区间对比·榜单字数")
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
                    Accessible.name: qsTr("区间对比·最低次数")
                    id: dailyRangeComparisonMinCountSpinBox
                    objectName: "dailyRangeComparisonMinCountSpinBox"
                    enabled: !root.dailyRangeComparisonBusy
                    from: 1
                    to: 100
                    value: 5
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("区间对比处理中…")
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
        announceOnChange: true
        text: dailyRangeComparisonStatusText
        visible: dailyRangeComparisonStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("单字历史轨迹")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换两列
                Layout.fillWidth: true  // ADR-816
                columns: root.wrapRows ? 2 : 6
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("字")
                }

                TextField {
                    Accessible.name: qsTr("单字历史轨迹·字")
                    id: dailyCharHistoryCharTextField
                    objectName: "dailyCharHistoryCharTextField"
                    enabled: !root.dailyCharHistoryBusy
                    // ADR-816：单字框 80→60，给同行两日期框让出收缩空间。
                    implicitWidth: 60
                    maximumLength: 1
                    placeholderText: qsTr("单个字")
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("起止日期")
                }

                TextField {
                    Accessible.name: qsTr("单字历史轨迹·开始日期")
                    id: dailyCharHistoryStartDayTextField
                    objectName: "dailyCharHistoryStartDayTextField"
                    enabled: !root.dailyCharHistoryBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }

                Text {
                    typography: Typography.Body
                    text: qsTr("至")
                }

                TextField {
                    Accessible.name: qsTr("单字历史轨迹·结束日期")
                    id: dailyCharHistoryEndDayTextField
                    objectName: "dailyCharHistoryEndDayTextField"
                    enabled: !root.dailyCharHistoryBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("单字历史轨迹处理中…")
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
        announceOnChange: true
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

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 4
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("区间账本处理中…")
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
                announceOnChange: true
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

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 4
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("导入回执处理中…")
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
                announceOnChange: true
                text: dailyImportReceiptsStatusText
                visible: dailyImportReceiptsStatusText.length > 0
                typography: Typography.Caption
                color: Theme.currentTheme.colors.textSecondaryColor
            }
        }
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-818：计数行换列需内容列拿满宽
        title: qsTr("学习分析报告")
        icon.name: "ic_fluent_document_text_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-818
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 3 : 6
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    Accessible.name: qsTr("学习分析报告·榜单字数")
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
                    Accessible.name: qsTr("学习分析报告·最低次数")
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

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("学习分析报告处理中…")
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
        announceOnChange: true
        text: reportStatusText
        visible: reportStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("按日趋势")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            RowLayout {
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("最近天数")
                }

                SpinBox {
                    Accessible.name: qsTr("按日趋势·最近天数")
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
                Layout.fillWidth: true  // ADR-816
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("截止日期")
                }

                TextField {
                    Accessible.name: qsTr("按日趋势·截止日期")
                    id: dailyTrendEndDayTextField
                    objectName: "dailyTrendEndDayTextField"
                    enabled: !root.dailyTrendBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD，留空为今天")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("按日趋势处理中…")
                        objectName: "dailyTrendBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyTrendBusy
                        visible: running
                    }
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 2
                columnSpacing: 8
                rowSpacing: 8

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
        announceOnChange: true
        text: dailyTrendStatusText
        visible: dailyTrendStatusText.length > 0
        typography: Typography.Caption
        color: Theme.currentTheme.colors.textSecondaryColor
    }

    SettingCard {
        Layout.fillWidth: true
        contentFillWidth: true  // ADR-816：日期行窄窗可收缩
        title: qsTr("今日单字榜单")
        icon.name: "ic_fluent_calendar_20_regular"

        ColumnLayout {
            Layout.fillWidth: true  // ADR-816
            spacing: 8

            GridLayout {  // ADR-818：窄/大字时换列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 2 : 4
                columnSpacing: 8
                rowSpacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("榜单字数")
                }

                SpinBox {
                    Accessible.name: qsTr("今日单字榜单·榜单字数")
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
                    Accessible.name: qsTr("今日单字榜单·最低次数")
                    id: dailyRankingMinCountSpinBox
                    objectName: "dailyRankingMinCountSpinBox"
                    enabled: !root.dailyRankingBusy
                    from: 1
                    to: 100
                    value: 5
                }
            }

            RowLayout {
                Layout.fillWidth: true  // ADR-816
                spacing: 8

                Text {
                    typography: Typography.Body
                    text: qsTr("日期")
                }

                TextField {
                    Accessible.name: qsTr("今日单字榜单·日期")
                    id: dailyRankingDayTextField
                    objectName: "dailyRankingDayTextField"
                    enabled: !root.dailyRankingBusy
                    implicitWidth: 160 * Utils.textScale  // ADR-818
                    // ADR-816：窄窗可收缩（下限 102 仍容 YYYY-MM-DD），
                    // 上限 160 保证宽窗与改前逐像素一致。
                    Layout.fillWidth: true
                    Layout.minimumWidth: 102
                    Layout.maximumWidth: 160 * Utils.textScale  // ADR-818
                    placeholderText: qsTr("YYYY-MM-DD，留空为今天")
                    inputMethodHints: Qt.ImhDate
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 3
                columnSpacing: 8
                rowSpacing: 8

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
                        Accessible.name: qsTr("今日单字榜单处理中…")
                        objectName: "dailyRankingBusyIndicator"
                        anchors.centerIn: parent
                        width: 16
                        height: 16
                        running: root.dailyRankingBusy
                        visible: running
                    }
                }
            }

            GridLayout {  // ADR-818：按钮行窄/大字时单列
                Layout.fillWidth: root.wrapRows
                columns: root.wrapRows ? 1 : 2
                columnSpacing: 8
                rowSpacing: 8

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
        announceOnChange: true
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
            Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; restoreConfirmDialog.close(); event.accepted = true }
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
            Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; dailyDetailConfirmDialog.close(); event.accepted = true }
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
            Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; dailyDetailRestoreConfirmDialog.close(); event.accepted = true }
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
            Keys.onEscapePressed: function(event) { if (event.modifiers !== Qt.NoModifier && event.modifiers !== Qt.KeypadModifier) return; dailyDetailDeleteConfirmDialog.close(); event.accepted = true }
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

    Connections {
        target: appBridge
        function onCharStatsSyncExported(data) {
            root.snapshotBusy = false
            if (!_isEntry(data)) return
            snapshotExportStatusText = qsTr("导出成功：%1快照，%2 字 → %3")
                .arg(data.kind === "delta" ? qsTr("增量") : qsTr("全量"))
                .arg(_countDisplay(data.entries))
                .arg(_textValue(data.path))
        }
        function onCharStatsSyncDropPreviewStarted() {
            // ADR-845：拖放预览无按钮点击，busy 由本信号置；
            // 结果仍由 Imported/ImportFailed 清（ADR-459）。
            root.snapshotImportBusy = true
        }
        function onCharStatsSyncImported(data) {
            root.snapshotImportBusy = false
            if (!_isEntry(data)) return
            // ADR-845：预览记住文件供合并直达；状态行带文件名，
            // 合并的是哪份一眼看清（内容本身，非提示文字）。
            // 合并成功清记住的文件，失败保留（见 ImportFailed）。
            var snapshotPath = _textValue(data.path)
            if (data.dry_run === true)
                root._addPendingSnapshotPath(snapshotPath)
            else
                root._removePendingSnapshotPath(snapshotPath)
            var snapshotName = snapshotPath.split(/[\\/]/).pop()
            var prefix = data.dry_run === true
                ? qsTr("预览（未写盘）%1：").arg(snapshotName)
                : qsTr("导入成功：")
            snapshotImportStatusText = prefix + qsTr("共 %1 字，新增 %2 字，变化 %3 字")
                .arg(_countDisplay(data.imported))
                .arg(_countDisplay(data.new))
                .arg(_countDisplay(data.changed))
        }
        function onCharStatsSyncBatchImported(data) {
            // ADR-860：批量预览/合并逐份承接——每份一行
            // （文件名 + 报告或失败原因，内容本身非提示
            // 文字）；预览成功份进待合并列表、合并成功份
            // 出列表、失败份保留可重试。整批派发失败
            // （results 空 + error）只报一行。
            root.snapshotImportBusy = false
            if (!_isEntry(data)) return
            var results = data.results
            if (!results || typeof results.length !== "number"
                    || results.length === 0) {
                var batchError = _textValue(data.error)
                if (batchError.length > 0)
                    snapshotImportStatusText = qsTr("同步失败：%1").arg(batchError)
                return
            }
            var lines = []
            for (var i = 0; i < results.length && i < 20; i++) {
                var item = results[i]
                if (!_isEntry(item)) continue
                var itemPath = _textValue(item.path)
                var itemName = itemPath.split(/[\\/]/).pop()
                if (item.ok === true) {
                    if (data.dry_run === true)
                        root._addPendingSnapshotPath(itemPath)
                    else
                        root._removePendingSnapshotPath(itemPath)
                    var itemPrefix = data.dry_run === true
                        ? qsTr("预览（未写盘）%1：").arg(itemName)
                        : qsTr("导入成功 %1：").arg(itemName)
                    lines.push(itemPrefix
                        + qsTr("共 %1 字，新增 %2 字，变化 %3 字")
                            .arg(_countDisplay(item.imported))
                            .arg(_countDisplay(item.new))
                            .arg(_countDisplay(item.changed)))
                } else {
                    lines.push(qsTr("%1：%2").arg(itemName)
                        .arg(_textValue(item.error)))
                }
            }
            if (lines.length > 0)
                snapshotImportStatusText = lines.join("\n")
        }
        function onCharStatsSyncExportFailed(message) {
            root.snapshotBusy = false
            snapshotExportStatusText = qsTr("同步失败：%1").arg(_textValue(message))
        }
        function onCharStatsSyncImportFailed(message) {
            root.snapshotImportBusy = false
            snapshotImportStatusText = qsTr("同步失败：%1").arg(_textValue(message))
        }
        function onCharStatsSyncRestoreFailed(message) {
            root.snapshotRestoreBusy = false
            snapshotRestoreStatusText = qsTr("同步失败：%1").arg(_textValue(message))
        }
        function onCharStatsSyncRestorePreviewed(data) {
            root.snapshotRestoreBusy = false
            if (!_isEntry(data)) return
            var restorePath = _textValue(data.path)
            var restoreDeleted = _validCount(data.deleted)
            var restoreRestored = _validCount(data.restored)
            if (restorePath.length === 0 || restoreDeleted < 0 || restoreRestored < 0)
                return
            pendingRestorePath = restorePath
            pendingRestoreDeleted = restoreDeleted
            pendingRestoreRestored = restoreRestored
            var chars = _cleanTextList(data.deleted_chars, 10000)
            if (chars.length === 0) {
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
            if (!_isEntry(data)) return
            snapshotRestoreStatusText = qsTr("恢复成功：共 %1 字，删除 %2 字，恢复前备份 → %3")
                .arg(_countDisplay(data.restored))
                .arg(_countDisplay(data.deleted))
                .arg(_textValue(data.backup_path))
        }
        function onCharStatsReportLoaded(data) {
            root.reportBusy = false
            if (!_isEntry(data)) return
            reportMinCountShown = reportMinCountSpinBox.value
            var totals = _isEntry(data.totals) ? data.totals : {}
            reportTotalsText = qsTr("共 %1 字，%2 次击键，%3 次错误，错误率 %4%，平均耗时 %5ms，总耗时 %6ms")
                .arg(_countDisplay(totals.distinct_chars))
                .arg(_countDisplay(totals.total_keystrokes))
                .arg(_countDisplay(totals.total_errors))
                .arg(_rateDisplay(totals.error_rate))
                .arg(_msDisplay(totals.avg_ms))
                .arg(_msDisplay(totals.total_ms))
            reportWeakestText = _formatReportEntries(data.weakest_by_error_rate, "error")
            reportSlowestText = _formatReportEntries(data.slowest_by_avg_ms, "slow")
            reportMostText = _formatReportEntries(data.most_practiced, "count")
            var buckets = _isEntry(data.error_rate_buckets) ? data.error_rate_buckets : {}
            reportBucketsText = _countDisplay(buckets.zero) + " / " + _countDisplay(buckets.low)
                + " / " + _countDisplay(buckets.medium) + " / " + _countDisplay(buckets.high)
            reportLoaded = true
            reportStatusText = qsTr("报告已生成（只读，未改库）")
        }
        function onCharStatsReportFailed(message) {
            root.reportBusy = false
            reportLoaded = false
            reportStatusText = qsTr("报告生成失败：%1").arg(_textValue(message))
        }
        function onCharStatsReportExported(data) {
            root.reportBusy = false
            if (!_isEntry(data)) return
            reportStatusText = qsTr("报告已导出：%1（榜单 %2 条，最低 %3 次）")
                .arg(_textValue(data.path))
                .arg(_countDisplay(data.top_n))
                .arg(_countDisplay(data.min_count))
        }
        function onCharStatsReportExportFailed(message) {
            root.reportBusy = false
            reportStatusText = qsTr("报告导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyTrendLoaded(data) {
            root.dailyTrendBusy = false
            if (!_isEntry(data)) return
            dailyTrendDaysShown = dailyTrendDaysSpinBox.value
            dailyTrendDays = _cleanEntries(data.days, 366)
            dailyTrendText = _formatDailyTrend(data.days)
            dailyTrendLoaded = true
            dailyTrendStatusText = qsTr("按日趋势已生成（只读，未改库）：%1 至 %2，共 %3 天有记录")
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.day_count))
        }
        function onCharStatsDailyTrendFailed(message) {
            root.dailyTrendBusy = false
            dailyTrendLoaded = false
            dailyTrendDays = []
            dailyTrendStatusText = qsTr("按日趋势生成失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyTrendExported(data) {
            root.dailyTrendBusy = false
            if (!_isEntry(data)) return
            dailyTrendStatusText = qsTr("按日趋势已导出：%1（%2 至 %3，共 %4 天有记录）")
                .arg(_textValue(data.path))
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.day_count))
        }
        function onCharStatsDailyTrendExportFailed(message) {
            root.dailyTrendBusy = false
            dailyTrendStatusText = qsTr("按日趋势导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRankingLoaded(data) {
            root.dailyRankingBusy = false
            if (!_isEntry(data)) return
            dailyRankingMinCountShown = dailyRankingMinCountSpinBox.value
            var totals = _isEntry(data.totals) ? data.totals : {}
            dailyRankingTotalsText = qsTr("%1：共 %2 字，%3 次击键，%4 次错误，错误率 %5%，平均耗时 %6ms，总耗时 %7ms")
                .arg(_textValue(data.day))
                .arg(_countDisplay(totals.distinct_chars))
                .arg(_countDisplay(totals.total_keystrokes))
                .arg(_countDisplay(totals.total_errors))
                .arg(_rateDisplay(totals.error_rate))
                .arg(_msDisplay(totals.avg_ms))
                .arg(_msDisplay(totals.total_ms))
            dailyRankingWeakestEntries = _cleanEntries(data.weakest_by_error_rate, 500)
            dailyRankingSlowestEntries = _cleanEntries(data.slowest_by_avg_ms, 500)
            dailyRankingMostEntries = _cleanEntries(data.most_practiced, 500)
            dailyRankingWeakestText = _formatDailyRankingEntries(data.weakest_by_error_rate, "error")
            dailyRankingSlowestText = _formatDailyRankingEntries(data.slowest_by_avg_ms, "slow")
            dailyRankingMostText = _formatDailyRankingEntries(data.most_practiced, "count")
            var buckets = _isEntry(data.error_rate_buckets) ? data.error_rate_buckets : {}
            dailyRankingBucketsText = _countDisplay(buckets.zero) + " / " + _countDisplay(buckets.low)
                + " / " + _countDisplay(buckets.medium) + " / " + _countDisplay(buckets.high)
            dailyRankingLoaded = true
            dailyRankingStatusText = qsTr("今日单字榜单已生成（只读，未改库）")
        }
        function onCharStatsDailyRankingFailed(message) {
            root.dailyRankingBusy = false
            dailyRankingLoaded = false
            dailyRankingWeakestEntries = []
            dailyRankingSlowestEntries = []
            dailyRankingMostEntries = []
            dailyRankingStatusText = qsTr("今日单字榜单生成失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRankingExported(data) {
            root.dailyRankingBusy = false
            if (!_isEntry(data)) return
            dailyRankingStatusText = qsTr("今日单字榜单已导出：%1（%2，榜单 %3 条，最低 %4 次）")
                .arg(_textValue(data.path))
                .arg(_textValue(data.day))
                .arg(_countDisplay(data.top_n))
                .arg(_countDisplay(data.min_count))
        }
        function onCharStatsDailyRankingExportFailed(message) {
            root.dailyRankingBusy = false
            dailyRankingStatusText = qsTr("今日单字榜单导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyDetailExported(data) {
            root.dailyDetailBusy = false
            if (!_isEntry(data)) return
            dailyDetailDaysShown = dailyDetailDaysSpinBox.value
            dailyDetailStatusText = qsTr("按日明细已导出：%1（%2 至 %3，共 %4 行）")
                .arg(_textValue(data.path))
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.entry_count))
        }
        function onCharStatsDailyDetailExportFailed(message) {
            root.dailyDetailBusy = false
            dailyDetailStatusText = qsTr("按日明细导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyDetailGuardedExported(data) {
            root.dailyDetailBusy = false
            if (!_isEntry(data)) return
            dailyDetailGuardBlocked = false
            pendingGuardedDailyDetailPath = ""
            dailyDetailDaysShown = dailyDetailDaysSpinBox.value
            if (data.recorded === true) {
                dailyDetailStatusText = qsTr("守卫导出已记账：%1（%2 至 %3，共 %4 行）")
                    .arg(_textValue(data.path))
                    .arg(_textValue(data.start_day))
                    .arg(_textValue(data.end_day))
                    .arg(_countDisplay(data.entry_count))
            } else if (data.ledger_supported !== true) {
                dailyDetailStatusText = qsTr("守卫导出成功（本机无账本能力，未记账）：%1（%2 至 %3，共 %4 行）")
                    .arg(_textValue(data.path))
                    .arg(_textValue(data.start_day))
                    .arg(_textValue(data.end_day))
                    .arg(_countDisplay(data.entry_count))
            } else if (_validCount(data.entry_count) === 0) {
                dailyDetailStatusText = qsTr("守卫导出成功（空区间，未记账）：%1（%2 至 %3，共 %4 行）")
                    .arg(_textValue(data.path))
                    .arg(_textValue(data.start_day))
                    .arg(_textValue(data.end_day))
                    .arg(_countDisplay(data.entry_count))
            } else {
                dailyDetailStatusText = qsTr("守卫导出成功（该区间已在账本中，不重复记账）：%1（%2 至 %3，共 %4 行）")
                    .arg(_textValue(data.path))
                    .arg(_textValue(data.start_day))
                    .arg(_textValue(data.end_day))
                    .arg(_countDisplay(data.entry_count))
            }
        }
        function onCharStatsDailyDetailGuardBlocked(data) {
            root.dailyDetailBusy = false
            if (!_isEntry(data)) return
            pendingGuardedDailyDetailPath = _textValue(data.path)
            dailyDetailGuardBlocked = pendingGuardedDailyDetailPath.length > 0
            var guardedDays = _validCount(data.days)
            pendingGuardedDailyDetailDays = guardedDays >= 0 ? guardedDays : 30
            var rows = _cleanEntries(data.overlapping, 500)
            var text = ""
            if (rows.length > 0) {
                var parts = []
                for (var i = 0; i < rows.length; i++)
                    parts.push(qsTr("%1 至 %2（共 %3 行）").arg(_textValue(rows[i].start_day)).arg(_textValue(rows[i].end_day)).arg(_countDisplay(rows[i].row_count)))
                text = parts.join("、")
            }
            dailyDetailStatusText = qsTr("守卫导出已拒绝写盘：区间与已导出区间重叠（%1），对方导入会重复加法；确认补导请点“仍要导出”放行").arg(text)
        }
        function onCharStatsDailyDetailGuardedExportFailed(message) {
            root.dailyDetailBusy = false
            dailyDetailGuardBlocked = false
            pendingGuardedDailyDetailPath = ""
            dailyDetailStatusText = qsTr("守卫导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyExportLedgerLoaded(data) {
            root.dailyExportLedgerBusy = false
            if (!_isEntry(data)) return
            if (data.ledger_supported !== true) {
                dailyExportLedgerLoaded = false
                dailyExportLedgerEntries = []
                dailyExportLedgerStatusText = qsTr("本机无账本能力（旧库或无日仓），账本列表不可用；这不等于“无重叠导出”")
                return
            }
            dailyExportLedgerLoaded = true
            dailyExportLedgerEntries = _cleanEntries(data.entries, 1000)
            if (dailyExportLedgerEntries.length === 0)
                dailyExportLedgerStatusText = qsTr("暂无守卫导出记录（尚未有记账的守卫导出）")
            else
                dailyExportLedgerStatusText = qsTr("导出区间账本已加载：共 %1 条").arg(dailyExportLedgerEntries.length)
        }
        function onCharStatsDailyExportLedgerFailed(message) {
            root.dailyExportLedgerBusy = false
            dailyExportLedgerLoaded = false
            dailyExportLedgerEntries = []
            dailyExportLedgerStatusText = qsTr("导出区间账本查看失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyExportLedgerExported(data) {
            root.dailyExportLedgerBusy = false
            if (!_isEntry(data)) return
            if (data.ledger_supported !== true)
                dailyExportLedgerStatusText = qsTr("导出区间账本已导出（本机无账本能力，文件为空账本视图）：%1").arg(_textValue(data.path))
            else
                dailyExportLedgerStatusText = qsTr("导出区间账本已导出：%1（共 %2 条，含完整指纹）").arg(_textValue(data.path)).arg(_countDisplay(data.entry_count))
        }
        function onCharStatsDailyExportLedgerExportFailed(message) {
            root.dailyExportLedgerBusy = false
            dailyExportLedgerStatusText = qsTr("导出区间账本导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyImportReceiptsLoaded(data) {
            root.dailyImportReceiptsBusy = false
            if (!_isEntry(data)) return
            if (data.receipt_supported !== true) {
                dailyImportReceiptsLoaded = false
                dailyImportReceiptsEntries = []
                dailyImportReceiptsStatusText = qsTr("本机无回执能力（旧库或无日仓），回执列表不可用；这不等于“未导入过”")
                return
            }
            dailyImportReceiptsLoaded = true
            dailyImportReceiptsEntries = _cleanEntries(data.entries, 1000)
            if (dailyImportReceiptsEntries.length === 0)
                dailyImportReceiptsStatusText = qsTr("暂无导入回执（尚未成功导入过按日明细）")
            else
                dailyImportReceiptsStatusText = qsTr("导入回执已加载：共 %1 条").arg(dailyImportReceiptsEntries.length)
        }
        function onCharStatsDailyImportReceiptsFailed(message) {
            root.dailyImportReceiptsBusy = false
            dailyImportReceiptsLoaded = false
            dailyImportReceiptsEntries = []
            dailyImportReceiptsStatusText = qsTr("导入回执查看失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyImportReceiptsExported(data) {
            root.dailyImportReceiptsBusy = false
            if (!_isEntry(data)) return
            if (data.receipt_supported !== true)
                dailyImportReceiptsStatusText = qsTr("导入回执已导出（本机无回执能力，文件为空回执视图）：%1").arg(_textValue(data.path))
            else
                dailyImportReceiptsStatusText = qsTr("导入回执已导出：%1（共 %2 条，含完整指纹）").arg(_textValue(data.path)).arg(_countDisplay(data.entry_count))
        }
        function onCharStatsDailyImportReceiptsExportFailed(message) {
            root.dailyImportReceiptsBusy = false
            dailyImportReceiptsStatusText = qsTr("导入回执导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyDetailImportPreviewed(data) {
            root.dailyDetailBusy = false
            if (!_isEntry(data)) return
            if (data.already_imported === true) {
                dailyDetailStatusText = qsTr("该文件已导入过，真实导入将是 no-op，未重复合并")
                pendingDailyDetailOverlapText = ""
                return
            }
            var importPath = _textValue(data.path)
            var importImported = _validCount(data.imported)
            var importNew = _validCount(data.new)
            var importChanged = _validCount(data.changed)
            if (importPath.length === 0 || importImported < 0 || importNew < 0 || importChanged < 0)
                return
            pendingDailyDetailPath = importPath
            pendingDailyDetailImported = importImported
            pendingDailyDetailNew = importNew
            pendingDailyDetailChanged = importChanged
            var rows = _cleanTextList(data.changed_rows, 10000)
            if (rows.length === 0) {
                pendingDailyDetailChangedRowsText = qsTr("无")
            } else {
                pendingDailyDetailChangedRowsText = rows.slice(0, 20).join("、")
                if (rows.length > 20)
                    pendingDailyDetailChangedRowsText += qsTr(" 等 %1 行").arg(rows.length)
            }
            // Phase 23-part1，见 ADR-188：重叠预警只提示、不拦截——
            // 重叠天可能是另一台设备的正常数据，也可能是同一设备的
            // 重复导出，回执不记设备来源故无法区分，由用户确认。
            var overlap = _cleanTextList(data.overlap_days, 10000)
            if (overlap.length === 0) {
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
            if (!_isEntry(data)) return
            if (data.already_imported === true) {
                dailyDetailStatusText = qsTr("该文件已导入过，未重复合并")
            } else {
                dailyDetailStatusText = qsTr("按日明细导入成功：共 %1 行，新增 %2 行，变化 %3 行")
                    .arg(_countDisplay(data.imported))
                    .arg(_countDisplay(data.new))
                    .arg(_countDisplay(data.changed))
            }
        }
        function onCharStatsDailyDetailFailed(message) {
            root.dailyDetailBusy = false
            dailyDetailStatusText = qsTr("按日明细导入失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyDetailRestorePreviewed(data) {
            root.dailyDetailRestoreBusy = false
            if (!_isEntry(data)) return
            if (data.daily_repository !== true) {
                dailyDetailRestoreStatusText = qsTr("按日明细恢复不可用：本机无日仓，无法恢复区间日行")
                return
            }
            var detailRestorePath = _textValue(data.path)
            var detailRestoreStart = _textValue(data.start_day)
            var detailRestoreEnd = _textValue(data.end_day)
            var detailRestoreIncoming = _validCount(data.incoming)
            var detailRestoreExisting = _validCount(data.existing)
            if (detailRestorePath.length === 0 || detailRestoreStart.length === 0
                    || detailRestoreEnd.length === 0
                    || detailRestoreIncoming < 0 || detailRestoreExisting < 0)
                return
            pendingDailyDetailRestorePath = detailRestorePath
            pendingDailyDetailRestoreStartDay = detailRestoreStart
            pendingDailyDetailRestoreEndDay = detailRestoreEnd
            pendingDailyDetailRestoreIncoming = detailRestoreIncoming
            pendingDailyDetailRestoreExisting = detailRestoreExisting
            dailyDetailRestoreConfirmDialog.open()
        }
        function onCharStatsDailyDetailRestored(data) {
            root.dailyDetailRestoreBusy = false
            if (!_isEntry(data)) return
            dailyDetailRestoreStatusText = qsTr("按日明细恢复成功：%1 至 %2 已写回 %3 行（回执与账本未动）")
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.restored))
        }
        function onCharStatsDailyDetailRestoreFailed(message) {
            root.dailyDetailRestoreBusy = false
            dailyDetailRestoreStatusText = qsTr("按日明细恢复失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyDetailDeletePreviewed(data) {
            root.dailyDetailDeleteBusy = false
            if (!_isEntry(data)) return
            if (data.daily_repository !== true) {
                dailyDetailDeleteStatusText = qsTr("按日明细删除不可用：本机无日仓，无法删除区间日行")
                return
            }
            var deleteStart = _textValue(data.start_day)
            var deleteEnd = _textValue(data.end_day)
            var deleteExisting = _validCount(data.existing_rows)
            if (deleteStart.length === 0 || deleteEnd.length === 0 || deleteExisting < 0)
                return
            pendingDailyDetailDeleteStartDay = deleteStart
            pendingDailyDetailDeleteEndDay = deleteEnd
            pendingDailyDetailDeleteExisting = deleteExisting
            var days = _cleanTextList(data.days_with_rows, 10000)
            if (days.length === 0) {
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
            if (!_isEntry(data)) return
            dailyDetailDeleteStatusText = qsTr("按日明细删除成功：%1 至 %2 已删除 %3 行（回执与账本未动，删后重导仍会被回执挡住）")
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.deleted))
        }
        function onCharStatsDailyDetailDeleteFailed(message) {
            root.dailyDetailDeleteBusy = false
            dailyDetailDeleteStatusText = qsTr("按日明细删除失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRangeSummaryLoaded(data) {
            root.dailyRangeSummaryBusy = false
            if (!_isEntry(data)) return
            dailyRangeSummaryLoaded = true
            dailyRangeSummaryText = qsTr("%1 至 %2：共 %3 天，有记录 %4 天，无记录 %5 天，去重 %6 字，击键 %7 次，错误 %8 次，错误率 %9%，平均耗时 %10ms，总耗时 %11ms")
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.days_in_range))
                .arg(_countDisplay(data.days_with_records))
                .arg(_countDisplay(data.days_without_records))
                .arg(_countDisplay(data.distinct_chars))
                .arg(_countDisplay(data.total_keystrokes))
                .arg(_countDisplay(data.total_errors))
                .arg(_rateDisplay(data.error_rate))
                .arg(_msDisplay(data.avg_ms))
                .arg(_msDisplay(data.total_ms))
            dailyRangeSummaryStatusText = qsTr("区间汇总已更新（只读聚合，不写库、不记账、不记回执）")
        }
        function onCharStatsDailyRangeSummaryFailed(message) {
            root.dailyRangeSummaryBusy = false
            dailyRangeSummaryLoaded = false
            dailyRangeSummaryText = ""
            dailyRangeSummaryStatusText = qsTr("区间汇总失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRangeSummaryExported(data) {
            root.dailyRangeSummaryBusy = false
            if (!_isEntry(data)) return
            dailyRangeSummaryStatusText = qsTr("区间汇总已导出：%1（%2 至 %3，只读聚合，不写库、不记账、不记回执）").arg(_textValue(data.path)).arg(_textValue(data.start_day)).arg(_textValue(data.end_day))
        }
        function onCharStatsDailyRangeSummaryExportFailed(message) {
            root.dailyRangeSummaryBusy = false
            dailyRangeSummaryStatusText = qsTr("区间汇总导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRangeRankingLoaded(data) {
            root.dailyRangeRankingBusy = false
            if (!_isEntry(data)) return
            dailyRangeRankingMinCountShown = dailyRangeRankingMinCountSpinBox.value
            var totals = _isEntry(data.totals) ? data.totals : {}
            dailyRangeRankingTotalsText = qsTr("%1 至 %2：共 %3 字，%4 次击键，%5 次错误，错误率 %6%，平均耗时 %7ms（有记录 %8 天），总耗时 %9ms")
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(totals.distinct_chars))
                .arg(_countDisplay(totals.total_keystrokes))
                .arg(_countDisplay(totals.total_errors))
                .arg(_rateDisplay(totals.error_rate))
                .arg(_msDisplay(totals.avg_ms))
                .arg(_countDisplay(data.days_with_records))
                .arg(_msDisplay(totals.total_ms))
            dailyRangeRankingWeakestEntries = _cleanEntries(data.weakest_by_error_rate, 500)
            dailyRangeRankingSlowestEntries = _cleanEntries(data.slowest_by_avg_ms, 500)
            dailyRangeRankingMostEntries = _cleanEntries(data.most_practiced, 500)
            dailyRangeRankingWeakestText = _formatDailyRangeRankingEntries(data.weakest_by_error_rate, "error")
            dailyRangeRankingSlowestText = _formatDailyRangeRankingEntries(data.slowest_by_avg_ms, "slow")
            dailyRangeRankingMostText = _formatDailyRangeRankingEntries(data.most_practiced, "count")
            var buckets = _isEntry(data.error_rate_buckets) ? data.error_rate_buckets : {}
            dailyRangeRankingBucketsText = _countDisplay(buckets.zero) + " / " + _countDisplay(buckets.low)
                + " / " + _countDisplay(buckets.medium) + " / " + _countDisplay(buckets.high)
            dailyRangeRankingLoaded = true
            dailyRangeRankingStatusText = qsTr("区间单字榜单已生成（只读，未改库）")
        }
        function onCharStatsDailyRangeRankingFailed(message) {
            root.dailyRangeRankingBusy = false
            dailyRangeRankingLoaded = false
            dailyRangeRankingWeakestEntries = []
            dailyRangeRankingSlowestEntries = []
            dailyRangeRankingMostEntries = []
            dailyRangeRankingStatusText = qsTr("区间单字榜单生成失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRangeRankingExported(data) {
            root.dailyRangeRankingBusy = false
            if (!_isEntry(data)) return
            dailyRangeRankingStatusText = qsTr("区间单字榜单已导出：%1（%2 至 %3，榜单 %4 条，最低 %5 次）")
                .arg(_textValue(data.path))
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.top_n))
                .arg(_countDisplay(data.min_count))
        }
        function onCharStatsDailyRangeRankingExportFailed(message) {
            root.dailyRangeRankingBusy = false
            dailyRangeRankingStatusText = qsTr("区间单字榜单导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRangeComparisonLoaded(data) {
            root.dailyRangeComparisonBusy = false
            if (!_isEntry(data)) return
            dailyRangeComparisonMinCountShown = dailyRangeComparisonMinCountSpinBox.value
            var base = _isEntry(data.base) ? data.base : {}
            var compare = _isEntry(data.compare) ? data.compare : {}
            var delta = _isEntry(data.totals_delta) ? data.totals_delta : {}
            dailyRangeComparisonBaseText = qsTr("基准 %1 至 %2：共 %3 天，有记录 %4 天，去重 %5 字，击键 %6 次，错误 %7 次，错误率 %8%，平均耗时 %9ms，总耗时 %10ms")
                .arg(base.start_day || "")
                .arg(base.end_day || "")
                .arg(_countDisplay(base.days_in_range))
                .arg(_countDisplay(base.days_with_records))
                .arg(_countDisplay(base.distinct_chars))
                .arg(_countDisplay(base.total_keystrokes))
                .arg(_countDisplay(base.total_errors))
                .arg(_rateDisplay(base.error_rate))
                .arg(_msDisplay(base.avg_ms))
                .arg(_msDisplay(base.total_ms))
            dailyRangeComparisonCompareText = qsTr("对比 %1 至 %2：共 %3 天，有记录 %4 天，去重 %5 字，击键 %6 次，错误 %7 次，错误率 %8%，平均耗时 %9ms，总耗时 %10ms")
                .arg(compare.start_day || "")
                .arg(compare.end_day || "")
                .arg(_countDisplay(compare.days_in_range))
                .arg(_countDisplay(compare.days_with_records))
                .arg(_countDisplay(compare.distinct_chars))
                .arg(_countDisplay(compare.total_keystrokes))
                .arg(_countDisplay(compare.total_errors))
                .arg(_rateDisplay(compare.error_rate))
                .arg(_msDisplay(compare.avg_ms))
                .arg(_msDisplay(compare.total_ms))
            var deltaKeysValue = _signedDisplay(delta.total_keystrokes, 1000000000000)
            var deltaKeys = deltaKeysValue >= 0 ? "+" + deltaKeysValue : "" + deltaKeysValue
            var deltaErrorsValue = _signedDisplay(delta.total_errors, 1000000000000)
            var deltaErrors = deltaErrorsValue >= 0 ? "+" + deltaErrorsValue : "" + deltaErrorsValue
            var deltaCharsValue = _signedDisplay(delta.distinct_chars, 1000000000000)
            var deltaChars = deltaCharsValue >= 0 ? "+" + deltaCharsValue : "" + deltaCharsValue
            var deltaRateValue = _signedDisplay(delta.error_rate_pp, 100)
            var deltaRate = deltaRateValue >= 0 ? "+" + deltaRateValue : "" + deltaRateValue
            var deltaAvgValue = _signedDisplay(delta.avg_ms, 1000000000000000)
            var deltaAvg = deltaAvgValue >= 0 ? "+" + deltaAvgValue : "" + deltaAvgValue
            var deltaTotalValue = _signedDisplay(delta.total_ms, 1000000000000000)
            var deltaTotal = deltaTotalValue >= 0 ? "+" + deltaTotalValue : "" + deltaTotalValue
            dailyRangeComparisonDeltaText = qsTr("总量差（对比 − 基准）：去重 %1 字，击键 %2 次，错误 %3 次，错误率 %4 百分点，平均耗时 %5ms，总耗时 %6ms")
                .arg(deltaChars)
                .arg(deltaKeys)
                .arg(deltaErrors)
                .arg(deltaRate)
                .arg(deltaAvg)
                .arg(deltaTotal)
            dailyRangeComparisonImprovedText = _formatDailyRangeComparisonEntries(data.most_improved)
            dailyRangeComparisonWorsenedText = _formatDailyRangeComparisonEntries(data.most_worsened)
            dailyRangeComparisonImprovedEntries = _cleanEntries(data.most_improved, 500)
            dailyRangeComparisonWorsenedEntries = _cleanEntries(data.most_worsened, 500)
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
            dailyRangeComparisonStatusText = qsTr("区间对比失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyRangeComparisonExported(data) {
            root.dailyRangeComparisonBusy = false
            if (!_isEntry(data)) return
            dailyRangeComparisonStatusText = qsTr("区间对比已导出：%1（基准 %2 至 %3，对比 %4 至 %5，榜单 %6 条，最低 %7 次）")
                .arg(_textValue(data.path))
                .arg(_textValue(data.base_start_day))
                .arg(_textValue(data.base_end_day))
                .arg(_textValue(data.compare_start_day))
                .arg(_textValue(data.compare_end_day))
                .arg(_countDisplay(data.top_n))
                .arg(_countDisplay(data.min_count))
        }
        function onCharStatsDailyRangeComparisonExportFailed(message) {
            root.dailyRangeComparisonBusy = false
            dailyRangeComparisonStatusText = qsTr("区间对比导出失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyCharHistoryLoaded(data) {
            root.dailyCharHistoryBusy = false
            if (!_isEntry(data)) return
            var totals = _isEntry(data.totals) ? data.totals : {}
            dailyCharHistoryTotalsText = qsTr("“%1” %2 至 %3：共 %4 天，有记录 %5 天，无记录 %6 天，首记 %7，末记 %8，击键 %9 次，错误 %10 次，错误率 %11%，平均耗时 %12ms，总耗时 %13ms")
                .arg(_textValue(data.char))
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.days_in_range))
                .arg(_countDisplay(data.days_with_records))
                .arg(_countDisplay(data.days_without_records))
                .arg(_textValue(data.first_record_day) || qsTr("无"))
                .arg(_textValue(data.last_record_day) || qsTr("无"))
                .arg(_countDisplay(totals.total_keystrokes))
                .arg(_countDisplay(totals.total_errors))
                .arg(_rateDisplay(totals.error_rate))
                .arg(_msDisplay(totals.avg_ms))
                .arg(_msDisplay(totals.total_ms))
            dailyCharHistorySeriesText = _formatDailyCharHistorySeries(data.series)
            dailyCharHistorySeries = _cleanEntries(data.series, 366)
            dailyCharHistoryLoaded = true
            dailyCharHistoryStatusText = qsTr("单字轨迹已生成（只读，未改库）")
        }
        function onCharStatsDailyCharHistoryFailed(message) {
            root.dailyCharHistoryBusy = false
            dailyCharHistoryLoaded = false
            dailyCharHistoryTotalsText = ""
            dailyCharHistorySeriesText = ""
            dailyCharHistorySeries = []
            dailyCharHistoryStatusText = qsTr("单字轨迹失败：%1").arg(_textValue(message))
        }
        function onCharStatsDailyCharHistoryExported(data) {
            root.dailyCharHistoryBusy = false
            if (!_isEntry(data)) return
            dailyCharHistoryStatusText = qsTr("单字轨迹已导出：%1（“%2” %3 至 %4，共 %5 天，有记录 %6 天，击键 %7 次）")
                .arg(_textValue(data.path))
                .arg(_textValue(data.char))
                .arg(_textValue(data.start_day))
                .arg(_textValue(data.end_day))
                .arg(_countDisplay(data.days_in_range))
                .arg(_countDisplay(data.days_with_records))
                .arg(_countDisplay(data.total_keystrokes))
        }
        function onCharStatsDailyCharHistoryExportFailed(message) {
            root.dailyCharHistoryBusy = false
            dailyCharHistoryStatusText = qsTr("单字轨迹导出失败：%1").arg(_textValue(message))
        }
    }
}
