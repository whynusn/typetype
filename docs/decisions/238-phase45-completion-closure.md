# ADR-238: Phase 45-part2——Phase 45 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 45 只有 part1（ADR-237：CharStat / DailyCharStat
`to_dict()` 各新增 totalMs——累计 / 当日 total_ms 原值取整
1 位，不由 avgMs × 次数反推；累计报告与单日榜单三榜条目
直接复用 `to_dict()`，随之同口径；Service / CLI 直通领域
dict 自动同口径；Adapter 两路导出校验纳管条目 totalMs；
设置页两卡三档文本行末尾追加条目总耗时，既有顺序文案
不动；快照与明细载体继续用原始字段往返，行为不动，只
同步四处旧注释表述；薄弱字页本轮不动，Worker 载体多
totalMs 只是同源副产物）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 45 完成。编号说明：Phase 45 的 ADR
是连续的——237（part1），本收口为 238。

## 决策

- 宣告 Phase 45 完成：实体级 `to_dict()` 至此在设置页查看、
  导出双入口与 CLI 三路之外，已有条目级总耗时同口径字段
  ——两实体键集各恰九项，且被门禁锁死——同均速不同总投入
  的两字在条目总耗时上不再同高 → 实体总耗时直取原值取整
  1 位、非平均值反推（累计与单日同款 6 次 / 300.12ms 鉴别例：
  avgMs 取整 50.0ms，反推 300.0ms，原值取整 300.1ms）→
  两实体键集各恰九项、totalMs 紧跟 avgMs → 累计报告与单日
  榜单三榜条目键集与实体键集一致 → 空库 / 空日三榜为空、
  totals total_ms 为 0.0 → totals 不受 min_count 影响（未达标
  字不进榜、但其总耗时仍计入 totals；他日行不进本日榜单、
  也不计入本日 totals）→ Service 与 CLI 同口径 → 查看 →
  导出往返同源（导出文件与查看 payload 逐项一致）→ 缺失
  totalMs 的损坏条目导出失败零写盘 → 展示行既有顺序不动
  只追加条目总耗时（两卡三档文本行末尾追加条目总耗时）→
  快照与明细载体仍用原始字段往返精确（to_dict() 的 totalMs
  是取整展示值，1234.56ms 取整为 1234.6ms，往返会失真，
  故不改用 `to_dict()`）→ 报告卡 Loaded 设总量行 / 三榜文本
  / Loaded 标志 / 状态行、Failed 只清 Loaded 与状态行（不设
  总量行与三榜文本，Phase 8 收口同款，如实区别于榜单卡语义）
  → 单日榜单卡 Loaded 设总量行 / 三榜条目列表 / 三榜文本 /
  Loaded 标志 / 状态行、Failed 清 Loaded 与三榜条目列表、
  设状态行（不设总量行与三榜文本）→ 两卡导出成功 / 失败
  只改状态行、不碰已展示报告与榜单。
- 收口门禁 `tests/test_phase45_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-237 与 ADR-238 恰各一篇，收口 ADR 明确多设备水位同步、
  52dazi 官方格式与薄弱字页总耗时展示仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  两实体键集各恰九项：累计为 ch / charCount / errorCharCount /
  errorRate / avgMs / totalMs / minMs / maxMs / lastSeen，单日为
  day / ch / charCount / errorCharCount / errorRate / avgMs /
  totalMs / minMs / maxMs，且 totalMs 紧跟 avgMs；
  同均速不同总投入：两字平均耗时同为 100.0ms，总投入
  1000ms 与 500ms 不同——平均耗时同高，条目总耗时一高一低，
  累计报告与单日榜单同款；
  原值取整口径：累计与单日同款 6 次 / 300.12ms 鉴别例，原值
  取整 300.1ms，不是 avgMs 反推的 300.0ms；
  快照与明细载体仍用原始字段：快照往返 1234.56ms 精确、
  明细往返 2500.04ms 精确，不受 to_dict() 取整影响；
  三榜条目键集与实体键集一致：累计报告三榜各恰累计九项、
  单日榜单三榜各恰单日九项；两路 totals total_ms 原样不动；
  空库 / 空日：三榜为空、totals total_ms 为 0.0；
  totals 不受 min_count 影响：未达标字不进榜、但其总耗时仍
  计入 totals；他日行不进本日榜单、也不计入本日 totals；
  Service 与 CLI 同口径：Service build_report / daily_char_ranking
  与 CLI report / daily-ranking 的榜单条目含同一 totalMs，
  且 CLI daily-ranking 只读不改库（当日行数不变）；
  查看 → 导出往返同源：Adapter 两路查看 payload 与导出文件
  逐项一致；
  损坏条目导出失败零写盘：缺 totalMs 的载体走 exportFailed、
  不写盘、不发 exported，两路同款；
  展示面：两卡三档文本行既有顺序不动、只在末尾追加条目
  总耗时，每档各含总耗时，`(e.totalMs || 0)` 缺失兜底；
  报告卡 Loaded 设总量行 / 三榜文本 / Loaded 标志 / 状态行；
  报告卡 Failed 只清 Loaded 与状态行、不设总量行与三榜文本；
  单日榜单卡 Loaded 设总量行 / 三榜条目列表 / 三榜文本 /
  Loaded 标志 / 状态行；单日榜单卡 Failed 清 Loaded 与三榜
  条目列表、设状态行、不设总量行与三榜文本；两卡导出成功 /
  失败只改状态行、不碰已展示报告与榜单。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给两实体 `to_dict()` 加 totalMs 之外的字段、不改排序、分桶、
  min_count、totals 口径、不改区间榜单与双区间对比条目。
- 不改快照与明细载体的序列化与校验：它们继续用原始字段，
  不改用 `to_dict()`，不放宽也不收紧校验。
- 不改薄弱字页展示：Worker 载体多 totalMs 字段是同源副产物，
  本轮不给薄弱字卡加总耗时展示，须单独评估页面信息密度后
  再立项。
- 不改柱状图与发散图：它们只读既有指标，加法字段不进图。
- 不做多设备水位同步：实体序列化是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase45_closure.py` 21 项
  （ADR 门禁 2 项 + 实体总耗时不变量 4 项 + 报告与榜单条目
  不变量 4 项 + Service / CLI / Adapter 4 项 + QML 展示面 7 项）
  与既有 Phase 45-part1、Phase 8 收口、Phase 9 收口、Phase 41-part1、
  Phase 41 收口、Phase 42-part1、Phase 42 收口、Phase 43-part1、
  Phase 43 收口、Phase 44-part1、Phase 44 收口组合计 157 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3043 通过 / 26 失败 / 3 错误，失败与错误节点 29 项中
  28 项按测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线
  节点本轮通过，属环境波动；test_every_scenario_passes 由基线 ERROR 变为
  FAILED，根因同为 ui_probe 场景装配 InvalidURL 环境问题，与本轮
  改动无关）。

## 后续

- Phase 45-part1 完成；Phase 45 已收口完成：实体级 `to_dict()`
  至此在设置页查看、导出双入口与 CLI 之外，有条目级同口径
  总耗时字段：同均速不同总投入的两字在条目上不再同高。下一次
  实体总耗时口径、键集或导出校验漂移时，报红的是本轮测试，
  而不是悄悄把平均值当成总量或把损坏载体写盘。
- 至此，累计报告 totals 与条目、单日榜单 totals 与条目、区间
  榜单 totals 与条目、双区间对比 totals 与条目均已下发总耗时
  并逐 Phase 收口完成；薄弱字页总耗时展示、多设备水位同步与
  52dazi 官方格式仍为后续候选，仍待用户决策。
