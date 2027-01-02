# ADR-226: Phase 39-part2——Phase 39 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 39 只有 part1（ADR-225：按日明细区间汇总总耗时字段——
build_daily_range_summary 新增 total_ms（区间内全部日行 total_ms
原值加总，1 位小数，非 avg_ms × total_keystrokes 反推），Adapter
exportDailyRangeSummary 的损坏校验元组新增 float(summary["total_ms"])，
设置页区间汇总展示行末尾追加“，总耗时 %11ms”（.arg(data.total_ms)，
接在平均耗时 %10ms 之后），既有十项顺序文案不动；CLI daily-summary
与 Adapter 查看 / 导出直通汇总 dict，自动同口径，无新接口）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为自动化
门禁并宣告 Phase 39 完成。编号说明：Phase 39 的 ADR 是连续的——
225（part1），本收口为 226。

## 决策

- 宣告 Phase 39 完成：按日明细区间汇总至此在设置页查看、导出双入口
  与 CLI daily-summary 三路之外，已有区间总量、覆盖天数、跨日去重
  字数、击键、错误、错误率、平均耗时与总耗时十一项——总量之外，
  该区间总共花了多久一眼可见，且区间总耗时是后端原值加总直取、
  不是平均值反推——且被门禁锁死——同均速不同总投入的两区间在
  总耗时上不再同高 → 原值加总 1 位小数、反推口径必偏离 →
  区间外行不计入 → 空区间 total_ms 为 0.0 且仍发 loaded 而非 failed →
  查看 → 导出往返同源（导出文件与查看 payload 逐项一致）→
  缺失 total_ms 的损坏汇总导出失败零写盘 → 展示行十一项顺序不动、
  旧十项文案原样 → Loaded 设展示行 / Failed 清空 / 导出只改状态行、
  不碰已展示汇总 → 榜单 totals 与对比 totals_delta 原样不动。
- 收口门禁 `tests/test_phase39_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-225 与 ADR-226 恰各一篇，收口 ADR 明确多设备水位同步、
  52dazi 官方格式、区间榜单 totals 与区间对比 totals_delta 的
  total_ms 仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  同均速不同总投入：两区间平均耗时同为 250ms，总投入 25000ms 与
  2500ms 不同——平均耗时同高，总耗时一高一低；
  总耗时口径：区间原值加总、1 位小数（1000.04 + 234.52 →
  1234.6），不是 avg_ms 反推（avg_ms 61.7 × 20 次 = 1234.0，必偏离）；
  区间外行不计入：区间外的日行 total_ms 再大也不进汇总；
  空区间非错误：无记录时查看发 loaded（total_ms 为 0.0、
  days_with_records 为 0），不是 failed；
  查看 → 导出往返同源：Adapter 查看 payload 与导出文件逐项
  一致，且与 Service.daily_range_summary 同口径；
  损坏汇总导出失败零写盘：缺 total_ms 的汇总走 exportFailed、
  不写盘、不发 exported（与 Phase 26 的导出失败隔离同款）；
  展示行十一项顺序：start_day、end_day、days_in_range、
  days_with_records、days_without_records、distinct_chars、
  total_keystrokes、total_errors、error_rate、avg_ms、total_ms，
  旧十项文案原样保留，只在末尾追加总耗时；
  Loaded 设展示行 / Failed 清空展示行、导出成功 / 失败只改状态行、
  不碰已展示汇总（与 ADR-157 / ADR-161 的导出失败隔离一致）；
  榜单 / 对比原样不动：区间榜单 totals 恰为 distinct_chars /
  total_keystrokes / total_errors / error_rate / avg_ms 五项，
  双区间对比 totals_delta 恰为 distinct_chars / total_keystrokes /
  total_errors / error_rate_pp / avg_ms 五项，两者均不含 total_ms，
  榜单展示行不含“总耗时”。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给区间汇总加 total_ms 之外的字段、不把总耗时写进榜单 totals
  与对比 totals_delta：榜单 totals 是否跟随汇总、差值是否为
  两区间 total_ms 之差，须另立项定义口径，不得在本轮顺带改动。
- 不给区间汇总加 min_count 门槛、不加周 / 月快捷区间、不加确认
  对话框（汇总是只读查看，没有写库副作用需要二次确认）。
- 不做多设备水位同步：汇总是纯本机只读聚合，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase39_closure.py` 14 项（ADR 门禁
  2 项 + 区间总耗时不变量 7 项 + QML 展示面 5 项）与既有
  Phase 39-part1、Phase 25-part1、Phase 25-part2、Phase 25 收口、
  Phase 26-part1、Phase 26 收口组合计 78 项全过；改动测试文件
  ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：失败与错误节点按测试身份全部落在基线 34 个节点之内，
  新增失败为 0（较 Phase 39-part1 恰好 +14，即本轮新测试；
  另有 5 个基线节点本轮通过，与 Phase 39-part1 同款）。

## 后续

- Phase 39-part1 完成；Phase 39 已收口完成：按日明细区间汇总至此
  在设置页查看、导出双入口与 CLI 之外，有十一项同口径字段：
  区间总量、覆盖天数、跨日去重字数之外，总投入一眼可见。
  下一次汇总口径、展示行顺序或导出校验漂移时，报红的是本轮
  测试，而不是悄悄把平均值当成总量或把损坏汇总写盘。
- Phase 39 的收口（part2）已落地：实地审计 part1 既定范围全部
  落地后，把收口不变量固化为自动化门禁并宣告 Phase 39 完成。
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；
  区间榜单 totals 与双区间对比 totals_delta 的 total_ms 属后续候选，
  须另立项定义口径。
