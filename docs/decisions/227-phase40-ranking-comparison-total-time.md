# ADR-227: Phase 40-part1——按日明细区间榜单与双区间对比总耗时字段

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 39 收口后，按日趋势五图齐全、区间汇总十一项齐全，但 ADR-225 /
ADR-226 明确留给后续的候选仍在：区间榜单 totals 与双区间对比
totals_delta 没有 total_ms。同均速不同总投入的两个区间在榜单 totals
的平均耗时上同高、在对比 totals_delta 的平均耗时差上为 0，却无法从
榜单 / 对比本身读出“该区间总共花了多久”与“对比区间比基准少花了多久”
——只能回区间汇总或回两区间汇总的 total_ms 心算差值。领域上两个
量都已存在：榜单 totals 复用 build_daily_range_summary（其 total_ms
自 Phase 39 起已下发），对比函数内部已算出两区间总耗时（用于算
avg_ms）却在返回 totals_delta 前丢弃——与 Phase 39-part1 之前区间汇总
的缺口完全同款。Service / Adapter / CLI / 设置页展示行全部直通
榜单 / 对比 dict，故补两个加法字段即可端到端落地，无需新接口。

本轮把该候选立项定义并落地：榜单 totals 新增 total_ms，对比
totals_delta 新增 total_ms；Adapter 两路导出校验同步纳管；设置页
榜单展示行、对比基准 / 对比行与总量差行末尾追加总耗时。CLI
daily-range-ranking 与 daily-range-comparison 直接透传领域 dict，
自动同口径，无新命令与参数。

## 决策

- 榜单口径：build_daily_range_ranking 返回的 totals 新增
  "total_ms" = summary["total_ms"]——即 build_daily_range_summary
  已取整 1 位的区间原值加总，直取不重算、不由 avg_ms ×
  total_keystrokes 反推（与 ADR-225 同款立场）；其余榜单项
  （distinct_chars / total_keystrokes / total_errors / error_rate /
  avg_ms）与三榜 / 分桶口径原样不动；空区间 total_ms 为 0.0；
  区间外行不计入；totals 不受 min_count 影响，仍反映区间全量
  （未达标字不进榜、但其总耗时仍计入 totals，与 Phase 27-part1
  同款）。
- 对比口径：build_daily_range_comparison 返回的 totals_delta
  新增 "total_ms" = round(对比区间未舍入总耗时 − 基准区间未舍入
  总耗时, 1)——与 error_rate_pp / avg_ms 同款“未舍入差再取整”
  立场，不是两区间已取整 total_ms 之差（极端舍入下两者可差
  0.1，测试以 0.05 对 0.1 的鉴别例锁死该立场）；对比区间总投入
  少于基准时差值为负，带符号展示；空区间差为 0.0；两区间各自
  的 base / compare 汇总自 Phase 39 起已含 total_ms，本轮不改
  它们；其余 totals_delta 项与变化榜口径原样不动。
- 展示口径：设置页榜单展示行末尾追加“，总耗时 %9ms”
  （.arg(totals.total_ms)，接在“有记录 %8 天”括号之后）；
  对比基准 / 对比行末尾各追加“，总耗时 %10ms”
  （.arg(base.total_ms) / .arg(compare.total_ms)，接在平均耗时
  %9ms 之后）；总量差行末尾追加“，总耗时 %6ms”
  （.arg(deltaTotal)，带符号：非负加 "+"，与击键 / 错误 /
  字数 / 百分点 / 平均耗时差同款符号规则）。既有各项顺序与文案
  原样不动，只作加法追加，不改展示区结构与门控。
- 导出校验：Adapter exportDailyRangeRanking 的损坏校验元组新增
  float(totals["total_ms"])；exportDailyRangeComparison 的损坏
  校验元组新增 float(comparison["totals_delta"]["total_ms"])——
  缺失或非数值字段的损坏载体走 exportFailed、零写盘、不清空
  已展示榜单 / 对比（与 Phase 26 / Phase 39 的导出失败隔离同款）；
  正常 Service 载体恒含该字段，故正常导出不受影响。
- 门禁演进（有意改动，非悄悄漂移）：Phase 27-part1 空区间榜单
  全等断言、Phase 28-part1 空区间对比与有值对比全等断言、
  Phase 28-part2 与 Phase 28 收口的有值对比全等断言、Phase 32
  收口的对比差值全等断言同步纳入 total_ms（空区间 0.0；有值例
  分别为 +500.0、−1500.0、−5000.0、0.0）；Phase 39 收口的
  “榜单 / 对比 totals 不动”断言同步改为六项全等断言——该“不动”
  属 Phase 39 收口时的状态，Phase 40 起两者跟随下发。除上述六处
  文件外，Phase 27 / 28 / 32 旧断言原样不动（它们只断言单字段，
  加法字段不破坏）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改区间汇总本体与单字轨迹 totals：它们自 Phase 39 / Phase 36
  起已含 total_ms，本轮不重定义其口径。
- 不改 Service / Bridge / CLI 的接口与区间算法：区间起止、flush
  语义、只读不记账、导出重新聚合全部复用 ADR-198 / ADR-201 /
  ADR-199 / ADR-202，本轮只给榜单 totals 与对比 totals_delta
  各加一个加法字段。
- 不给榜单 / 对比加 min_count 之外的门槛、不加周 / 月快捷区间、
  不加确认对话框（榜单 / 对比是只读查看，没有写库副作用需要
  二次确认）。
- 不做多设备水位同步：榜单 / 对比是纯本机只读聚合，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase40_part1_ranking_comparison_total_time.py`
  13 项（领域榜单 3 项、领域对比 4 项、Service + CLI 2 项、
  Adapter 导出与 QML 3 项、ADR 门禁 1 项）与既有
  Phase 27-part1、Phase 27-part2、Phase 27 收口、Phase 28-part1、
  Phase 28-part2、Phase 28 收口、Phase 32-part1、Phase 32 收口、
  Phase 39-part1、Phase 39 收口
  组合计（见提交信息）全过；改动文件 ruff format 通过，ruff check
  告警数与 HEAD 一致（4 项，均为改动行之外的既有 TRY004 /
  BLE001 / S112，本轮改动行无新增告警）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2882 通过 / 28 失败 / 6 错误，失败与错误节点共 34 个，
  按测试身份与基线 34 个节点完全一致，新增失败为 0（较
  Phase 39 收口恰好 +13，即本轮新测试；另注意本轮基线节点
  全部失败，而 Phase 39 收口时有 5 个基线节点通过——属基线
  节点的环境波动，非本轮回归，节点身份未变）。

## 后续

- Phase 40-part1 完成；Phase 40 收口候选：把本轮不变量固化为
  收口门禁并宣告 Phase 40 完成（领域 + Service + CLI + Adapter +
  QML 五路同口径：同均速不同总投入的两区间在榜单总耗时上不再
  同高、在对比总耗时差上不再为 0、未舍入差再取整、空区间 0.0、
  区间外行不计入、totals 不受 min_count 影响、查看 → 导出往返
  同源、损坏载体导出失败零写盘、展示行既有顺序不动只追加总耗时）。
- 多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
