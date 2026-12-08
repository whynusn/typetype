# ADR-235: Phase 44-part1——双区间对比条目两端总耗时字段

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 39–43 已把 total_ms 补齐到全部 totals 口径与区间单字榜单
条目，但双区间对比的变化榜条目仍缺它——这是 ADR-233 明确
留下的后续候选，本轮单独立项，不顺带扩围。
build_daily_range_comparison 聚合时已算出每字在两区间各自的
total_ms，却只在 base / compare 汇总与 totals_delta 里用它，
变化榜条目公开（_public）时丢弃——与区间榜单条目缺口完全
同款，只是位置从单区间榜单移到了双区间对比条目，且是两端
各缺一个：同均速不同总投入的两端（例如基准 10 次 × 200ms
与对比 20 次 × 200ms，两端平均耗时同为 200ms）在条目上同高，
却无法从条目本身读出“这个字基准花了多久、对比花了多久”——
只能回两区间汇总心算，而汇总是全字总量，不是单字量。
Service / CLI / Adapter / 设置页变化榜卡全部直通对比 dict，
故补两个加法字段即可端到端落地，无需新接口。

本轮把这一处同款缺口立项定义并落地：变化榜两榜条目新增
baseTotalMs / compareTotalMs；Adapter 对比导出校验同步纳管；
设置页变化榜文本行末尾追加两端总耗时。CLI
daily-range-comparison 直接透传领域 dict，自动同口径，无新
命令与参数。

## 决策

- 领域口径：build_daily_range_comparison 返回的两榜条目新增
  "baseTotalMs" = round（该字基准区间内 total_ms 原值加总，1）
  与 "compareTotalMs" = round（该字对比区间内 total_ms 原值
  加总，1）——与 totals total_ms 同款“原值加总 1 位小数”立场，
  不由 avgMs × 次数反推（avgMs 已取整 1 位，反推会引入误差，
  测试以两区间各两日、各 100.04ms、共 6 次的鉴别例锁死该立场：
  反推 199.8ms，原值加总 200.1ms）；其余条目字段、排序、
  分桶、min_count 双侧达标、totals 口径原样不动；空区间两榜
  为空，无条目可言；条目键集自此恰十一项。
- 展示口径：设置页 _formatDailyRangeComparisonEntries 文案
  括号内末尾追加“，基准总耗时 %ms / 对比总耗时 %ms”
  （e.baseTotalMs / e.compareTotalMs，接在两端次数之后）。
  既有顺序与文案原样不动，只作加法追加，不改展示区结构与
  门控，不改变化发散图（发散图只读错误率与差值，加法字段
  不影响其取值）。
- 导出校验：Adapter exportDailyRangeComparison 在写盘前校验
  两榜每条 float(entry["baseTotalMs"]) 与
  float(entry["compareTotalMs"])——缺失或非数值字段的损坏
  载体走 exportFailed、零写盘、不发 exported（与 totals
  total_ms 校验同款，见 ADR-227）；正常 Service 载体恒含该
  字段，故正常导出不受影响。本轮只纳管两端总耗时两个字段，
  不借机给其余条目字段加校验。
- 门禁演进（有意改动，非悄悄漂移）：Phase 28-part1 变化榜
  条目全等断言同步纳入两端总耗时（“的”基准 2000.0ms /
  对比 2000.0ms）。除该处外，Phase 28 其余旧断言原样不动
  （它们只断言单字段或字序，加法字段不破坏）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不新增 deltaTotalMs：两端值已下发，条目总耗时差可由两端
  相减得出，且 totals_delta 已有区间总耗时差；本轮口径是
  “两端总耗时”，不是“三值（两端 + 差）”，不借机扩围。
- 不改排序、分桶、min_count、totals 口径：两端总耗时是只读
  加法字段，不参与排序键与达标判定。
- 不改累计报告与单日榜单条目：CharStat / DailyCharStat.to_dict
  口径不动——那是实体级序列化，改动会波及快照与全部榜单
  消费者，须单独评估，不在本轮以“顺带”方式改动。
- 不改变化发散图：发散图只画错误率变化，加法字段不进图。
- 不做多设备水位同步：对比是纯本机只读聚合，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增
  失败为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase44_part1_range_comparison_entry_total_time.py`
  11 项（领域 5 项、Service + CLI 2 项、Adapter 导出与损坏
  校验 2 项、QML 与 ADR 门禁 2 项）与既有 Phase 28-part1、
  Phase 28-part2、Phase 28 收口、Phase 32-part1、Phase 32 收口、
  Phase 40-part1、Phase 40 收口组合计 99 项全过；改动文件 ruff check /
  format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2992 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线
  节点本轮通过，属环境波动，与 Phase 43 同款；其中
  test_every_scenario_passes 由基线 ERROR 变为 FAILED，但根因
  同为 ui_probe 场景装配 InvalidURL 环境问题，与本轮改动无关）。

## 后续

- Phase 44-part1 完成；Phase 44 收口候选：把本轮不变量固化为
  收口门禁并宣告 Phase 44 完成（领域 + Service + CLI + Adapter +
  QML 五路同口径：同均速不同总投入的两端在条目总耗时上
  不再同高、原值加总 1 位小数非平均值反推、两榜条目键集恰
  十一项且不含条目总耗时差、查看 → 导出往返同源、损坏条目
  导出失败零写盘、展示行既有顺序不动只追加两端总耗时）。
- 至此，区间榜单 totals 与条目、双区间对比 totals 与条目均已
  下发总耗时；累计报告与单日榜单条目总耗时仍为后续候选，
  需单独立项；多设备水位同步与 52dazi 官方格式仍为后续候选，
  仍待用户决策。
