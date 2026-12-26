# ADR-685: 条目快照 / 源状态落盘失败真相

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `integration/entry_snapshot_store.py`、
> `integration/source_status_store.py`、
> `ports/entry_snapshot_store.py`、`ports/source_status_store.py`、
> `application/services/snapshot_catalog_service.py`、
> `presentation/adapters/registry_adapter.py`、
> `presentation/bridge.py`
> 前置：ADR-656 原子写、ADR-667 缓存配额、ADR-679 跨进程锁、
> ADR-682–684 落盘失败降级（其「可再生缓存不进暂存口径」
> 的边界在本轮细化：不暂存内容，但失败真相不能丢）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审；texts PR #2
> CI 绿、hub PR #2 schema/hub-checks 红为已知（修复
> f2fb7b6 在未推积压、verify 无签名为治理例外）；voyager
> SSH Connection closed，待推积压不变（typetype
> 75e2d28..691f18b + 本轮、hub c525c27..f2fb7b6）。

## 背景

探针实证两处静默吞错把失败报成成功：

- 快照 `save` 捕获 `OSError` 后静默返回，物化层无从知晓：
  刷新照常记入 `last_refresh_ok`、源状态记 ok，还执行
  `prune_stale` 把旧快照删掉——新条目根本没落盘，旧内容
  也被清掉，列表只剩更少的旧条目且界面报成功。
- 源状态 `update` 同样静默吞错：写失败后 `get` 回
  unknown，连续失败计数每次从盘上旧值重来（失败期间
  永远记不到 2），`remove` 删除失败时盘上残留下一读
  就复活。

## 决策

- **快照 save 回 bool，物化层承接真相**：条目非法 /
  落盘 `OSError` 回 False。条目内容可重新抓取、单源可达
  两万条，不暂存大 payload；任一条目落盘失败即整源
  物化失败——不 prune（旧快照是此时唯一可打的内容）、
  不记 ok、记 failed（本地保存失败文案）使下轮
  revalidate 必重试，部分已落盘条目保留。显式 False
  才计失败（旧替身回 None 按成功，ADR-683 同口径），
  无 entry_id 条目本就不落盘、不计失败。
- **源状态暂存待落盘**：`update` 改回 bool，失败暂存
  全量状态（小 dict），`get` / `list_all` 读含暂存、
  连续失败在暂存上累加；下次 update 自然重试，
  `flush_pending()` 退出前重试。flush 时盘上已有更新
  的 `last_checked_at`（他方写入）则暂存作废不回退。
  旁路锁本身拿不到时无锁降级计算并暂存。
- **删除墓碑**：`remove` 先丢暂存，unlink 失败记墓碑，
  读路径排除盘上残留，`flush_pending` 重试 unlink；
  墓碑后 update 清除墓碑，flush 不误删新状态。
- **退出接线**：catalog `flush_pending_status()` 经
  registry adapter 透传，bridge
  `flush_pending_session_data()` 一并调用。端口协议
  同步 bool 与 `flush_pending`。

## 验证

- 新增 `tests/test_adr685_snapshot_status_persistence_failure.py`
  8 则：save 失败回 False、物化失败保留旧快照不 prune
  且记 failed / 恢复后重试成功、部分失败整源失败、
  状态暂存可见与计数累加 / flush 补回、flush 不覆盖
  他方更新、删除墓碑与 flush 重试、墓碑后 update、
  catalog/adapter/bridge flush 接线。
- 相关套件与全量见提交信息；ruff check/format 过。
  无界面变化（失败走既有源级 failed 展示面）。

## 已知局限

- 快照内容不暂存：落盘持续失败期间新条目不可见，
  靠 failed 状态驱动下轮重新物化（重新抓取），不做
  内存 payload 暂存（两万条上限下内存不可控）。
- 状态暂存只在内存：持续失败期间进程退出仍丢，
  退出前 flush 是最后一搏，与 ADR-682–684 同口径。
- 快照 `clear_authority` 删除失败仍静默：孤儿清理在
  每次 `list_cached` 重试，自愈；删订阅路径漏清由
  同一清理兜底。
