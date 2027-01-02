# ADR-678: 跨进程持久化真相收口——锁与合并口径不等于不丢数据

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `integration/sqlite_char_stats_repository.py`（累计表 max 合并 +
> 日导入回执先行）、`utils/atomic_write.py`（符号链接写穿）、
> `config/runtime_config.py`（旁路锁 + 三方合并）
> 前置：ADR-650 配置文件锁、ADR-656 原子写单点、ADR-677 已知局限
> 跨进程面。开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红
> 为已知（修复在未推积压内），无新评审；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..ae9d200 + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实证四处同病——单进程内都正确，第二进程一进来就丢数据：

- **累计表绝对覆盖**：`save`/`save_batch` 整行覆盖。两进程各持
  启动时快照累积，陈旧一方后落盘把另一方已落盘计数整行回退
  （探针 110 → 50）。日表早已是加法合并，累计表同步合并
  （`CharStat.merge`）也早已是 max 口径，唯独落盘是覆盖。
- **日导入先查后写**：`apply_daily_import` 先 SELECT 查重、后
  INSERT 回执，DEFERRED 事务里 SELECT 不持写锁，两进程可同时
  查无此纹，后写一方在回执 INSERT 撞 `IntegrityError` 而非
  干净返回 False（already_imported）。
- **符号链接被替换**：`atomic_write` 的 `os.replace` 把链接
  本身换成普通文件。用户把 config/数据链接到同步目录的布置
  被一次保存静默拆掉，真实文件停在旧内容、链接路径变成
  本地新文件，两边从此分叉且无任何报错。
- **config 锁与快照**：锁加在 config.json 本身句柄上，commit
  前为绕 Windows 不能替换被打开文件先 close——锁随句柄关闭
  释放，「replace 在持锁范围内」并不成立。且保存整份覆盖
  启动时快照（仅 ui 有特例）：他方改 `typing_history_max_records`
  为 111，本实例无关保存后回 2000。POSIX 侧 `lockf` 记录锁
  同进程不互斥、关任一 fd 即释放，同进程两线程也串行不了。

## 决策

- **累计表 max 合并**：`save`/`save_batch` 的 ON CONFLICT 改
  与 `CharStat.merge` 同口径（计数/总时长/max/last_seen 取
  max，min 忽略 0 取最小）。不回退已落盘数据；显式恢复走
  `replace_all` 不受影响。增量精确相加需 flush 传 delta
  （日表已是加法），累计 delta 化留后续——max 合并下两进程
  各 +10 仍只记 +10，不再回退到旧值。
- **回执先行**：`apply_daily_import` 先
  `INSERT ... ON CONFLICT(fingerprint) DO NOTHING` 拿写锁，
  rowcount=0 整包拒绝返回 False；日行合并失败同事务回滚
  回执，重试可导入。只吞指纹冲突——`INSERT OR IGNORE` 会
  一并吞 NOT NULL 等真错误（收口测试抓到），不用。
- **符号链接写穿**：`resolve_write_target` 解析链接到真实
  目标（悬空链接按指向路径落盘、链式解到底），stage/commit/
  copy 全入口统一；staged 建在链接目录而真实目标在别处时
  commit 前在目标目录重 staged，避免跨文件系统 replace。
- **config 旁路锁 + 三方合并**：锁改加同目录 `config.json.lock`
  （目标是链接时锁与读写/隔离都走真实目标），目标文件全程
  不打开，锁持有到 replace 落盘；POSIX 改 `flock`（按 open
  file description 互斥）。保存改三方合并：baseline 为加载/
  上次保存快照，只写本实例相对 baseline 改过的键（dict 逐键
  递归，列表整值），他方期间修改与未知字段保留、本实例删
  键不复活、磁盘删键不复活；无 baseline 首次落盘整份写入；
  `_ui_dirty` 仍强制本实例 ui。副作用：replace 失败不再
  预建空 config.json（旧 a+ 句柄的副产品），旧测试同步。

## 已知局限

- 累计表仍非 delta 加法：双进程并发累积少记（不回退）。
- 其余 JSON store（历史/进度/源状态等）仍整文件覆盖写，
  双进程 lost-update 未收口；单实例锁属产品口径，不擅自决定。
- config 三方合并以键为粒度：同一列表（如 source_repos）
  两边都改时后写整表胜；同字段两边都改后写胜（无冲突提示）。
- 锁文件 `config.json.lock` 常驻配置目录（空文件）。
- 无界面变化。
