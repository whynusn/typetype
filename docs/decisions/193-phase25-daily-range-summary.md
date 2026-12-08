# ADR-193: Phase 25-part1——按日明细区间汇总

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

按日链路至 Phase 24 已闭环：逐日总量（`daily` / build_daily_totals）、
单日榜单、传输载体、账本、回执、审计、备份、恢复、重叠预警、区间
删除与设置页入口齐全，Phase 24 收口（ADR-192）已宣告完成。但链路
中一直缺一块只读聚合：调用方只能拿到逐日列表，自己再求和才能回答
“这段区间一共练了多少、覆盖了几天、有几天是空的”。逐日列表不是
区间汇总——求和口径（错误率 / 平均耗时的加权方式）散落在调用方就
会漂移。

本轮只补这一环：纯领域区间汇总 + Service 入口 + CLI daily-summary。
不新增统计口径（总量、错误率、平均耗时与 build_daily_totals 同款
1 位小数口径），不改任何既有口径、载体格式、合并语义与界面组件。

## 决策

- 纯领域 `build_daily_range_summary(rows, start_day, end_day)`
  （`domain/services/char_daily_report.py`）：只读纯函数，不读库、
  不写库、不改输入行；区间外行不计入（调用方误传时仍自洽）；
  输出 `{start_day, end_day, days_in_range, days_with_records,
  days_without_records, distinct_chars, total_keystrokes, total_errors,
  error_rate, avg_ms}`；days_in_range 按自然日历含两端，
  days_without_records = days_in_range − days_with_records（只给计数，
  不展开缺失日期清单，避免大区间输出无界膨胀）；distinct_chars 为
  区间内去重字数（同一字跨日只计一次）；零击键时 error_rate /
  avg_ms 为 0.0；非法区间 ValueError。
- Service `CharStatsService.daily_range_summary(start_day, end_day)`：
  先 flush 再读日表（与 daily_totals 同款理由——会话内未落库的当日
  击键也必须计入本区间汇总）；只读聚合，不写库、不改快照、不改
  合并语义；日仓缺失时返回该区间的零汇总（不抛异常，与无日记录
  的旧替身兼容）；日期非法或 start > end 时 ValueError。
- CLI `daily-summary`（`scripts/char_stats_sync.py`）：`--db / --out /
  --start / --end`；区间缺省语义复用 `_resolve_daily_range`（与 daily /
  daily-export 同款：双端皆无取全部有记录的天、只给一端取同侧极值、
  无记录时以今天为两端出零汇总）；只读（init_db 仅幂等补建表）；
  日期非法或写失败返回码 2 且库不变。
- 设置页 QML 入口属 part2 候选：本轮不做 Adapter / Bridge / QML。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改既有口径：build_daily_totals、榜单、分桶、载体、指纹、加法
  合并、回执、账本一行未动；汇总不引入周 / 月聚合、不引入
  最好 / 最差日等新口径。
- 不写库、不记账、不记回执：汇总不是传输，重复查询同一区间是
  合法的，绝不因查询推进任何水位。
- 不做多设备水位同步：汇总是纯本机区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase25_part1_daily_summary.py` 14 项
  （纯领域 4 项 + Service 4 项 + CLI 4 项 + 解析接线与静态契约 2 项）。
- ruff check / format 通过（见提交信息）。
- 全量测试与基线比对：见提交信息（新增失败 0，失败与错误节点
  全部是基线已有节点）。
