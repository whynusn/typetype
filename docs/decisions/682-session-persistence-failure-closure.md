# ADR-682: 会话落盘失败降级——保存失败不等于成绩丢失

<!-- 状态: accepted | 决策日期: 2026-12-10 | 最后验证: 2026-12-10 -->

> 日期：2026-12-10 ｜ 状态：已接受 ｜ 范围：
> `application/gateways/typing_history_gateway.py`、
> `application/gateways/typing_totals_gateway.py`、
> `presentation/bridge.py`、`main.py`
> 前置：ADR-656 原子写、ADR-679 JSON store 合并、
> ADR-681 历史记录/totals 值域（其已知局限即本轮）。
> 开轮查 CI：typetype PR #55 远端仍 75e2d28，三平台红为已知
> （修复在未推积压内）；voyager SSH Connection closed，
> 待推积压不变（typetype 75e2d28..68d29fe + 本轮、
> hub c525c27..f2fb7b6）。texts/hub PR 未查（PAT 无权限）。

## 背景

探针实证会话结束的落盘链没有任何失败降级：

- bridge `_on_history_record` 先写 totals 再写 history，
  任一 store 抛 `OSError`（磁盘满、只读目录、父路径被
  文件占用）即抛穿 Qt 槽。totals 失败时 history 连尝试
  都没有，而 pending 段号/成绩文本在此前已被清掉，
  这场成绩整体丢失；history 失败时 totals 已计数、
  记录丢失，两边口径不一致，且 `typingHistoryChanged` /
  `historyRecordUpdated` 不再发出，界面停在旧状态。
- 两个网关都无暂存/重试状态：失败即丢，用户腾出磁盘
  空间后也没有任何机制把这场补回去；手动重打一遍
  还会让 totals 重复计数。
- `setTypingHistoryMaxRecords` 直达网关私有
  `_store.save`，截断落盘失败同样抛穿 Slot。

原子写（ADR-656）保证失败时目标文件保持原样，所以
重试天然不会重复落盘——缺的只是暂存与重试口径。

## 决策

- **网关内捕获 OSError 并暂存**：`append_record` /
  `record_session` 改返回 bool。history 暂存待落盘记录
  （新→旧，上限 `max_records`）；totals 暂存增量
  （总增量 + 按日增量，饱和封顶、按日键上限 3660）。
  非 OSError 仍原样抛，不掩盖程序错误。
- **读路径含暂存**：`_load_normalized` 把暂存叠加到
  磁盘值之上（history 暂存排前合并裁上限，totals 增量
  饱和叠加），成绩不因落盘失败从界面消失；落盘成功
  即清空暂存，不重复计数。
- **重试时机**：下一次 `append_record` /
  `record_session`（含 0 增量）自动重试全部暂存；
  新增 `flush_pending()`，bridge 暴露
  `flush_pending_session_data()`，`main.shutdown`
  退出前调用做最后一搏。
- **bridge 两边独立**：totals 与 history 各自尝试、
  失败记 `log_warning`，变更信号与
  `historyRecordUpdated` 照常发出。
- **截断经网关**：新增 `set_max_records()` 收口上限
  更新+立即截断（负上限钳 0），落盘失败返回 False，
  读路径已按新上限裁剪，下次写入时落盘自愈；bridge
  不再直达网关私有字段。

## 验证

- 新增 `tests/test_adr682_session_persistence_failure.py`
  6 则：history 失败暂存可见/重试一次不重复、暂存
  顺序与下次 append 自动重试、totals 失败暂存计数/
  0 增量触发重试不重复、跨日暂存保留 daily 键、
  截断失败不抛且读路径已裁、bridge 两边独立尝试与
  退出 flush 接线。
- 相关套件与全量见提交信息；ruff check/format 过。
  无界面变化（本阶段无截图）。

## 已知局限

- 暂存只在内存：落盘持续失败期间进程退出/崩溃，
  暂存成绩仍会丢（退出前 flush 是最后一搏）。写
  旁路救援文件在磁盘满时同样写不进去，不做。
- 只降级 OSError；store 抛其他异常仍抛穿，属程序
  错误应暴露。
- 其他 JSON store（展开状态/分片进度/偏好等）保存
  失败仍抛错，是否同款降级留作后续候选——那些是
  可再生视图状态，优先级低于成绩数据。
