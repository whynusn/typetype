# ADR-018: 打字引擎事件溯源（Phase 2a：绞杀式引入）

<!-- 状态: accepted | 决策日期: 2026-10-24 | 最后验证: 2026-10-24 -->

## 背景

TypingService 的状态由 QML 异步 onTextChanged 回调与计时器、按键处理
多路直接改写，顺序敏感且不可追溯：clear() 提前清零导致负数 begin_pos
越界（AGENTS.md 陷阱）、删除顺序、完成态异步窗口残留事件，均属“状态
被调用方顺序污染”同类事故。计时口径（QTimer 150ms 定步长累加，非真实
时钟差，分析 S6）也与状态变更耦合。

## 决策

新增纯领域层模块 `src/backend/domain/typing_events.py`（无 Qt 依赖）：

- 19 种不可变事件（frozen dataclass）：会话生命周期（Started/Stopped/
  Cleared/Reset）、文本与会话属性（TotalCharsSet/PlainDocSet/TextIdSet/
  TextTitleSet/ReadOnlySet/CursorMoved）、计数（KeyCounted/
  BackspaceCounted/CorrectionCounted）、计时（TimeAdvanced）、标点键
  （PunctKeyRecorded）、提交（TextCommitted）、峰值（PeaksUpdated/
  PeaksSnapshotted）、慢字（SlowCharsCaptured）。
- `apply_event(state, event, char_stats)`：旧方法逻辑逐行迁移，时间一律
  取事件携带的 timestamp（回放确定性）；char_stats 为 None 时跳过字符
  统计累积（回放不写脏数据）。
- `replay(events)`：折叠出状态；SessionReset 将累加器换新。
- TypingService 全部变更方法改为“记事件 + apply”，并暴露 `events` 与
  `verify_replay()`；Adapter 完成时直接改 score_data.peak_* 的最后一处
  旁路改为服务方法 `snapshot_peaks()`（PeaksSnapshotted 事件），至此
  TypingState 再无服务外直接写。

等价性保证：`states_equal(replay(log), live)` 在会话脚本、clear/reset、
越界无操作提交、峰值快照四组测试中锁死；全量测试 1235 passed，失败集
与基线逐项一致。

## 不做（留待 Phase 2b/2c）

- 不改行为：回放目前仅用于验证，未用于纠错、去重或重排迟到事件；
  迟到/重复事件的校验与修复是 2b。
- 不改计量语义：key_stroke 仍按文本变化事件计数（adapter
  _emit_typing_signals），物理键计量抽象（evdev / Win32 WH_KEYBOARD_LL /
  macOS）是 2c，需单独决策——改动将影响成绩口径，不可随重构静默带入。
- 不改计时口径：TimeAdvanced 仍为 QTimer 名义步长 0.15s；真实时钟差
  切换时只需改 adapter 的 tick 取值，事件结构不变。
- 事件日志暂不设上限/快照压缩：单会话规模小，长会话压缩留待 2b。

## 后果

新增引擎行为 = 加事件类型 + apply 分支 + 回放等价测试；调试时可直接
打印事件日志复现会话，无需复现用户操作时序。

## Phase 2b 补记（2026-10-24）

- Adapter 载文路径仍有一处服务外直接写（`state.is_started = False`），
  改为 `service.stop()`（SessionStopped 事件）；至此 TypingState 真正再无
  服务外直接写（全仓 grep 验证）。
- 状态所有者增加只读守卫：`handle_committed_text` 在 read_only 时直接
  拒收迟到提交（不入事件日志，`rejected_commits` 计数供诊断），不再只
  依赖 Adapter 的调用方守卫。生产流程中 Adapter 已先行拦截，行为不变。
- 未做：基于内容指纹的重复提交去重——同一文本的合法重打与 IME 回流
  重发在服务层不可区分，需 QML 侧事件身份协议，留待后续协议变更时
  一并设计，不在此处用启发式猜测。
