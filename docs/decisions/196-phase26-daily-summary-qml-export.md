# ADR-196: Phase 26-part1——按日明细区间汇总设置页导出

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 25 收口（ADR-195）后，区间汇总在 CLI 与设置页双入口完整，
但两者不对称：CLI daily-summary 有 --out（ADR-193），设置页区间
汇总卡（ADR-194）只有“查看区间汇总”，没有导出。用户在设置页
看到汇总后仍须切 CLI 才能把同一份汇总存档，与账本卡（ADR-173）
与回执卡（ADR-177）“查看 + 导出”同卡的既有模式不一致。本轮
只补这一环：把 CLI --out 接到设置页，不新增统计口径、不改
载体 / 合并 / 账本 / 回执，不碰多设备水位与 52dazi 官方格式。

## 决策

- Adapter 新增 exportDailyRangeSummary(start_day, end_day, path)
  与 exported / exportFailed 两路信号（同款账本 / 回执导出模式）：
  直通 CharStatsService.daily_range_summary，不复用上次查看的
  payload——导出时重新先 flush 再聚合，故导出文件与刚查看的
  汇总同为当前权威值，会话内新击键落库后导出的是新值不是旧值。
- Bridge 转发两路信号，提供 exportCharStatsDailyRangeSummary
  对话框槽（AcceptSave、缺省 char-stats-daily-range-summary.json）
  与 exportCharStatsDailyRangeSummaryTo 直写槽（供测试与程序化调用）。
- 设置页区间汇总卡内新增“导出区间汇总”按钮（与查看按钮同行，
  用卡内起止日期框的值调对话框槽）；Connections 新增 Exported /
  ExportFailed 处理器：成功与失败都只改状态行，不清空已展示的
  汇总行与 loaded 标记（导出失败隔离，同款账本 / 回执模式）。
- 导出只读：不写库、不记账、不记回执、不推进任何水位；无服务、
  区间非法或写盘失败时发 exportFailed、不写盘、不发 exported；
  无日仓时 Service 退化为零汇总，仍导出成功（不是失败）。
- 文件内容即汇总 dict，与 CLI daily-summary --out 逐项一致
  （区间天数、有 / 无记录天数、跨日去重字数、击键总量、错误数、
  错误率与平均耗时，1 位小数口径同 ADR-193）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 Service / 纯领域 / CLI：汇总口径、flush 语义与 --out
  一行未动；不给汇总加周 / 月聚合、最好 / 最差日等新口径。
- 不给汇总加确认对话框：导出是只读写盘，没有写库副作用需要
  二次确认（同款查看卡的“查看不设确认”理由）。
- 不做多设备水位同步：导出的是纯本机区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 tests/test_phase26_part1_daily_summary_qml_export.py
  10 项（Adapter 导出 7 项 + QML / Bridge 静态接线 3 项）。
- 相关既有组（Phase 25-part1、Phase 25-part2、Phase 25 收口）与
  新组合计 43 项全过（part1 14 + part2 8 + Phase 25 收口 11 +
  本轮 10）。
- 改动文件 ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：26 failed / 2540 passed / 3 errors（较 Phase 25 收口恰好
  +10，即本轮新测试）；失败与错误节点共 29 个，按节点身份全部
  落在基线 34 个节点之内，新增失败 0；另有 5 个基线节点本轮通过。
  其中 test_every_scenario_passes 在基线中为 ERROR、本轮为 FAILED，
  属同一节点的结果形态变化：失败根因为应用装配 InvalidURL
  环境性错误，与本轮改动无关（同款 ADR-195 已注记的形态变化）。

## 后续

- Phase 26-part1 完成；“区间汇总”至此在设置页查看与导出双全，
  与账本卡 / 回执卡的“查看 + 导出”模式对齐。下一次汇总口径
  或导出文件格式漂移时，报红的是本轮测试而不是悄悄写错文件。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项；
  Phase 26 的收口门禁属后续轮次候选。
