# ADR-683: 其余 JSON store 落盘失败降级——保存失败不等于状态丢失

<!-- 状态: accepted | 决策日期: 2026-12-11 | 最后验证: 2026-12-11 -->

> 日期：2026-12-11 ｜ 状态：已接受 ｜ 范围：
> `integration/open_library_view_state_store.py`、
> `integration/text_slice_progress_store.py`、
> `integration/slice_metrics_prefs_store.py`、
> `ports/slice_progress_store.py`、
> `ports/slice_metrics_prefs_store.py`、
> `application/usecases/slice_progress_usecase.py`、
> `application/usecases/slice_metrics_prefs_usecase.py`、
> `presentation/models/open_library_model.py`、
> `presentation/bridge.py`
> 前置：ADR-656 原子写、ADR-679 JSON store 三方合并、
> ADR-682 会话落盘失败降级（其已知局限即本轮）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，Linux/macOS
> 红为已知（修复在未推积压内），无新评审；voyager SSH
> Connection closed，待推积压不变（typetype
> 75e2d28..cfa67f8 + 本轮、hub c525c27..f2fb7b6）。
> texts/hub PR 未查（PAT 无权限）。

## 背景

探针实证 ADR-679 三方合并的三个 JSON store
（展开状态/分片进度/指标偏好）落盘失败没有任何降级：

- 保存抛 `OSError`（磁盘满、只读目录、父路径被文件
  占用）即抛穿调用方：分片进度 `collect` 与指标偏好
  保存直达 Qt 槽，片切换的 `update_current_slice`
  同样；展开状态靠调用方 try/except 吞错，界面照常
  但状态无重试。
- 三者都无暂存：失败即丢，读回是旧值/默认值/空，
  用户腾出磁盘空间后也没有机制补回；分片进度含
  达标次数与成绩快照，丢了要重打。

原子写（ADR-656）保证失败时目标文件保持原样，
重试天然不重复——缺的只是与 ADR-682 同款的
暂存与重试口径。

## 决策

- **store 内捕获 OSError 并暂存**：三 store 的
  `save_expanded` / `save` / `save_progress` /
  `delete_by_hash_key` 改返回 bool；失败暂存待落盘
  全量状态（本实例意图写入的 dict 深拷贝），
  非 OSError（如不可序列化）仍原样抛、不留暂存。
- **读路径含暂存，baseline 不推进**：有暂存时
  `load` / `load_expanded` 返回暂存（偏好缺键补
  默认同原口径），但三方合并的 baseline 保持落盘
  前快照——若 baseline 随暂存推进，重试时
  `merge_changed` 会把暂存改动误判为「没改过」
  而沿用磁盘旧值，暂存等于白存。`save_progress`
  的读-改-写因此在暂存上累积，删除暂存独有条目
  后落盘不复活。
- **重试时机**：下一次保存自动重试全部暂存；
  新增 `flush_pending()`（无暂存返回 True），
  经用例/模型透传，bridge 的
  `flush_pending_session_data()` 退出前一并重试
  三 store（`main.shutdown` 已接线，不动）。
- **调用方收口**：进度/偏好用例保存失败记
  `log_warning` 并返回 False，不抛穿槽函数；
  展开状态模型去掉 try/except 吞错，改走 store
  暂存契约。端口协议同步 bool 返回与
  `flush_pending`。

## 验证

- 新增 `tests/test_adr683_json_store_persistence_failure.py`
  7 则：进度失败暂存可见/累积/重试三方合并保留
  他方条目、删除暂存独有条目、偏好与展开状态
  失败暂存可见/重试合并他方字段与组、父路径被
  文件占用降级不抛、非 OSError 仍抛且不留暂存、
  退出 flush 覆盖三 store 与模型不再吞错。
- 相关套件与全量见提交信息；ruff check/format 过。
  无界面变化（本阶段无截图）。

## 已知局限

- 暂存只在内存：落盘持续失败期间进程退出/崩溃，
  暂存状态仍会丢（退出前 flush 是最后一搏），
  与 ADR-682 同口径。
- 只降级 OSError；其他异常仍抛穿，属程序错误
  应暴露。
- 未先 load 直接 save 且失败时 baseline 为 None，
  重试是整份写入（与改前 save-without-load 口径
  一致），期间他方改动不合并；正常应用路径
  （进度读-改-写、偏好/展开先 load）不走此路。
- 其余落盘面（练单器/本地文章当前段、条目快照、
  索引缓存、runtime_config）保存失败仍抛或各自
  降级，留作后续候选。
