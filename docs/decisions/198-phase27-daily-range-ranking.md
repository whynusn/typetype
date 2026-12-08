# ADR-198: Phase 27-part1——按日明细区间单字榜单（领域 + Service + CLI）

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 26 收口后，按日链路已有“区间汇总”（总量，ADR-193 /
194 / 196 / 197）与“某日单字榜单”（单日弱字复盘，ADR-155），
但缺少两者之间的能力：任意区间内的弱字复盘——例如“一周 /
一月里最弱的字是哪些”。按日趋势卡只能看逐日总量，不能
回答“区间内哪个字最弱”。本轮补齐这一环：区间单字榜单，
样本从单日放宽到整个闭区间。

编号说明：Phase 27 的首个里程碑为 198；设置页 QML 入口
属 part2 候选，本轮不做；Phase 27 收口门禁属后续轮次。

## 决策

- 纯领域 `build_daily_range_ranking(rows, start_day, end_day,
  top_n=10, min_count=5)`（`char_daily_report.py`）：同一字跨日
  先加法聚合（计数 / 错误数 / 总耗时相加，与日表加法合并语义
  一致），再按 Phase 8 / Phase 9-part3 同款三榜 + 分桶口径出榜：
  最弱按（错误率降序、次数降序、码点升序），最慢按（平均耗时
  降序、次数降序、码点升序），练得最多按（次数降序、码点升序）；
  榜单与分桶只统计达标字（聚合次数 >= min_count，缺省 5）；
  分桶边界与 Phase 8 报告一致（zero / (0, 5] low / (5, 20]
  medium / > 20 high）。totals 复用 `build_daily_range_summary`
  的总量字段（与区间汇总同源同口径），榜单条目不含 day /
  min_ms / max_ms（跨日聚合后单日极值无意义），只含 ch /
  charCount / errorCharCount / errorRate / avgMs（1 位小数）。
  区间外行不计入；无记录的区间不是错误：totals 全 0、三榜
  与分桶全空。参数非法（非法日期、start > end、top_n /
  min_count 非 >= 1 整数或布尔）时 ValueError。
- Service `CharStatsService.daily_range_ranking(start_day, end_day,
  top_n, min_count)`：先 flush 再读日表（与 daily_range_summary
  同款理由——会话内未落库的当日击键也必须计入本区间榜单）。
  只读聚合，不写库、不改快照、不改合并语义。日仓缺失时返回
  该区间的空榜结构，不抛异常；参数非法时 ValueError。
- CLI `daily-range-ranking`（`scripts/char_stats_sync.py`）：
  区间缺省语义与 daily-summary 同款（复用 `_resolve_daily_range`：
  双端皆无取全部有记录的天、只给一端取同侧极值、无记录时以
  今天为两端出空榜）；--top-n / --min-count 缺省 10 / 5；
  日期、top_n 或 min_count 非法、写失败时返回码 2 且不写输出
  文件；--out 与 stdout 同口径。只读：init_db 仅在库缺日表时
  补建表（幂等），不改累计表、不推进水位、不记账、不记回执。
- QML / Adapter / Bridge 一行未动：设置页区间汇总卡旁的榜单
  入口、榜单柱状图复用均属 part2 候选，本轮不提前占位。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge 生产代码：本轮只有领域、Service
  与 CLI 脚本改动。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不做多设备水位同步：榜单是纯本机区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不给榜单加周 / 月快捷区间、不加确认对话框（榜单是只读查看，
  没有写库副作用需要二次确认）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase27_part1_daily_range_ranking.py`
  16 项（纯领域 6 项 + Service 4 项 + CLI 6 项）；改动文件
  ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2567 通过 / 26 失败 / 3 错误（较 Phase 26-part2 恰好
  +16，即本轮新测试）；失败与错误节点共 29 个，按节点身份
  全部落在基线 34 个节点之内，新增失败为 0；另有 5 个基线
  节点本轮通过（ui_probe 隔离与场景自检类）。其中
  test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，属同一节点的结果形态变化，根因为 InvalidURL
  环境性错误，与本轮改动无关。

## 后续

- Phase 27-part2 候选：设置页区间汇总卡旁的区间榜单入口
  （Adapter + Bridge + QML 卡片，复用 Phase 10 榜单柱状图
  组件形态），与 CLI daily-range-ranking --out 同口径。
- Phase 27 收口候选：领域 + Service + CLI + QML 四路同口径
  门禁，复用 Phase 26 收口写法。
- 多设备水位同步与 52dazi 官方格式仍被决策阻塞，本轮均不
  擅自立项。
