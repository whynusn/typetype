# ADR-236: Phase 44-part2——Phase 44 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 44 只有 part1（ADR-235：双区间对比变化榜两榜条目新增
baseTotalMs / compareTotalMs——各区间内 total_ms 原值加总
1 位小数，不由 avgMs × 次数反推；不新增 deltaTotalMs；
Adapter 对比导出校验纳管两端总耗时；设置页变化榜文本行
末尾追加两端总耗时，既有顺序文案不动；发散图不动；
CLI daily-range-comparison 直通领域 dict 自动同口径）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 44 完成。编号说明：Phase 44 的 ADR
是连续的——235（part1），本收口为 236。

## 决策

- 宣告 Phase 44 完成：双区间对比至此在设置页查看、导出双入口
  与 CLI 三路之外，已有条目级两端总耗时同口径字段——两榜
  条目十一项，且被门禁锁死——同均速不同总投入的两端在条目
  总耗时上不再同高 → 条目两端总耗时直取各区间原值加总
  1 位小数、非平均值反推（两区间各两日、各 100.04ms 鉴别例）
  → 两榜条目键集恰十一项且不含条目总耗时差 → 空区间两榜
  为空、totals_delta total_ms 为 0.0 → totals 不受 min_count
  影响（未达标字不进榜、但其总耗时仍计入两区间 totals 与
  差值）→ 区间外行不计入 → 单侧字不进榜、但仍计入本侧
  totals → Service 与 CLI 同口径 → 查看 → 导出往返同源
  （导出文件与查看 payload 逐项一致）→ 缺失 baseTotalMs
  的损坏条目导出失败零写盘 → 展示行既有顺序不动只追加
  两端总耗时（变化榜文本行末尾追加两端总耗时）→ 发散图
  只读错误率与差值、不读两端总耗时 → Loaded 设基准行 /
  对比行 / 总量差行 / 两榜文本及两榜条目列表 / Loaded 标志
  → Failed 清 Loaded、全部展示文本与两榜条目列表、设状态行
  → 导出成功 / 失败只改状态行、不碰已展示对比。
- 收口门禁 `tests/test_phase44_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-235 与 ADR-236 恰各一篇，收口 ADR 明确多设备水位同步、
  52dazi 官方格式与累计报告与单日榜单条目总耗时仍为未做
  事项 / 后续候选；
  part1 测试文件仍在；
  两榜条目键集恰为 ch / baseCount / baseErrorRate / baseAvgMs /
  baseTotalMs / compareCount / compareErrorRate / compareAvgMs /
  compareTotalMs / deltaErrorRate / deltaAvgMs 十一项，且不含
  deltaTotalMs；
  同均速不同总投入：两端平均耗时同为 200ms / 100ms，两端
  总投入 2000ms 与 4000ms / 1000ms 与 2000ms 不同——平均耗时
  同高，条目两端总耗时一高一低；
  原值加总口径：未舍入原值加总再取整 1 位（100.04 × 2 →
  200.1），不是 avgMs 反推（199.8）；
  空区间：两榜为空、totals_delta total_ms 为 0.0；
  totals 不受 min_count 影响：未达标字不进榜、但其总耗时
  仍计入两区间 totals 与差值；
  区间外行不计入：区间外行既不进榜、也不计入 totals；
  单侧字不进榜：只在一区间出现的字不进两榜、但仍计入
  本侧 totals；
  Service 与 CLI 同口径：Service daily_range_comparison 与
  CLI daily-range-comparison 的榜单条目含同一两端总耗时，
  且 CLI 只读不改库（区间内日行数不变）；
  查看 → 导出往返同源：Adapter 查看 payload 与导出文件逐项
  一致，且与 Service 对比同口径；
  损坏条目导出失败零写盘：缺 baseTotalMs 的载体走
  exportFailed、不写盘、不发 exported；
  展示面：变化榜文本行既有顺序不动、只在末尾追加两端
  总耗时；发散图只读错误率与差值；
  Loaded 设基准行 / 对比行 / 总量差行 / 两榜文本及两榜
  条目列表 / Loaded 标志 / 状态行；Failed 清 Loaded、全部
  展示文本与两榜条目列表、设状态行；导出成功 / 失败只改
  状态行、不碰已展示对比。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给双区间对比条目加两端总耗时之外的字段、不新增
  deltaTotalMs、不改条目其余九项口径、不改排序、分桶、
  min_count、totals 口径。
- 不改变化发散图：发散图只画错误率变化，加法字段不进图。
- 不改累计报告与单日榜单条目：CharStat / DailyCharStat.to_dict
  口径不动——那是实体级序列化，改动会波及快照与全部榜单
  消费者，须单独评估，不在本轮以“顺带”方式改动。
- 不做多设备水位同步：对比是纯本机只读聚合，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase44_closure.py` 17 项
  （ADR 门禁 2 项 + 条目两端总耗时不变量 6 项 + Service / CLI /
  Adapter 4 项 + QML 展示面 5 项）与既有 Phase 44-part1、
  Phase 28-part1、Phase 28-part2、Phase 28 收口、Phase 32-part1、
  Phase 32 收口、Phase 40-part1、Phase 40 收口组合计 116 项
  全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3009 通过 / 26 失败 / 3 错误，失败与错误节点 29 项按
  测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线节点
  本轮通过，属环境波动；test_every_scenario_passes 由基线
  ERROR 变为 FAILED，根因同为 ui_probe 场景装配 InvalidURL
  环境问题，与本轮改动无关）。

## 后续

- Phase 44-part1 完成；Phase 44 已收口完成：双区间对比条目
  至此在设置页查看、导出双入口与 CLI 之外，有条目级两端
  同口径总耗时字段：同均速不同总投入的两端在条目上不再
  同高。下一次条目两端总耗时口径、键集或导出校验漂移时，
  报红的是本轮测试，而不是悄悄把平均值当成总量或把损坏
  载体写盘。
- 至此，区间榜单 totals 与条目、双区间对比 totals 与条目均已
  下发总耗时并逐 Phase 收口完成；累计报告与单日榜单条目
  总耗时仍为后续候选，需单独立项；多设备水位同步与 52dazi
  官方格式仍为后续候选，仍待用户决策。
