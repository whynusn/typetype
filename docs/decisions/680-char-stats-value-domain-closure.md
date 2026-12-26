# ADR-680: 字符统计值域收口——校验口径不等于落库真相

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `models/entity/char_stat.py`（值域单点）、
> `models/entity/char_daily_stat.py`、
> `domain/services/char_stats_sync.py`、
> `domain/services/char_daily_transfer.py`、
> `integration/sqlite_char_stats_repository.py`
> 前置：ADR-660 非有限数、ADR-662 JSON 值域、ADR-670 集合上限、
> ADR-678/679 跨进程持久化。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （修复在未推积压内），无新评审；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..bcd5b9e + 本轮、
> hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实证字符统计的数值只有下界钳制，上界与有限性无人守，
校验放行的值落库才崩、或落库后毒化：

- **超大计数**：快照 `charCount=10**30` 过 `snapshot_from_dict`
  校验，`save_batch` 抛 `OverflowError` 崩导入（而非整包拒绝的
  `ValueError`）；日明细同病。
- **NaN/inf 毫秒**：实体 `total_ms=NaN` 落库变 NULL 撞 NOT NULL
  约束；`max_ms=inf` 成功落库，MAX 合并永不自愈，导出快照再
  导入被自家有限性校验拒绝。
- **孤立代理 char**：`len==1` 放行，落库 `UnicodeEncodeError`。
- **日行加法溢出**：计数逼近 int64 时 `a + b` 溢出，SQLite
  静默转 REAL（9.22e18），计数类型毒化、导出再导入被拒。
- **SQL 变量上限**：`get_batch`/`mark_synced` 整表 IN 占位符；
  快照条目上限 10 万，库存 SQLite 的
  `SQLITE_MAX_VARIABLE_NUMBER` 默认 32766，本机发行版编译为
  250000 掩盖了问题——Windows/macOS 导入大快照即
  `OperationalError: too many SQL variables`。
- 快照校验还缺日明细已有的 min≤max 一致性与 lastSeen 长度/
  代理检查，毒化行可经快照进库。

## 决策

- **值域单点**（`char_stat.py`，日实体共用）：`MAX_STAT_COUNT
  = 10**15`、`MAX_STAT_MS = 10**18`——远超真实打字量，又给
  日行加法留足 int64 余量。`sanitize_stat_count/ms` 把非数值、
  非有限、负数回 0 并封顶；实体构造即钳制，读回旧毒化行
  （inf max_ms、REAL 计数）同样自愈。错误数钳制为不超过总数
  （error_rate ≤ 100 不变量）。孤立代理 char 构造即
  `ValueError`。`accumulate`/`add` 的增量同过值域、封顶不溢出。
- **导入校验整包拒绝**：快照与日明细的计数/毫秒超上限、代理
  ch 一律 `ValueError` 零写盘；快照补 min≤max 与 lastSeen
  长度（≤64）/代理检查，与日明细同口径。
- **落库封顶与分片**：日行加法 SQL 改 `MIN(cap, a + b)`（计数、
  错误数、总时长三处，两条写入路径同款），与实体 `add` 同
  口径；`get_batch`/`mark_synced` 的 IN 列表 500 一片，
  `mark_synced` 仍在同一事务内逐片更新，原子性不变。

## 验证

- 新增 `tests/test_adr680_char_stats_value_domain.py` 15 则：
  实体钳制/代理拒绝/累积非有限、日行加法封顶、快照与日明细
  超限整包拒绝、NaN/inf 落库往返自愈、日行加法不转 REAL、
  直写毒化行读回自愈、40000 字 IN 分片（超库存变量上限）。
- 相关套件（char_stat/char_daily/daily_detail/snapshot/
  delta_sync）648 passed；全量见提交信息；ruff check/format 过。

## 已知局限

- 上限是防毒化封顶，不是业务配额：真实计数永不触及；触及即
  饱和不再增长（max 合并语义下与「已达上限」一致）。
- `last_seen` 只查长度与代理，不解析格式——旧数据格式宽容
  保留，recent_days 过滤对垃圾值只是不命中，不崩。
- 累计表 save 的 MAX 合并对已毒化的 inf 行靠读回钳制自愈，
  不做启动时全表扫描修复。
