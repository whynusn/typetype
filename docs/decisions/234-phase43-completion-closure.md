# ADR-234: Phase 43-part2——Phase 43 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 43 只有 part1（ADR-233：区间单字榜单条目总耗时字段——
三榜条目新增 totalMs = 该字区间内 total_ms 原值加总 1 位小数，
不由 avgMs × charCount 反推；空区间三榜为空；条目仍不含
day / minMs / maxMs；Adapter 区间榜单导出校验纳管条目 totalMs；
设置页区间榜单三档文本行末尾追加条目总耗时，既有顺序文案
不动；CLI daily-range-ranking 直通领域 dict 自动同口径）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为自动化
门禁并宣告 Phase 43 完成。编号说明：Phase 43 的 ADR 是连续的
——233（part1），本收口为 234。

## 决策

- 宣告 Phase 43 完成：区间单字榜单至此在设置页查看、导出双入口
  与 CLI 三路之外，已有条目级总耗时同口径字段——三榜条目六项，
  且被门禁锁死——同均速不同总投入的两字在条目总耗时上不再同高
  → 条目 totalMs 直取区间原值加总 1 位小数、非平均值反推
  （三日各 100.04ms 鉴别例） → 三榜条目键集恰六项且不含单日极值
  → 空区间三榜为空、totals total_ms 为 0.0 → totals 不受
  min_count 影响（未达标字不进榜、但其总耗时仍计入区间 totals）
  → 区间外行不计入 → Service 与 CLI 同口径 → 查看 → 导出往返
  同源（导出文件与查看 payload 逐项一致）→ 缺失 totalMs 的损坏
  条目导出失败零写盘 → 展示行既有顺序不动只追加总耗时
  （三档文本各档末尾追加条目总耗时、总量行九项顺序不动）→
  Loaded 设总量行与三榜文本及三榜条目列表 / Failed 清三榜条目
  列表与 Loaded 标志（不设总量行与三榜文本）/ 导出成功 / 失败
  只改状态行、不碰已展示榜单。
- 收口门禁 `tests/test_phase43_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-233 与 ADR-234 恰各一篇，收口 ADR 明确多设备水位同步、
  52dazi 官方格式与双区间对比条目仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  三榜条目键集恰为 ch / charCount / errorCharCount / errorRate /
  avgMs / totalMs 六项，且不含 day / minMs / maxMs；
  同均速不同总投入：两字平均耗时同为 100ms，总投入
  1000ms 与 500ms 不同——平均耗时同高，条目总耗时一高一低；
  原值加总口径：未舍入原值加总再取整 1 位（100.04 × 3 → 300.1），
  不是 avgMs 反推（300.0）；
  空区间：三榜为空、totals total_ms 为 0.0；
  totals 不受 min_count 影响：未达标字不进榜、但其总耗时
  仍计入区间 totals；
  区间外行不计入：区间外行既不进榜、也不计入 totals；
  Service 与 CLI 同口径：Service daily_range_ranking 与 CLI
  daily-range-ranking 的榜单条目含同一 totalMs，且 CLI 只读
  不改库（区间内日行数不变）；
  查看 → 导出往返同源：Adapter 查看 payload 与导出文件逐项
  一致，且与 Service 榜单同口径；
  损坏条目导出失败零写盘：缺 totalMs 的载体走
  exportFailed、不写盘、不发 exported；
  展示面：榜单总量行九项顺序不动、只在末尾追加总耗时；
  三档格式化器三档各有一处 e.totalMs 与“总耗时”；
  Loaded 设总量行与三榜文本及三榜条目列表 / Failed 清
  Loaded 与三榜条目列表、不设总量行与三榜文本 /
  导出成功 / 失败只改状态行、不碰已展示榜单。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给区间榜单条目加 totalMs 之外的字段、不改条目其余五项
  口径、不改排序、分桶、min_count、totals 口径。
- 不改双区间对比条目：对比条目 base / compare 两端总耗时
  属后续候选，需单独立项定义，本轮不顺带扩围。
- 不改累计报告与单日榜单条目：CharStat / DailyCharStat.to_dict
  口径不动——那是实体级序列化，改动会波及快照与全部榜单
  消费者，须单独评估，不在本轮以“顺带”方式改动。
- 不做多设备水位同步：榜单是纯本机只读聚合，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase43_closure.py` 17 项
  （ADR 门禁 2 项 + 条目总耗时不变量 6 项 + Service / CLI /
  Adapter 4 项 + QML 展示面 5 项）与既有 Phase 43-part1、
  Phase 27-part1、Phase 27-part2、Phase 27 收口、Phase 40-part1、
  Phase 40 收口组合计 95 项全过；改动文件 ruff
  check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2981 通过 / 26 失败 / 3 错误，失败与错误节点 29 项按测试
  身份全在基线 34 个节点内，新增失败为 0（另 5 个基线节点本轮
  通过，属环境波动；test_every_scenario_passes 由基线 ERROR 变为
  FAILED，根因同为 ui_probe 场景装配 InvalidURL 环境问题，与本轮
  改动无关）。

## 后续

- Phase 43-part1 完成；Phase 43 已收口完成：区间单字榜单
  至此在设置页查看、导出双入口与 CLI 之外，有条目级同口径
  总耗时字段：同均速不同总投入的两字在条目上不再同高。下一次
  条目 totalMs 口径、键集或导出校验漂移时，报红的是本轮测试，
  而不是悄悄把平均值当成总量或把损坏载体写盘。
- 至此，区间榜单 totals 与条目均已下发总耗时并逐 Phase 收口
  完成；双区间对比条目两端总耗时、累计报告与单日榜单条目
  总耗时仍为后续候选，需单独立项；多设备水位同步与 52dazi
  官方格式仍为后续候选，仍待用户决策。
