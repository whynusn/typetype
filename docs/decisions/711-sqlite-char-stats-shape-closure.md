# ADR-711: SQLite 字统计读回形状收口——一行毒化不再整表崩

<!-- 状态: accepted | 决策日期: 2026-12-12 | 最后验证: 2026-12-12 -->

> 日期：2026-12-12 ｜ 状态：已接受 ｜ 范围：
> `src/backend/models/entity/char_stat.py` +
> `src/backend/models/entity/char_daily_stat.py` +
> `src/backend/integration/sqlite_char_stats_repository.py`。
> 承接 ADR-698–710 读回/远端形状收口链：字统计数值域
> 已由 ADR-680 收口，但身份字段（char/day/last_seen）与
> 账本/回执字段仍原样读回。开轮查 CI：typetype PR #55
> 远端仍 75e2d28，Linux/macOS 红为已知（修复在未推
> 积压），Copilot 评审无新增；voyager SSH 连接关闭，
> 待推不变。

## 背景

探针实测（SQLite 类型亲和只做弱转换，旧库/手工改库/
异版本写入均可驻留异型值）：

- TEXT 列驻留 BLOB、多字/空 char 键让 `get_all` /
  `get_dirty` 整表崩（实体 ValueError 穿透），一行毒化
  导出与增量同步全灭；假日期日行（2026-99-99、
  2026-W01-1、整数 day）让日区间读整表崩。实体层
  `CharStat(char=123)` 裸崩 TypeError、`char=b"a"` 还被
  `ord()` 放行成 bytes 键；`DailyCharStat` 只验长度与
  连字符位置，假日期可入实体落库。
- `last_seen` 非 str 原样保留，`merge` 的
  `max(str, int)` 崩；十万字 last_seen 驻留并随快照
  导出（导入侧 lastSeen 上限 64 字，自家导出会被自家
  导入拒绝）。
- 账本/回执 blob 指纹、十万字区间、文本 row_count
  原样透传，服务层 `int(row_count)` 崩、`str(blob)`
  垃圾化进导出文件与 QML。
- 排序参数 `n=10**30` 绑定 OverflowError、`n=1.5`
  LIMIT datatype mismatch、`recent_days` 巨数同崩；
  文本计数 `'txt'` 在 SQLite 类型序里恒大于整数，
  混入弱字榜且吃 LIMIT 名额；`get/get_batch` 容器键
  绑定 ProgrammingError。写入侧实体构造后被改毒的
  字段照单落盘。

## 决策

1. **实体身份校验单点**：`is_valid_stat_char` /
   `sanitize_last_seen`（char_stat）与
   `is_valid_stat_day`（char_daily_stat，真日历日规范形
   回比，与 check_day 同口径）。非 str/多字 char 统一
   ValueError（不再 TypeError/bytes 放行）；假日期
   ValueError 且错误信息有界；last_seen 与快照导入
   同口径（str、≤64 字、无孤立代理）毒化回空串自愈。
2. **读回跳毒行**：`_row_to_stat/_row_to_daily` 毒行回
   None，`get_all/get_dirty/get_batch/排序/日区间`
   跳过身份毒化行、合法行逐字不变（日区间界是查询界，
   CLI 全时段哨兵 0000-01-01 保留、只拒非 str 界），
   计数/毫秒继续由
   实体值域清洗。排序在 SQL 层先滤 typeof(char)/
   char_count/last_seen，文本计数行不混入弱字榜、
   不吃 LIMIT 名额；`n` 只认非 bool int 钳
   [1, 100000]、`recent_days` 钳 [0, 36600]、权重钳
   [-10, 10]。
3. **账本/回执清洗**：指纹只认非空 ≤128 字 str，毒化
   回空串但**行保留**（区间重叠判定不静默丢行）；
   row_count 走 sanitize_stat_count；时间戳走
   sanitize_last_seen。回执区间只认真日历日、毒化回
   空串（旧行「未知区间跳过」既有语义）；账本区间
   str 原样保留——`find_overlapping_ranges` 对非法
   区间响亮 ValueError 是既有决策，不在此静默跳过，
   非 str/超长回空串同样响亮报错而非类型崩。
4. **写入侧同口径**：save/save_batch/replace_all/
   add_daily_batch/apply_daily_import/
   replace_daily_range 先整批重构实体校验再开事务，
   毒批零写盘（replace_all 毒批不清空旧表）；
   指纹/区间写入前校验，毒输入 ValueError 零写盘；
   `get/get_batch/mark_synced/has_daily_import_receipt`
   容器与非单字键先滤，不再绑定崩。

## 验证

- 收口测试 21 则
  （`tests/test_adr711_sqlite_char_stats_shape_closure.py`）：
  实体非 str 键/假日期/last_seen 毒化、毒行跳过且
  合法行不变、文本计数不入弱字榜、账本/回执清洗、
  排序参数钳制、写入侧改毒实体零写盘。
- ruff / 分层 / 动态执行 / ADR 索引与全量测试结果见
  提交信息。无界面变化。

## 已知局限

- 毒行只在读回跳过、不删库中原件（与 JSON store
  隔离口径不同：SQLite 删行不可逆，保留原件供手工
  修复；形状合法但数值错误的行无法识别）。
- 表结构本身被改（缺列/改列名）的库仍在查询时抛
  OperationalError——确证损坏隔离重建（ADR-673）只认
  malformed 类标记，结构漂移不在本轮口径。
- 账本区间为假日期 str 时守卫导出仍响亮 ValueError
  （既有决策保留），需手工修库后恢复。
