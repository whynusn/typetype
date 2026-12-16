# ADR-230: Phase 41-part2——Phase 41 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 41 只有 part1（ADR-229：按日单字榜单总耗时字段——单日榜单
totals 新增 total_ms = 当日 total_ms 原值加总 1 位小数，不由
avg_ms 反推；空日 0.0；他日行不计入；totals 不受 min_count
影响；Adapter 单日榜单导出校验纳管 total_ms；设置页单日榜单
展示行末尾追加总耗时，既有顺序文案不动；CLI daily-ranking
直通领域 dict 自动同口径，无新命令与参数）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 41 完成。编号说明：Phase 41 的 ADR
是连续的——229（part1），本收口为 230。

## 决策

- 宣告 Phase 41 完成：按日单字榜单至此在设置页查看、导出双入口
  与 CLI 三路之外，已有总耗时同口径字段——单日榜单 totals 六项，
  且被门禁锁死——同均速不同总投入的两天在单日榜单总耗时上不再
  同高 → 单日榜单 totals 直取当日原值加总 1 位小数、非平均值反推
  （3 次 100.04ms 鉴别例） → 空日 0.0 → 他日行不计入 → totals
  不受 min_count 影响 → Service 与 CLI 同口径 → 查看 → 导出往返
  同源（导出文件与查看 payload 逐项一致）→ 缺失 total_ms 的损坏
  榜单导出失败零写盘 → 展示行既有顺序不动只追加总耗时（单日榜单
  行七项）→ Loaded 设展示与三榜条目 / Failed 清空、导出只改状态
  行、不碰已展示榜单。
- 收口门禁 `tests/test_phase41_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-229 与 ADR-230 恰各一篇，收口 ADR 明确多设备水位同步、
  52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  单日榜单 totals 恰为 distinct_chars / total_keystrokes /
  total_errors / error_rate / avg_ms / total_ms 六项；
  同均速不同总投入：两天平均耗时同为 250ms，总投入
  25000ms 与 2500ms 不同——平均耗时同高，单日榜单总耗时一高一低；
  原值加总口径：未舍入原值加总再取整 1 位（100.04 → 100.0），
  不是 avg_ms 反推（99.9）；
  空日：单日榜单 totals 全 0，total_ms 为 0.0；
  他日行不计入：他日的日行 total_ms 再大也不进当日榜单；
  totals 不受 min_count 影响：未达标字不进榜、但其总耗时
  仍计入榜单 totals；
  Service 与 CLI 同口径：Service daily_char_ranking 与 CLI
  daily-ranking 的 stdout / --out 均含同一 total_ms；
  查看 → 导出往返同源：Adapter 查看 payload 与导出文件逐项
  一致，且与 Service 榜单同口径；
  损坏榜单导出失败零写盘：缺 total_ms 的载体走
  exportFailed、不写盘、不发 exported；
  展示行顺序：单日榜单行七项顺序不动、只在末尾追加总耗时；
  Loaded 设展示与三榜条目 / Failed 清空三榜条目、导出成功 /
  失败只改状态行、不碰已展示榜单（与 ADR-157 / ADR-161 的导出失败
  隔离一致）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给单日榜单加 total_ms 之外的字段、不改 totals 的其余五项
  口径、不改三榜 / 分桶口径。
- 不给单日榜单加 min_count 之外的门槛、不加周 / 月快捷区间、
  不加确认对话框（单日榜单是只读查看，没有写库副作用需要
  二次确认）。
- 不做多设备水位同步：单日榜单是纯本机只读聚合，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase41_closure.py` 16 项
  （ADR 门禁 2 项 + 单日榜单总耗时不变量 10 项 + QML
  展示面 4 项）与既有 Phase 41-part1、Phase 9-part1、Phase 9
  收口、Phase 10 榜单柱状图、Phase 14-part1 组合计 71 项全过；改动测试文件 ruff check /
  format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2929 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全部落在基线 34 个节点之内，新增失败为 0
  （test_every_scenario_passes 在基线中为 ERROR、本轮为 FAILED，
  属同一基线节点 outcome 波动；另 5 个基线节点本轮通过，属
  环境波动）。

## 后续

- Phase 41-part1 完成；Phase 41 已收口完成：按日单字榜单至此在
  设置页查看、导出双入口与 CLI 之外，有六项同口径 totals 字段：
  总量、击键、错误、错误率、平均耗时之外，总投入一眼可见。
  下一次单日榜单 totals 口径、展示行顺序或导出校验漂移时，报红
  的是本轮测试，而不是悄悄把平均值当成总量或把损坏载体写盘。
- 至此，按日链路全部 totals 口径（趋势单日项、单日榜单、区间
  汇总、区间榜单、双区间对比、单字轨迹）均已下发 total_ms，
  total_ms 缺口系列收齐并逐 Phase 收口完成；多设备水位同步与
  52dazi 官方格式仍为后续候选，仍待用户决策。
