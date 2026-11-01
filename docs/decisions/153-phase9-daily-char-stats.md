# ADR-153: Phase 9 首个里程碑——日粒度字符统计记录（Phase 9-part1）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 8 收口（ADR-152）把按日趋势列为“需先有日粒度记录子系统”
的下一阶段候选，并明确禁止用累计值反推趋势：累计库只有
`char_count` 累计值与 `last_seen`，同一字在 11 月 1 日练 100 次、
11 月 2 日练 0 次，与两天各练 50 次，在累计库里不可区分。
既有 `typing_history.json` 的日趋势（`typing_history_gateway`
的 `get_daily_trend`）是会话级字数合计，没有单字错误率与平均
耗时，同样推不出“某字某日错误率”。

本轮立项 Phase 9-part1：只解决“记录”这一层——每次击键除写
累计库外，同步记入一张日粒度表，并给出按天汇总的只读聚合与
CLI 入口。趋势展示（QML）、跨日榜单、远端传输均属后续轮次，
本轮有意不做。

## 决策

- 新增实体 `models/entity/char_daily_stat.py` 的 `DailyCharStat`
 （`day` + `char` + 计数 / 错误数 / 总耗时 / min / max）：
  `accumulate()` 语义与 `CharStat.accumulate()` 逐字一致——
  错误击键加 500ms 罚时、只有正确击键更新 `min_ms`
  （`min_ms == 0` 表示当日尚无正确击键）。
- 新增独立协议 `ports/char_daily_stats_repository.py` 的
  `CharDailyStatsRepository`（`add_daily_batch` /
  `get_daily_range`），与累计 `CharStatsRepository` 分离：
  累计协议一行不改，旧测试替身不被迫实现新方法。
- 新增 SQLite 表 `char_daily_stats`，主键 `(day, char)`，
  `init_db()` 幂等补建（老库升级无需迁移脚本）。
  写语义是**加法合并**，不是累计表的覆盖写、也不是快照的
  max 合并：同 `(day, char)` 的计数与 `total_ms` 相加，
  `min` 按“忽略 0 取最小”合并，`max` 取最大。理由：
  Service 的 flush 只传自上次 flush 以来的增量——若用覆盖写，
  同一天内第二次 flush 会丢弃第一次已落库的击键；若用 max
  合并，同一天两次会话的击键会被取 max 而非相加，同样丢数。
  调用方不得把已落库的行再次传入，否则 double-count；
  Service 的 `_flush_daily()` 在传库后立即清空待落库集，
  清空是语义的一部分。
- `CharStatsService` 跟随累计路径记录日行：`accumulate()` 内
  同一次击键同步记入以本地日期为键的待落库行（跨午夜的击键
  自然落入新一天的键）；`flush()` / `flush_async()` 在写累计
  行的同时写日行；`daily_totals(start, end)` 先 flush 再读日表
  （与 `build_report()` 先 flush 再读库全集同款理由）。
  日仓解析规则：显式传入优先；未传入时累计仓本身若实现日
  协议（`Sqlite` / `Noop` 均已实现）即复用，生产装配
  （`container.py`）零改动；累计仓无日方法时日记录静默关闭，
  累计路径不受影响。
- 纯领域聚合 `domain/services/char_daily_report.py` 的
  `build_daily_totals()`：按天汇总总量（distinct 字数 / 总击键 /
  总错误 / 错误率 / 加权平均耗时，错误率与平均耗时保留 1 位
  小数，与 Phase 8 报告口径一致），按 day 升序输出；日期校验
  （`YYYY-MM-DD`、start <= end）非法即 `ValueError`。
- CLI 新增 `daily` 子命令（`--db / --out / --start / --end`）：
  只读汇总，`--start / --end` 缺省时取全部有记录的天，只给
  一端时另一端取同侧极值；日期非法或 start > end、写失败时
  返回码 2。

## 有意不动（勿当成遗漏补做）

- 快照 / 增量 / 恢复 / 水位一律不动：日表不进
  `export_snapshot()`，`replace_all()` 整表替换只动累计表
  （恢复后日表仍在），`mark_synced()` 不标日行。日粒度是
  本地趋势日志，不是同步载体——求和式合并与远端传输仍未立项，
  在合并语义定下来之前不得把日行塞进快照（加法合并与 max
  合并混用会在跨设备时 double-count）。
- 不改 `CharStat` 累计语义与 `merge()`；不改 QML / Bridge /
  Adapter；不改 SettingsPage 与 qmldir；不碰 fork 试算分支与
  main 分支；不动三仓中的另外两仓。
- 不做按日趋势展示：展示层（QML 趋势图 / 日榜）是下一轮，
  本轮只保证它要读的数据已经以正确的口径在落库。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase9_daily_stats.py` 23 测全过：
  实体累积语义（罚时 / min 只正确更新 / max 取击键耗时）、
  加法合并（非 max）与异键拒绝、日表建表、两次落库相加、
  按日隔离、空区间与反向区间、min 为 0 的全错日与后续正确
  击键合并、按天汇总排序与口径、日期校验、Service 跟随 flush
  落库与二次 flush 不 double-count、`daily_totals` 含未落库击键
  且事后不 double-count、无日仓与旧替身静默降级、快照不含
  day 字段且恢复后日表仍在、CLI daily 区间汇总 / 非法日期
  返回码 2 / 空库输出空列表。
- 相关既有组（char_stats repository / Phase 8 报告 / 同步 /
  增量同步）与目标测试合计 84 测全过。
- ruff check / format 本轮 8 个文件通过。
- 全量测试与基线逐项比对，新增失败为 0（见提交信息）。

## 后续

- Phase 9-part1 完成；下一轮按新需求立项（按日趋势 QML 展示、
  远端传输与求和式合并仍未立项，均为候选）。
- 日行口径变更时，Service 落库、仓库加法合并、纯领域汇总、
  CLI daily 四路必须同口径，本轮测试即为该一致性的回归锁。
