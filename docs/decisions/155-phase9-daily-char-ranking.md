# ADR-155: Phase 9 第三个里程碑——按日单字榜单（Phase 9-part3）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 9-part1（ADR-153）只解决了“记录”：每次击键同步记入日表；
Phase 9-part2（ADR-154）补上了按日趋势的查看入口，但趋势只有
每日总量——用户复盘“昨天哪个字最弱”时，仍只能看累计报告
（Phase 8，全部历史混在一起），看不到“某日”的弱字榜。
本轮把同一“报告类只读聚合接设置页”的范式套到单日上：
纯领域按日榜单 + Service 入口 + CLI 子命令 + 设置页今日榜单卡片，
补上“某日复盘”的最后一块。

## 决策

- 纯领域 `domain/services/char_daily_report.py` 新增
  `build_daily_char_ranking(rows, day, top_n=10, min_count=5)`：
  先按 day 过滤输入行（他日行混入也不污染本日榜单），再以
  Phase 8 报告逐字一致的口径输出 `{day / totals / 三榜 / 分桶}`：
  totals 为该日全量（不受 min_count 影响，与 `build_daily_totals`
  单日项同口径）；三榜为 `weakest_by_error_rate` /
  `slowest_by_avg_ms` / `most_practiced`，条目复用
  `DailyCharStat.to_dict()`（ch / charCount / errorCharCount /
  errorRate / avgMs / minMs / maxMs）；分桶边界与 Phase 8 相同
  （0 / (0, 5] / (5, 20] / > 20）。防噪声与排序约定与 Phase 8
  逐字一致：榜单与分桶只统计达标字（char_count >= min_count，
  缺省 5）；并列按码点升序断平（错误率并列再按次数降序、再按
  字升序；平均耗时并列同款；次数并列按字升序）。
  无记录的某日不是错误：totals 全 0、三榜与分桶全空，调用方
  按空榜展示即可；日期非法或 top_n / min_count 非法（非 int、
  布尔、< 1）时 ValueError。
- `CharStatsService.daily_char_ranking(day, top_n=10, min_count=5)`：
  先 flush 再读当日日表（与 `daily_totals` 同款理由——会话内
  未落库的当日击键也必须计入本日榜单，二次调用不 double-count）；
  日仓缺失时返回该日的空榜结构（不抛异常，与无日记录的旧替身
  兼容）；日期或参数非法时 ValueError。只读聚合，不写库、
  不改快照、不改合并语义。
- CLI 新增 `daily-ranking` 子命令（`--db / --out / --day /
  --top-n / --min-count`）：`--day` 缺省为今天（本地日期），
  与 Service 入口同一口径；日期或参数非法、写失败时返回码 2；
  无记录的某日返回码 0 且输出空榜结构。
- `CharStatsAdapter.buildDailyCharRanking(day="", top_n=10,
  min_count=5)`：day 为空串即今天（本地日期），直通
  `Service.daily_char_ranking`；成功发
  `charStatsDailyRankingLoaded`（完整榜单 dict），参数非法或
  无服务发 `charStatsDailyRankingFailed`，不抛异常（QML 路径
  无 try 接应）；无记录的某日发空榜 loaded，不是 failed——
  “没练”不是错误，与趋势“缺失天不进列表”同款立场。
- `Bridge.buildCharStatsDailyRanking` 二重载槽（无参 /
  str+int+int），转发两路信号；`CharStatsSyncSection.qml` 同一
  区块内新增“今日单字榜单”卡片（榜单字数 SpinBox 1–50 与
  最低次数 SpinBox 1–100，缺省 10 / 5，按钮调三参槽并传空串
  day）与卡外展示区（当日总量行 + 三榜 + 分桶）及独立状态行；
  失败只改状态行、不碰已展示的趋势区与报告区（榜单的状态行、
  展示区、Loaded 标志各自独立，互不清空）。

## 有意不动（勿当成遗漏补做）

- QML 只给今日入口，不设日期文本框：日期输入的格式校验、
  区间校验会把一个查看入口变成表单校验入口（ADR-154 同款
  理由）；需要任意指定日时仍走 CLI `daily-ranking --day`。
- 不改 `CharStatsService.daily_totals` 与纯领域按天汇总口径；
  不改累计报告口径；不改快照 / 增量 / 恢复 / 水位（日表仍
  不进快照，见 ADR-153）；不做趋势折线图（多行文本已满足
  “某日哪个字最弱”的复盘需求，图表属后续候选）；不做远端
  传输与求和式合并；不改 SettingsPage 与 qmldir；不碰 fork
  试算分支与 main 分支；不动三仓中的另外两仓。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase9_daily_ranking.py` 22 测全过：
  纯领域总量口径（22 次、6 错、错误率 27.3%、平均 359.1ms）
  与三榜排序（含次数并列按码点断平）、他日行过滤、
  min_count / top_n 截断且 totals 不受 min_count 影响、空日
  非错误、参数校验；Service 未落库当日击键计入且二次调用
  不 double-count、无日仓返回空榜、非法日期 ValueError；
  CLI 指定日榜单 / 非法日期返回码 2 / 非法 top_n 返回码 2 /
  空日返回码 0 / 缺省今天；Adapter 今日榜单与 Service 一致、
  重复生成一致且库未改动、显式日与参数、无服务与非法参数
  发 failed、空日发 loaded；Bridge / Adapter / QML 静态契约
  （信号、槽、接线、卡片按钮、处理函数、页面与 qmldir 不变）。
- 相关既有组（Phase 9-part1 日记录 / Phase 9-part2 趋势 /
  Phase 8 报告）与目标测试合计全过；ruff check / format
  本轮文件通过。
- 全量测试与基线逐项比对，新增失败为 0（见提交信息）。

## 后续

- Phase 9-part3 完成；下一轮按新需求立项（按日趋势折线图、
  远端传输与求和式合并仍未立项，均为候选）。
- 榜单口径变更时，CLI daily-ranking、Adapter 榜单与 QML
  展示三路必须同口径，本轮测试即为该一致性的回归锁。
