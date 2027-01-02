# ADR-233: Phase 43-part1——区间单字榜单条目总耗时字段

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 39–42 已把 total_ms 补齐到全部 totals 口径（区间汇总、
区间榜单 totals、双区间对比 totals_delta、单日榜单 totals、
累计报告 totals），但区间单字榜单的条目本身仍缺它。
build_daily_range_ranking 跨日聚合时已算出每字区间 total_ms，
却只在 totals 里用它，榜单条目公开（_public）时丢弃——与
totals 缺口完全同款，只是位置从 totals 移到了条目：同均速
不同总投入的两字（例如 10 次 × 100ms 与 5 次 × 100ms）在
条目平均耗时上同高，却无法从条目本身读出“这个字在区间内
总共花了多久”——只能回 totals 心算，或回各日行心算。
Service / CLI / Adapter / 设置页榜单卡全部直通榜单 dict，
故补一个加法字段即可端到端落地，无需新接口。

本轮把这一处同款缺口立项定义并落地：区间榜单三榜条目新增
totalMs；Adapter 区间榜单导出校验同步纳管；设置页区间榜单
三档文本行末尾追加条目总耗时。CLI daily-range-ranking 直接
透传领域 dict，自动同口径，无新命令与参数。

## 决策

- 领域口径：build_daily_range_ranking 返回的三榜条目新增
  "totalMs" = round（该字区间内 total_ms 原值加总，1）——与
  totals total_ms 同款“原值加总 1 位小数”立场，不由 avgMs ×
  charCount 反推（avgMs 已取整 1 位，反推会引入误差，测试
  以三日各 100.04ms、共 6 次的鉴别例锁死该立场：反推 300.0ms，
  原值加总 300.1ms）；其余条目字段、排序、分桶、totals 口径
  原样不动；空区间三榜为空，无条目可言；条目仍不含 day /
  minMs / maxMs（跨日聚合后单日极值无意义，本轮不借机加回）。
- 展示口径：设置页 _formatDailyRangeRankingEntries 三档文案
  末尾追加“，总耗时 %ms”（.totalMs，接在次数之后）。既有
  三档顺序与文案原样不动，只作加法追加，不改展示区结构与
  门控，不改三张柱状图（柱状图按 metricField 取值，加法字段
  不影响其取值）。
- 导出校验：Adapter exportDailyRangeRanking 在写盘前校验
  三榜每条 float(entry["totalMs"])——缺失或非数值字段的损坏
  载体走 exportFailed、零写盘、不发 exported（与 totals
  total_ms 校验同款，见 ADR-227）；正常 Service 载体恒含该
  字段，故正常导出不受影响。本轮只纳管 totalMs 一个字段，
  不借机给其余条目字段加校验。
- 门禁演进（有意改动，非悄悄漂移）：Phase 27-part1 区间榜单
  跨日聚合全等断言同步纳入 totalMs（“的”15 次、2500 +
  1000ms 聚合为 3500.0）。除该处外，Phase 27 其余旧断言原样
  不动（它们只断言单字段或字序，加法字段不破坏）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改双区间对比条目：对比条目 base / compare 两端总耗时
  属后续候选，本轮不顺带扩围——对比条目已有两端平均耗时与
  差值，口径与榜单条目不同，需单独立项定义。
- 不改累计报告与单日榜单条目：CharStat / DailyCharStat.to_dict
  口径不动——那是实体级序列化，改动会波及快照与全部榜单
  消费者，须单独评估，不在本轮以“顺带”方式改动。
- 不改排序、分桶、min_count、totals 口径：条目总耗时是只读
  加法字段，不参与排序键与达标判定。
- 不做多设备水位同步：榜单是纯本机只读聚合，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增
  失败为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase43_part1_range_ranking_entry_total_time.py`
  10 项（领域 4 项、Service + CLI 2 项、Adapter 导出与损坏
  校验 2 项、QML 与 ADR 门禁 2 项）与既有 Phase 27-part1、
  Phase 27-part2、Phase 27 收口、Phase 40-part1、Phase 40 收口
  组合计 78 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2964 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线
  节点本轮通过，属环境波动，与 Phase 41 / 42 同款；其中
  test_every_scenario_passes 由基线 ERROR 变为 FAILED，但根因
  同为 ui_probe 场景装配 InvalidURL 环境问题，与本轮改动无关，
  且 test_scenario 另一基线节点本轮通过）。

## 后续

- Phase 43-part1 完成；Phase 43 收口候选：把本轮不变量固化为
  收口门禁并宣告 Phase 43 完成（领域 + Service + CLI + Adapter +
  QML 五路同口径：同均速不同总投入的两字在条目总耗时上
  不再同高、原值加总 1 位小数非平均值反推、三榜条目键集恰
  六项且不含单日极值、查看 → 导出往返同源、损坏条目导出
  失败零写盘、展示行既有顺序不动只追加总耗时）。
- 至此，区间榜单 totals 与条目均已下发总耗时；双区间对比
  条目两端总耗时、累计报告与单日榜单条目总耗时仍为后续
  候选，需单独立项；多设备水位同步与 52dazi 官方格式仍为
  后续候选，仍待用户决策。
