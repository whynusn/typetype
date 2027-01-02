# ADR-675: 后台任务在途/失败真相收口——清脏不等于落库、去重锁可被击穿

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `domain/services/char_stats_service.py`（在途批次认领/回脏）、
> `utils/inflight.py`（在途去重单点，新增）、
> `integration/ott_cached_fetcher.py` /
> `integration/ott_repo_manifest.py`（刷新去重迁移 + submit
> 失败摘除）、`application/services/snapshot_catalog_service.py`
> （调度在途去重）、`integration/source_status_store.py`
> （RMW 加锁）、`integration/refresh_scheduler.py`
> （`_running` 回滚）
> 前置：ADR-673/674 同族「已提交不等于已落库」。开轮查 CI：
> typetype PR #55 远端仍 75e2d28，三平台红为已知（ADR-648
> 已修、ADR-640–674 未推）；voyager SSH Connection closed，
> 待推积压不变（typetype 75e2d28..90028e4 + 本轮、hub
> c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实测四处同病——后台任务的「在途」状态没有真相登记：

- **字统计清脏先于落库**：`flush_async` 先清 `_dirty` /
  `_daily_pending` 再 submit。submit 抛错 → 击键永久丢失，
  关机 `flush()` 也救不回；任务排队未跑时 `export_snapshot`
  漏行；`entries` 是 `_cache` 可变对象别名，提交后击键改写
  已提交快照，worker 逐字段读不持锁可撕裂。同步
  `_flush_daily` 先 `clear()` 后 `add_daily_batch`，落库失败
  （磁盘满）日行丢失而累计已写，两表口径永久分叉。
- **刷新去重锁可击穿**：两处复制的 `dict[key, Lock]`，
  release 先 `lock.release()` 再 pop 登记，两步非原子。
  确定性交错：第二者拿到同一把锁后第一者的 pop 删掉其
  登记，第三者拿到新锁——同 key 双刷新并发。submit 抛错
  时异常穿透 stale 缓存读路径（本应回旧值），且登记残留，
  该 key 本会话永不再刷新。
- **调度无在途去重**：`scheduled_tick` 只在单次 tick 内按
  authority 去重；tick 60s 而单次刷新预算可达 120s，到期
  判定在成功前不变，3 次 tick 同源排队 3 份，并发物化撞
  `source_status_store` 无锁读-改-写（20 线程并发失败
  `consecutive_failures` 只记到 1）。
- **调度器启动毒化**：`RefreshScheduler.start()` 先置
  `_running=True` 再建 QTimer，建失败不回滚，后续
  `start()` 永久 no-op。

## 决策

- **在途批次认领（字统计）**：`flush_async` 拷贝快照
  （`dataclasses.replace`，不再别名）成一个 `_FlushBatch`
  登记在途后单任务提交（旧两任务合并；ADR-550 测试的提交
  次数断言 2→1）。认领是 pending→running 单次状态迁移，
  worker 与同步 `flush()` 共用 `_execute_batch`：同步
  flush（导出/关机）先收割在途——pending 的本线程认领
  执行（不等队列，单线程池不死锁，队列任务随后跳过，
  日行加法只执行一次），running 的等完成通知。失败回脏：
  累计重新标脏（以 `_cache` 当前值为准），日行增量加法
  合并回 pending（不覆盖提交后新累计）；submit 失败摘除
  登记 + 回脏 + 留痕，不穿透打字完成路径。同步
  `_flush_daily` 改先落库后清空。
- **在途去重单点**：`utils/inflight.InflightKeys`——一把锁
  护一个在途集合，`try_acquire` 的查+登记与 `release` 的
  摘除各自原子，没有可击穿的中间态。两处刷新去重迁移至
  此（旧 `_acquire/_release_refresh_lock` 私有面保留，令牌
  改为不透明对象）；`_submit_refresh` 带 key，submit 失败
  摘除登记 + 留痕，不穿透 stale 读路径。
- **调度在途去重**：`scheduled_tick` 按 authority 登记
  在途，任务 finally 摘除；submit 失败摘除待下个 tick
  重试。手动 `refresh_source` 不受调度登记限制（用户显式
  刷新不排队等待调度任务）。
- **状态存储加锁**：`SourceStatusStore.update/remove` 持
  RLock（update 内调 get），并发失败计数不再互相覆盖。
- **启动回滚**：QTimer 建失败时 `_running=False`，Qt 就绪
  后可重试 start。

## 已知局限

- 同步 flush 认领 pending 批次时持 `_state_lock` 执行落库，
  期间 accumulate 阻塞——与旧同步 flush 同口径（导出/关机
  路径，非打字热路径）。
- 批次失败回脏后无自动重试定时器：靠下次 flush_async /
  同步 flush / 关机重试；进程在失败后、重试前被杀仍丢
  该批（与任何内存脏数据同界）。
- 手动刷新与调度刷新仍可同源并发（有意：手动不等待）；
  状态存储已加锁，快照物化本身的并发写靠原子写收敛。
- 多进程同库（双开 GUI）不在本轮：累计覆盖写丢计数与
  并发导入 IntegrityError 已探针实证，另轮决策（单实例
  锁 vs 合并语义）。

## 验证

- 新增 `tests/test_adr675_inflight_truth_closure.py` 12 则：
  submit 失败回脏 + 关机重试、在途导出不漏行 + 日行只加
  一次、快照拷贝非别名、worker 日行失败回脏重试、同步
  日行失败保留 pending、flush 等 running 批次、InflightKeys
  20 线程单持有者、fetcher submit 失败回 stale + 不毒化、
  调度三 tick 只排一份 + 完成后可再调度、调度 submit
  失败不毒化、状态存储 20 线程失败全计数、调度器启动
  失败回滚。
- 旧测试同步：ADR-550 提交次数 2→1（批次合并）、
  ADR-586/589 `_submit_refresh` 新签名、ADR-557 降级后
  `_running` 断言 True→False（旧断言锁定的正是毒化语义）。
- 全量 11628 passed / 1 failed（即 ADR-557 旧断言），
  修复后该文件与本轮测试 58 passed；合计 11629 =
  上轮 11617 + 新增 12，基线空、新增失败 0。
  ruff check/format、分层、动态执行、ADR 索引 --check 过。
- 无界面变化（后台任务语义收口，QML 无改动）。
