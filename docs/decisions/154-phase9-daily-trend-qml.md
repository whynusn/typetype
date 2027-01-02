# ADR-154: Phase 9 第二个里程碑——按日趋势 QML 展示（Phase 9-part2）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 9-part1（ADR-153）只解决了“记录”：每次击键同步记入日表，
并给出纯领域按天汇总 `build_daily_totals` 与 CLI `daily` 子命令，
但趋势仍只能走 CLI 看。Phase 8-part2（ADR-140）已确立“报告类
只读聚合接设置页”的范式：Adapter 加两路信号、Bridge 转发信号
并提供槽、同一区块内加卡片与展示区、SettingsPage 与 qmldir
零改动。本轮把同一范式套到按日趋势上，补上设置页的查看入口。

## 决策

- `CharStatsAdapter.buildDailyTrend(days=30)`：区间取“最近 days
  天（含今天）”，即 `[今天 - (days - 1), 今天]`，直通
  `CharStatsService.daily_totals()`（先 flush 再读日表，只读聚合）。
  成功发 `charStatsDailyTrendLoaded`，带 `days`（Service 同口径的
  每日总量列表，按 day 升序）+ `start_day` / `end_day` /
  `day_count`；参数非法或无服务发 `charStatsDailyTrendFailed`，
  不抛异常（QML 路径无 try 接应）。
- 天数校验：须为 int 且 1–365（布尔除外）；QML 参数面板只给
  1–90 的 SpinBox（缺省 30），后端上限 365 留给程序化调用。
  QML 不设日期文本框：日期输入的格式校验、区间校验会把一个
  查看入口变成表单校验入口，而“最近 N 天”已覆盖日常复盘；
  需要任意区间时仍走 CLI `daily --start/--end`。
- 无记录的天不补 0、不进列表：Service 按天汇总只含当日有日行的
  天，QML `_formatDailyTrend` 原样展示该列表、空区间只显示
  “该区间内暂无日记录”。把缺失天补 0 会把“没练”说成
  “练了 0 次”的假数据点，与 ADR-153“累计值不可反推趋势”的
  立场同款——缺失就是缺失，不得伪造。
- `Bridge.buildCharStatsDailyTrend` 二重载槽（无参 / int），
  转发两路信号；`CharStatsSyncSection.qml` 同一区块内新增
  “按日趋势”卡片（天数 SpinBox + 查看按钮）与卡外展示区
  （每日一行：日期、击键、错误、错误率、平均耗时、当日字数）
  及独立状态行；失败只改状态行、不碰已展示的报告区（趋势与
  报告的状态行、展示区、Loaded 标志各自独立，互不清空）。

## 有意不动（勿当成遗漏补做）

- 不改 `CharStatsService.daily_totals` 与纯领域汇总口径；
  不改快照 / 增量 / 恢复 / 水位（日表仍不进快照，见 ADR-153）；
  不改 QML 以外的展示（不做趋势折线图——多行文本已满足
  “某日练了多少、错了多少”的复盘需求，图表属后续候选）；
  不做按日榜单（单字某日错误率）与远端传输、求和式合并；
  不改 SettingsPage 与 qmldir；不碰 fork 试算分支与 main 分支；
  不动三仓中的另外两仓。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase9_daily_trend_qml.py` 全过：
  趋势口径与 Service 同区间结果一致（当日 20 次击键、4 错、
  错误率 20.0%、平均 350.0ms，含错误罚时）、30 天窗口不含
  40 天前的行而 90 天窗口含且按 day 升序、重复生成一致且库
  未改动、空库发空列表、无服务与非法天数（0 / -1 / 366 /
  布尔）发 failed 且无 loaded、Bridge / Adapter / QML 静态契约
  （信号、槽、接线、卡片按钮、处理函数、页面与 qmldir 不变）。
- 相关既有组（Phase 9-part1 日记录 / Phase 8 报告）与目标测试
  合计全过；ruff check / format 本轮文件通过。
- 全量测试与基线逐项比对，新增失败为 0（见提交信息）。

## 后续

- Phase 9-part2 完成；下一轮按新需求立项（按日趋势折线图、
  按日单字榜单、远端传输与求和式合并仍未立项，均为候选）。
- 趋势口径变更时，CLI daily、Adapter 趋势与 QML 展示三路必须
  同口径，本轮测试即为该一致性的回归锁。
