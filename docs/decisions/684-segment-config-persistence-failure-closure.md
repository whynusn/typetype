# ADR-684: 练单器/本地文章当前段与 runtime_config 落盘失败降级

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `integration/file_trainer_repository.py`、
> `integration/file_local_article_repository.py`、
> `ports/trainer_repository.py`、`ports/local_article_repository.py`、
> `application/gateways/trainer_gateway.py`、
> `application/gateways/local_article_gateway.py`、
> `domain/services/trainer_service.py`、
> `application/usecases/load_local_article_segment_usecase.py`、
> `presentation/adapters/trainer_adapter.py`、
> `presentation/adapters/local_article_adapter.py`、
> `config/runtime_config.py`、`presentation/bridge.py`
> 前置：ADR-656 原子写、ADR-679 读-改-写持锁、
> ADR-682/683 落盘失败降级（其已知局限即本轮）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内）；voyager SSH Connection
> closed，待推积压不变（typetype 75e2d28..151eb20 +
> 本轮、hub c525c27..f2fb7b6）。texts/hub PR 未查
> （PAT 无权限）。

## 背景

探针实证 ADR-683 已知局限里的三处落盘面：

- 练单器/本地文章 `save_current_segment` 保存抛
  `OSError` 即抛穿，靠 service/用例 try/except 吞错；
  无暂存，读回旧值/None，用户腾出磁盘后也没有机制
  补回，当前段进度要重找。
- 本地文章 `delete_article`/`rename_article` 先删/改名
  文件再写进度文件，写失败抛错——失败信号与事实
  相反（文件已动），且重命名后新 id 读不到旧段号。
- `runtime_config._save_to_file` 失败只记日志：内存
  状态与 baseline 口径本身正确（失败不推进，下次
  保存三方合并仍对），但最后一次改动失败且之后无
  下次保存时，改动随进程退出丢失，无退出重试。

## 决策

- **两仓储暂存待落盘段号**：`save_current_segment`
  改返回 bool，先记 `_pending`（id -> 段号，只存本
  实例意图改动）再落盘；`OSError` 降级返回 False
  不抛穿。`load_current_segment` 读含暂存。重试
  （下次保存/`flush_pending()`）在旁路锁内读盘后
  只套暂存条目，他方期间写入的进度不被覆盖——
  不需要 baseline 三方合并，暂存本身就是增量。
- **delete/rename 与暂存同口径**：删除丢弃该 id
  暂存（flush 不复活），进度清理写失败不抛（残留
  条目无文章对应）；重命名把暂存迁移到新 id，进度
  迁移写失败时把盘上旧段号转入新 id 暂存待 flush，
  不抛错、不丢段号。
- **runtime_config 待落盘标志**：`_save_to_file`
  改返回 bool，失败置 `_save_pending`、成功清；
  `flush_pending()` 无待落盘直接返回 True（不无故
  写文件），有则重试。`reload()` 以磁盘为准，未
  落盘改动放弃，标志与 `_ui_dirty` 一并清。
- **调用方收口**：trainer service 与本地文章用例
  去掉吞错 try/except；网关/端口协议同步 bool 与
  `flush_pending`（网关对无此方法的仓储回 True）；
  两 adapter 加 `flush_pending_progress`，bridge
  `flush_pending_session_data()` 退出前一并重试
  两仓储与 runtime_config（经 text_adapter 取，
  无则跳过）。

## 验证

- 新增 `tests/test_adr684_segment_config_persistence_failure.py`
  7 则：两仓储失败暂存可见/重试合并他方条目、删除
  丢弃暂存且写失败不抛、重命名迁移写失败转暂存
  补回、父路径被文件占用降级、runtime_config
  失败标志/flush 补回/reload 清除、调用方不再吞错
  与 bridge flush 覆盖静态断言。
- 旧吞错断言同步新契约（本地文章用例、trainer
  网关转发）。相关套件与全量见提交信息；ruff
  check/format 过。无界面变化（本阶段无截图）。

## 已知局限

- 暂存只在内存：落盘持续失败期间进程退出/崩溃，
  暂存仍会丢（退出前 flush 是最后一搏），与
  ADR-682/683 同口径。
- 只降级 OSError；其他异常仍抛穿，属程序错误
  应暴露（runtime_config 维持既有全捕获记日志）。
- 条目快照、索引缓存等可再生缓存面保存失败仍
  各自降级（丢了可重建），不进暂存口径。
