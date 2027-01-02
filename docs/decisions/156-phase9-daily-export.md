# ADR-156: Phase 9 第四个里程碑——按日趋势与按日单字榜单的设置页导出（Phase 9-part4）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 9-part2（ADR-154）与 part3（ADR-155）补上了按日趋势与
今日单字榜单的查看入口，但两路都只有“查看”：用户想把某段
时间的趋势或某日的榜单存档、发给另一台设备对照时，仍只能走
CLI `daily --out` / `daily-ranking --out`。Phase 8-part4（ADR-151）
已经为累计报告走过同一条路：同一卡片内加导出按钮、经 Bridge
系统保存对话框、Adapter 写盘、导出失败走专用信号不清空已展示
内容。本轮把该范式原样套到按日两路上，补上 Phase 9 查看链路
的最后一块：查看 → 参数 → 导出。

## 决策

- `CharStatsAdapter.exportDailyTrend(path, days=30)`：与
  `buildDailyTrend` 同一口径、同一区间算法（今天起往前 days
  天，缺省 30，天数 1–365 校验，无记录的天不进列表），先算
  完整趋势 payload（`days / start_day / end_day / day_count`）
  再写盘，写盘格式为 indent=2 的 JSON + 末尾换行。注意与 CLI
  的一处有意差别：CLI `daily --out` 写的是 days 列表本身，
  本方法写的是 QML 侧的完整 payload（含起止日与天数），便于
  存档时一眼看出区间；days 列表本身与 CLI 口径逐项一致，
  测试即以 `service.daily_totals(start, end)` 锁住这一致性。
- `CharStatsAdapter.exportDailyCharRanking(path, day="", top_n=10,
  min_count=5)`：与 `buildDailyCharRanking` 同一口径（day 为空串
  即今天，显式日期须为 YYYY-MM-DD），文件内容即完整榜单
  dict（day / totals / 三榜 / 分桶），与 CLI `daily-ranking --out`
  逐项一致，写盘格式同上。无记录的某日导出空榜、发 exported，
  不是失败——与查看侧“没练不是错误”一致。
- 两路各一对专用信号：趋势 `charStatsDailyTrendExported` /
  `charStatsDailyTrendExportFailed`，榜单
  `charStatsDailyRankingExported` /
  `charStatsDailyRankingExportFailed`。导出失败不复用趋势 /
  榜单的 Failed 信号：那两路的 QML 处理器会置 Loaded 为假、
  清空展示区，导出失败绝不能有此副作用；参数非法、写盘失败
  或无服务时发 exportFailed、不抛异常（QML 路径无 try 接应）。
- `Bridge.exportCharStatsDailyTrend(days)` /
  `exportCharStatsDailyRanking(day, top_n, min_count)` 为系统
  保存对话框槽（AcceptSave / 缺省后缀 json / 缺省文件名
  `char-stats-daily-trend.json` /
  `char-stats-daily-ranking.json`，用户取消不调用 Adapter），
  另有直写路径槽 `exportCharStatsDailyTrendTo` /
  `exportCharStatsDailyRankingTo` 供测试与程序化调用；四路新
  信号全部转发。
- `CharStatsSyncSection.qml` 趋势卡内新增“导出按日趋势 JSON”
  按钮（按天数 SpinBox 值调对话框槽），榜单卡内新增“导出今日
  单字榜单 JSON”按钮（按榜单字数 / 最低次数 SpinBox 值调
  对话框槽，day 传空串即今天）；四路导出信号处理器只改各自
  的状态行，不碰 Loaded 标志与展示区。

## 有意不动（勿当成遗漏补做）

- 不改 `CharStatsService.daily_totals` /
  `daily_char_ranking` 与纯领域按天汇总 / 按日榜单口径一行；
  不改 CLI `daily` / `daily-ranking` 子命令；不改快照 / 增量 /
  恢复 / 水位（导出不改库、不推进水位，同一结果可反复导出）；
  不改 SettingsPage 与 qmldir；不做趋势折线图（ADR-154 同款
  理由：多行文本已满足复盘需求，图表仍属后续候选）；不做远端
  传输与求和式合并；不碰 fork 试算分支与 main 分支；不动三仓
  中的另外两仓。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase9_daily_export.py` 全过：趋势导出
  文件与 `service.daily_totals` 同口径（20 次、4 错、错误率
  20.0%、平均 350.0ms）、30 天窗口排除 40 天前的行、非法天数
  （0 / 366 / 布尔）发 exportFailed 且不写盘、写盘失败与无服务
  发 exportFailed 且不走趋势 Failed 信号；榜单导出文件与
  `service.daily_char_ranking` 逐项一致（三榜为是 / 的 / 我）、
  参数透传（min_count=10 时仅“的”达标而 totals 仍是当日全量）、
  空日导出空榜成功、非法日期 / top_n / min_count 与写盘失败 /
  无服务均发 exportFailed 且不走榜单 Failed 信号；导出前后
  同一聚合结果不变（只读性）；Bridge / Adapter / QML 静态契约
  （信号、槽、接线、对话框样式、按钮、处理器、导出失败不碰
  Loaded、SettingsPage 与 qmldir 未引用新槽名）。
- 相关既有组（Phase 9-part1 日记录 / Phase 9-part2 趋势 /
  Phase 9-part3 榜单 / Phase 8 报告导出）与目标测试合计全过；
  ruff check / format 本轮文件通过。
- 全量测试与基线逐项比对，新增失败为 0（见提交信息）。

## 后续

- Phase 9-part4 完成；Phase 9 查看链路至此完整（记录 → 趋势
  查看 → 榜单查看 → 两路导出）。下一轮按新需求立项（按日趋势
  折线图、远端传输与求和式合并仍未立项，均为候选）；如需宣告
  Phase 9 完成，应另起一轮收口审计（仿 ADR-152），不得以本轮
  导出直接冒充收口。
- 趋势 / 榜单口径变更时，CLI、Adapter 查看与导出、QML 展示
  四路必须同口径，本轮测试即为该一致性的回归锁。
