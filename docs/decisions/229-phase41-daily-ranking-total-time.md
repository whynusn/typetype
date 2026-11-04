# ADR-229: Phase 41-part1——按日单字榜单总耗时字段

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 38–40 已把 total_ms 补齐到按日趋势单日项（ADR-223）、
区间汇总（ADR-225）、区间榜单 totals 与双区间对比 totals_delta
（ADR-227），唯独单日榜单 build_daily_char_ranking 的 totals
仍缺它。同均速不同总投入的两天在单日榜单平均耗时上同高，
却无法从榜单本身读出“该日总共花了多久”——只能回趋势单日项
或回两日的日行心算。领域上该量已存在：函数内部已算出当日
total_ms（用于算 avg_ms）却在返回 totals 前丢弃——与 Phase 38
之前趋势单日项、Phase 39 之前区间汇总的缺口完全同款。
Service / CLI / Adapter / 设置页展示行全部直通单日榜单 dict，
故补一个加法字段即可端到端落地，无需新接口。

本轮把该最后一处缺口立项定义并落地：单日榜单 totals 新增
total_ms；Adapter 单日榜单导出校验同步纳管；设置页单日榜单
展示行末尾追加总耗时。CLI daily-ranking 直接透传领域 dict，
自动同口径，无新命令与参数。

## 决策

- 领域口径：build_daily_char_ranking 返回的 totals 新增
  "total_ms" = round(当日 total_ms 原值加总, 1)——与趋势单日项
  （ADR-223）同款“原值加总 1 位小数”立场，不由 avg_ms ×
  total_keystrokes 反推（avg_ms 已取整 1 位，反推会引入误差，
  测试以 3 次、100.04ms 的鉴别例锁死该立场：反推 99.9ms，
  原值加总 100.0ms）；其余 totals 项（三榜 / 分桶口径原样不动；
  空日 total_ms 为 0.0；他日行不计入；totals 不受 min_count
  影响，仍反映该日全量（未达标字不进榜、但其总耗时仍计入
  totals，与 Phase 9-part3 同款）。
- 展示口径：设置页单日榜单展示行末尾追加“，总耗时 %7ms”
  （.arg(totals.total_ms)，接在“平均耗时 %6ms”之后）。既有
  六项顺序与文案原样不动，只作加法追加，不改展示区结构与门控。
- 导出校验：Adapter exportDailyCharRanking 在写盘前校验
  float(ranking["totals"]["total_ms"])——缺失或非数值字段的
  损坏载体走 exportFailed、零写盘、不发 exported（与区间榜单 /
  对比导出校验同款，见 ADR-227）；正常 Service 载体恒含该字段，
  故正常导出不受影响。单日榜单导出此前无校验元组，本轮只纳管
  total_ms 一个字段，不借机给其余字段加校验。
- 门禁演进（有意改动，非悄悄漂移）：Phase 9-part1 单日榜单
  全等断言与空日全等断言、Phase 9 收口的查看 → 导出往返全等
  断言同步纳入 total_ms（有值例分别为 7900.0、7000.0，空日
  0.0）。除上述三处文件外，Phase 9 / 10 / 14 / 18 旧断言原样
  不动（它们只断言单字段，加法字段不破坏）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改区间汇总、区间榜单、双区间对比、单字轨迹 totals：它们
  自 Phase 39 / 40 / 36 起已含 total_ms，本轮不重定义其口径。
- 不改 Service / Bridge / CLI 的接口与榜单算法：日期过滤、
  flush 语义、只读不记账、导出重新聚合全部复用 ADR-155 /
  ADR-156，本轮只给单日榜单 totals 加一个加法字段。
- 不给单日榜单加 min_count 之外的门槛、不加周 / 月快捷区间、
  不加确认对话框（单日榜单是只读查看，没有写库副作用需要
  二次确认）。
- 不做多设备水位同步：单日榜单是纯本机只读聚合，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase41_part1_daily_ranking_total_time.py`
  10 项（领域 4 项、Service + CLI 2 项、Adapter 导出与 QML 3 项、
  ADR 门禁 1 项）与既有 Phase 9-part1、Phase 9 收口、Phase 10
  榜单柱状图、Phase 14-part1、Phase 9 榜单导出相关组合计 68 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2913 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全在基线 34 个节点内，新增失败为 0（其中
  test_every_scenario_passes 在基线中为 ERROR、本轮为 FAILED，
  属同一基线节点的 outcome 波动，非新增节点；另 5 个基线节点
  本轮通过，属基线节点的环境波动）。

## 后续

- Phase 41-part1 完成；Phase 41 收口候选：把本轮不变量固化为
  收口门禁并宣告 Phase 41 完成（领域 + Service + CLI + Adapter +
  QML 五路同口径：同均速不同总投入的两天在单日榜单总耗时上
  不再同高、原值加总 1 位小数非平均值反推、空日 0.0、他日行
  不计入、totals 不受 min_count 影响、查看 → 导出往返同源、
  损坏载体导出失败零写盘、展示行既有顺序不动只追加总耗时）。
- 至此，按日链路全部 totals 口径（趋势单日项、单日榜单、区间
  汇总、区间榜单、双区间对比、单字轨迹）均已下发 total_ms，
  total_ms 缺口系列收齐；多设备水位同步与 52dazi 官方格式仍为
  后续候选，仍待用户决策。
