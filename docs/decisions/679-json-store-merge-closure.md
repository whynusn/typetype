# ADR-679: JSON store 跨进程合并收口——整文件覆盖不等于保存成功

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `utils/file_lock.py`（新单点）、`config/runtime_config.py`
> （改走单点）、`integration/json_typing_history_store.py`、
> `json_typing_totals_store.py`、`open_library_view_state_store.py`、
> `slice_metrics_prefs_store.py`、`text_slice_progress_store.py`、
> `file_trainer_repository.py`、`file_local_article_repository.py`、
> `source_status_store.py`
> 前置：ADR-650 文件锁、ADR-656 原子写、ADR-673 损坏隔离、
> ADR-678 已知局限「其余 JSON store 仍整文件覆盖写」。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （修复在未推积压内），无新评审；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..c4b001b + 本轮、
> hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实证四处同病——单进程内都正确，第二进程一进来就丢数据
（两实例同载快照、各写一笔、后写整份覆盖先写）：

- **历史**：记录 `b` 被后写的陈旧快照整份覆盖丢失。
- **总字数**：110 回退到 105，他方已落盘的 10 字被覆盖。
- **开源文库展开状态**：他方切换的组 `g2` 丢失。
- **分片进度**：他方文本的进度键丢失。

config 已在 ADR-678 用旁路锁 + baseline 三方合并收口，但锁与
合并逻辑长在 runtime_config 内部，其余 store 无从复用，只能
裸奔。练单器/本地文章进度与源状态是内部读-改-写，同样无
跨进程锁（源状态只有线程锁，ADR-675）。

## 决策

- **锁与合并下沉单点**：`utils/file_lock.py` 收
  `lock_file_exclusive`（fcntl.flock / msvcrt 双路，失败降级）、
  `sidecar_lock`（`<name>.lock` 旁路锁持锁至 replace，符号
  链接走真实目标）、`merge_changed`（dict 三方合并）。
  runtime_config 改走单点，旧测试同步指向新单点。
- **外部读-改-写型 store 用 baseline 合并**：load/上次保存
  快照作 baseline，save 时持旁路锁重读磁盘现值再合并，只
  写本实例相对 baseline 的变化，他方期间修改保留：
  - 历史：记录级多重集算术 `new + existing - baseline`，
    任一方新增保留、任一方删除生效、重复记录保数；只做
    并集会复活他方已删记录（收口测试抓到）。
  - 总字数：增量合并，`existing + (new - baseline)`，两
    进程各记一笔都保留；逐日同口径。
  - 展开状态 / 分片偏好 / 分片进度：逐键 `merge_changed`。
  - 无 baseline（未 load 直接 save）保持整份覆盖旧口径；
    磁盘损坏被隔离回空/默认时整份写本实例数据，不让合并
    把未改部分一并丢掉。
- **内部读-改-写型持锁全程**：练单器/本地文章进度
  （保存段落、删除、重命名迁移）与源状态 update/remove
  在旁路锁内完成读-改-写，连续失败计数跨进程不丢增量。

## 已知局限

- baseline 以 store 实例为粒度：同一实例被两条逻辑流交错
  load/save 时 baseline 以最后一次为准（与 config 同口径）。
- 历史合并顺序为本实例顺序优先、他方新增附后，不按记录
  日期重排；同内容记录的增删抵扣无法区分是哪一方。
- 快照/缓存类文件（条目快照、抓取缓存）仍后写胜：内容可
  重新抓取，不属用户数据，不在本轮口径。
- 各数据文件旁多一个空 `.lock` 文件常驻。
- 无界面变化。
