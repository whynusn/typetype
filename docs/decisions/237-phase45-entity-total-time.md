# ADR-237: Phase 45-part1——实体级 to_dict() 总耗时字段（累计报告与单日榜单条目）

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 38–44 已把 total_ms 补齐到全部 totals 口径、区间榜单条目
与双区间对比条目，但累计报告与单日榜单条目仍缺它——这是
ADR-235 / ADR-236 明确留下的后续候选，本轮单独立项，不顺带扩围。
缺口的根在实体序列化层，不在各报告聚合层：CharStat 与
DailyCharStat 内部都持有 total_ms（累计与当日聚合都用它算
avgMs），但 `to_dict()` 公开时只给 avgMs、丢 totalMs——累计报告
`build_char_stats_report` 与单日榜单 `build_daily_char_ranking`
的三榜条目都直接复用 `to_dict()`，于是同均速不同总投入的两字
在条目平均耗时上同高，无法从条目本身读出单字总投入；只能回
totals 心算，而 totals 是全库 / 全日总量，不是单字量。

本轮把这一处实体级缺口立项定义并落地：两实体 `to_dict()`
各新增一个加法字段；累计报告与单日榜单条目随之同口径下发；
两路 Adapter 导出校验同步纳管；设置页两卡三档文本行末尾追加
条目总耗时。Service / CLI 直通领域 dict，自动同口径，无新命令
与参数。

实体级改动须单独评估（ADR-235 的保留意见），本轮已逐项核查
`to_dict()` 的全部消费者：

- 累计报告三榜、单日榜单三榜：直接复用 `to_dict()`，本轮受益，
  是目标消费者。
- 薄弱字查询 Worker（`WeakCharsQueryWorker._query`）：同样复用
  `CharStat.to_dict()`，条目随之多一个 totalMs 字段；薄弱字页
  本轮不动（不借机给该页加展示），字段只随载体下发，不影响
  其排序与权重逻辑——排序键仍为错误率 / 次数 / 加权，与
  totalMs 无关。
- 离线快照（`char_stats_sync.snapshot_to_dict`）与按日明细载体
  （`char_daily_transfer.daily_detail_to_dict`）：均不使用
  `to_dict()`，而是直接用原始字段序列化，本轮行为零改动。
  这一点必须说清：`to_dict()` 新增的 totalMs 是取整 1 位的展示值，
  不是原始精确值——用它做快照往返（max 合并）或明细往返（加法
  求和）仍会失真（例如 1234.56ms 取整为 1234.6ms），故快照与
  明细载体继续用原始字段的立场不变；本轮只把两处旧注释里
  “只给 avgMs、丢 totalMs”的过时表述同步为“各值均为取整 1 位
  的展示值”，行为与校验均不动。
- 其余 `to_dict()`（弱字练习材料、脚本安全报告、配置等）是
  不同类的 `to_dict()`，与两实体无关，不受影响。

## 决策

- 实体口径：`CharStat.to_dict()` 新增 `"totalMs"` =
  round（累计 total_ms 原值，1）；`DailyCharStat.to_dict()` 新增
  `"totalMs"` = round（当日 total_ms 原值，1）——与区间榜单条目
  totalMs 同款“原值取整 1 位”立场，不由 avgMs × charCount 反推
  （avgMs 已取整 1 位，反推会引入误差；测试以累计字 6 次、
  total_ms 300.12ms 的鉴别例锁死该立场：avgMs 取整为 50.0ms，
  反推得 300.0ms，原值取整为 300.1ms；单日字同款 6 次 /
  300.12ms 鉴别例）。两实体键集自此各恰九项：累计为
  ch / charCount / errorCharCount / errorRate / avgMs / totalMs /
  minMs / maxMs / lastSeen；单日为 day / ch / charCount /
  errorCharCount / errorRate / avgMs / totalMs / minMs / maxMs。
  字段顺序上 totalMs 紧跟 avgMs（与区间榜单条目同款相邻关系）。
  其余字段、排序、分桶、min_count、totals 口径原样不动；空库 /
  空日三榜为空，无条目可言；未达标字不进榜，但 totals 不受
  min_count 影响（Phase 8 / Phase 9-part3 既有立场，原样不动）。
- 报告与榜单口径：累计报告与单日榜单不另造字段口径，条目
  仍复用 `to_dict()`，故两路三榜自动同口径；Service
  `build_report` / `daily_char_ranking` 与 CLI `report` /
  `daily-ranking` 直通领域 dict，自动同口径，无新命令与参数。
- 导出校验：Adapter `exportReport` 与 `exportDailyCharRanking`
  在写盘前校验三榜每条 float(entry["totalMs"])——缺失或非数值
  字段的损坏载体走 exportFailed、零写盘、不发 exported（与
  totals total_ms 校验同款，见 ADR-231 / ADR-229；与区间榜单
  条目校验同款，见 ADR-233）。正常 Service 载体恒含该字段，
  故正常导出不受影响。本轮只纳管条目 totalMs 一个字段，不借机
  给其余条目字段加校验。
- 展示口径：设置页 `_formatReportEntries` 与
  `_formatDailyRankingEntries` 三档文本行末尾追加“，总耗时
  %ms”（e.totalMs，缺失时以 0 兜底，与区间榜单同款 `(e.totalMs
  || 0)` 写法），既有顺序与文案原样不动，只作加法追加，不改
  展示区结构与门控，不改柱状图（柱状图只读错误率 / 平均耗时 /
  次数，加法字段不影响其取值）。
- 门禁演进（有意改动，非悄悄漂移）：快照与明细载体的两处旧注释
  （`tests/test_char_stats_sync.py`、`tests/test_phase11_daily_transfer.py`）
  与两处领域模块注释（`char_stats_sync.py`、
  `char_daily_transfer.py`）同步改述为“取整 1 位的展示值”——
  注释所指的“丢 totalMs”在新口径下已不成立，但“不用 to_dict()
  做往返”的结论与行为原样不动。除该四处注释外，快照 / 明细
  的生产代码与校验原样不动。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改快照与明细载体的序列化与校验：它们继续用原始字段，
  不改用 `to_dict()`，不放宽也不收紧校验。
- 不改薄弱字页展示：Worker 载体多 totalMs 字段是同源副产物，
  本轮不给薄弱字卡加总耗时展示，须单独评估页面信息密度后
  再立项。
- 不改排序、分桶、min_count、totals 口径：条目总耗时是只读
  加法字段，不参与排序键与达标判定。
- 不改区间榜单与双区间对比条目：它们在 Phase 43 / 44 已下发
  totalMs / baseTotalMs / compareTotalMs，本轮不动。
- 不改柱状图与发散图：它们只读既有指标，加法字段不进图。
- 不做多设备水位同步：实体序列化是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增
  失败为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase45_part1_entity_total_time.py`
  与既有 Phase 8-part1、Phase 8 收口、Phase 9-part3、Phase 9
  收口、Phase 41-part1、Phase 41 收口、Phase 42-part1、Phase 42
  收口、Phase 43-part1、Phase 43 收口、Phase 44-part1、Phase 44
  收口组合计 221 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3022 通过 / 26 失败 / 3 错误，失败与错误节点共 29 个，
  按测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线
  节点本轮通过，属环境波动：ui_probe 隔离与场景自检类节点；
  其中 test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，但根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关）。

## 后续

- Phase 45-part1 完成；Phase 45 收口候选：把本轮不变量固化为
  收口门禁并宣告 Phase 45 完成（实体 + 报告 + 榜单 + Service +
  CLI + Adapter + QML 七路同口径：同均速不同总投入的两字在条目
  总耗时上不再同高、原值取整 1 位小数非平均值反推、两实体键集
  各恰九项、查看 → 导出往返同源、损坏条目导出失败零写盘、
  展示行既有顺序不动只追加条目总耗时、快照与明细载体仍用原始
  字段往返精确）。
- 至此，累计报告 totals 与条目、单日榜单 totals 与条目、区间
  榜单 totals 与条目、双区间对比 totals 与条目均已下发总耗时；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
