# ADR-225: Phase 39-part1——按日明细区间汇总总耗时字段

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 38 收口后，按日趋势五图齐全，build_daily_totals 单日项全部字段
均已下发并有图；但区间汇总侧仍有一个同款缺口：build_daily_range_summary
本来就在函数内算出 total_ms（用于算 avg_ms），却在返回前丢弃——与
Phase 38-part1 之前 build_daily_totals 的缺口完全同款。同均速的两个区间
（100 次 × 250ms 与 10 次 × 250ms）在平均耗时上同高 250ms，总投入
（25000ms 对 2500ms）却差一个数量级，只能靠击键数与平均值心算；区间汇总
展示行给出击键 / 错误 / 错误率 / 平均耗时，却没有“该区间总共花了多久”
这一项。Service / Adapter / CLI / 设置页展示行全部直通该汇总 dict，故补
一个加法字段即可端到端落地，无需新接口。

本轮把该量补齐：领域区间汇总新增 total_ms，Adapter 导出校验同步纳管，
设置页区间汇总展示行末尾追加总耗时。CLI daily-summary 与 Adapter 查看 /
导出均直接透传汇总 dict，加法字段自动同口径，无需改命令与信号。

## 决策

- 领域口径：build_daily_range_summary 返回项新增 "total_ms" =
  round(区间内全部日行 total_ms 之和, 1)——原值加总，不是
  avg_ms × total_keystrokes 反推（avg_ms 已取整 1 位，反推会引入误差，
  与 ADR-223 单日项 total_ms、ADR-219 单字轨迹 totalMs 同款立场）；
  其余区间汇总项（distinct_chars / total_keystrokes / total_errors /
  error_rate / avg_ms / 覆盖天数）口径原样不动；空区间 total_ms 为 0.0；
  区间外行不计入（与既有过滤一致）。
- 展示口径：设置页区间汇总展示行末尾追加“，总耗时 %11ms”
  （.arg(data.total_ms)，接在平均耗时 %10ms 之后）；既有十项顺序与文案
  原样不动，只作加法追加，不改展示区结构与门控。
- 导出校验：Adapter exportDailyRangeSummary 的损坏校验元组新增
  float(summary["total_ms"])——缺失或非数值字段的损坏汇总走 exportFailed、
  零写盘、不清空已展示汇总（与 Phase 26 的导出失败隔离同款）；正常
  Service 汇总恒含该字段，故正常导出不受影响。
- 门禁演进（有意改动，非悄悄漂移）：Phase 25-part1 空区间全等断言同步
  纳入 "total_ms": 0.0；除该一处外，Phase 25 / 26 旧断言原样不动
  （它们只断言单字段，加法字段不破坏）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改区间榜单（build_daily_range_ranking 的 totals）与双区间对比
  （totals_delta）：它们各有自己的 totals 口径，榜单 totals 与对比差值
  的 total_ms 属后续候选，本轮只做区间汇总本体，避免一次改动扩散到
  三处 totals 的口径定义。
- 不改 Service / Bridge / CLI 的接口与区间算法：区间起止、flush 语义、
  只读不记账、导出重新聚合全部复用 ADR-193 / ADR-194 / ADR-196，
  本轮只给汇总 dict 加一个加法字段。
- 不给区间汇总加 min_count 门槛、不加周 / 月快捷区间、不加确认
  对话框（汇总是只读查看，没有写库副作用需要二次确认）。
- 不做多设备水位同步：汇总是纯本机只读聚合，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase39_part1_daily_range_total_time.py`
  10 项（领域同均速不同总投入、加总取整 1 位、缺失天不计入、空区间
  0.0、Service 种子库、CLI stdout 与 --out 文件、Adapter 导出文件含
  total_ms、损坏汇总导出失败零写盘、QML 展示行、ADR 门禁）与既有
  Phase 25-part1、Phase 25-part2、Phase 25 收口、Phase 26-part1、
  Phase 26 收口组合计 64 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2860 通过 / 26 失败 / 3 错误（较 Phase 38 收口恰好 +10，即本轮
  新测试）；失败与错误节点共 29 个，按节点身份全部落在基线 34 个
  节点之内，新增失败为 0；另有 5 个基线节点本轮通过（ui_probe 隔离
  与场景自检类，与 Phase 38 收口同款）。

## 后续

- Phase 39-part1 完成；Phase 39 收口候选：把本轮不变量固化为
  收口门禁并宣告 Phase 39 完成（领域 + Service + CLI + Adapter +
  QML 五路同口径：同均速不同总投入的两区间在总耗时上不再同高、
  空区间 0.0、区间外行不计入、查看 → 导出往返同源、损坏汇总导出
  失败零写盘、展示行十项顺序不动只追加总耗时）。
- 区间榜单 totals 与双区间对比 totals_delta 的 total_ms 属后续候选，
  须另立项定义口径（榜单 totals 是否跟随汇总、差值是否为两区间
  total_ms 之差），不得在本轮顺带改动。
