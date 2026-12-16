# ADR-228: Phase 40-part2——Phase 40 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 40 只有 part1（ADR-227：按日明细区间榜单与双区间对比
总耗时字段——榜单 totals 直取区间汇总已取整 1 位的原值加总，
不由 avg_ms 反推，totals 不受 min_count 影响；对比
totals_delta 为未舍入原值之差再取整 1 位、可为负；Adapter
两路导出校验同步纳管 total_ms；设置页榜单展示行、对比基准 /
对比行与总量差行末尾追加总耗时，既有顺序文案不动；CLI
daily-range-ranking / daily-range-comparison 直通领域 dict
自动同口径，无新命令与参数）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 40 完成。编号说明：Phase 40 的 ADR
是连续的——227（part1），本收口为 228。

## 决策

- 宣告 Phase 40 完成：按日明细区间榜单与双区间对比至此在
  设置页查看、导出双入口与 CLI 三路之外，已有总耗时同口径
  字段——榜单 totals 六项、对比 totals_delta 六项，且被门禁
  锁死——同均速不同总投入的两区间在榜单总耗时上不再同高、
  在对比总耗时差上不再为 0 且带符号 → 榜单 totals 直取区间
  汇总原值加总、对比差为未舍入差再取整（0.05 对 0.1 鉴别例）
  → 空区间 0.0 → 区间外行不计入 → totals 不受 min_count
  影响 → 查看 → 导出往返同源（导出文件与查看 payload 逐项
  一致）→ 缺失 total_ms 的损坏榜单 / 对比导出失败零写盘 →
  展示行既有顺序不动只追加总耗时（榜单九项、对比基准 /
  对比十项、总量差六项）→ Loaded 设展示 / Failed 清空、
  导出只改状态行、不碰已展示榜单 / 对比。
- 收口门禁 `tests/test_phase40_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-227 与 ADR-228 恰各一篇，收口 ADR 明确多设备水位同步、
  52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  榜单 totals 恰为 distinct_chars / total_keystrokes /
  total_errors / error_rate / avg_ms / total_ms 六项；
  对比 totals_delta 恰为 distinct_chars / total_keystrokes /
  total_errors / error_rate_pp / avg_ms / total_ms 六项；
  同均速不同总投入：两区间平均耗时同为 250ms，总投入
  25000ms 与 2500ms 不同——平均耗时同高，榜单总耗时一高一低、
  对比总耗时差为 −22500.0；
  对比差口径：未舍入差再取整 1 位（0.05 − 0.1 → −0.1），
  不是两区间已取整 total_ms 之差（0.0）；
  空区间：榜单 totals 与对比 totals_delta 的 total_ms 均为
  0.0，基准 / 对比汇总亦为 0.0；
  区间外行不计入：区间外的日行 total_ms 再大也不进榜单 /
  对比；
  totals 不受 min_count 影响：未达标字不进榜、但其总耗时
  仍计入榜单 totals；
  查看 → 导出往返同源：Adapter 查看 payload 与导出文件逐项
  一致，且与 Service 榜单 / 对比同口径；
  损坏榜单 / 对比导出失败零写盘：缺 total_ms 的载体走
  exportFailed、不写盘、不发 exported；
  展示行顺序：榜单行九项顺序不动、只在末尾追加总耗时；
  对比基准 / 对比行十项顺序不动、只在末尾追加总耗时；
  总量差行六项顺序不动、只在末尾追加带符号总耗时差；
  Loaded 设展示 / Failed 清空、导出成功 / 失败只改状态行、
  不碰已展示榜单 / 对比（与 ADR-157 / ADR-161 的导出失败
  隔离一致）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给榜单 / 对比加 total_ms 之外的字段、不改 totals /
  totals_delta 的其余五项口径、不改三榜 / 分桶 / 变化榜口径。
- 不给榜单 / 对比加 min_count 之外的门槛、不加周 / 月快捷区间、
  不加确认对话框（榜单 / 对比是只读查看，没有写库副作用需要
  二次确认）。
- 不做多设备水位同步：榜单 / 对比是纯本机只读聚合，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase40_closure.py` 16 项
  （ADR 门禁 2 项 + 榜单 / 对比总耗时不变量 10 项 + QML
  展示面 4 项）与既有 Phase 40-part1、Phase 27-part1、
  Phase 27-part2、Phase 27 收口、Phase 28-part1、Phase 28-part2、
  Phase 28 收口、Phase 32 收口、Phase 39-part1、Phase 39 收口
  组合计（见提交信息）全过；改动测试文件 ruff check /
  format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2903 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全部落在基线 34 个节点之内，新增失败为 0（通过数
  较 Phase 40-part1 的 2882 增加 21，含本轮新测试 16 项与 5 个
  本轮通过的基线节点，属基线节点的环境波动，非本轮回归，
  节点身份未变）。

## 后续

- Phase 40-part1 完成；Phase 40 已收口完成：按日明细区间榜单
  与双区间对比至此在设置页查看、导出双入口与 CLI 之外，有
  六项同口径 totals / totals_delta 字段：总量、击键、错误、
  错误率、平均耗时之外，总投入一眼可见。
  下一次榜单 / 对比口径、展示行顺序或导出校验漂移时，报红
  的是本轮测试，而不是悄悄把平均值当成总量或把损坏载体写盘。
- Phase 40 的收口（part2）已落地：实地审计 part1 既定范围全部
  落地后，把收口不变量固化为自动化门禁并宣告 Phase 40 完成。
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
