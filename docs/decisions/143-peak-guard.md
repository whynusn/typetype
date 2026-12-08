# ADR-143: 峰值回放守卫（重实现）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

峰值是速度最高的那一秒。刚开始打字的前 1 秒，分母时间很小，
速度容易虚高，峰值会被第一秒的噪声拉高。fork m205k9b 94a9c84
的原理是对的（`PEAK_DELAY_SECONDS = 1.0`，1 秒内不更新峰值），
但它是直接改旧 `TypingService.update_peaks()` 的，dev 里峰值已
事件源化：`update_peaks()` 只记 `PeaksUpdated` 事件，真正算峰值
在 `typing_events.apply_event()` 里，故直接贴不上，在此重实现。

## 决策

- `typing_events.PEAK_DELAY_SECONDS = 1.0`。
- `apply_event` 的 `PeaksUpdated` 分支：`s.time < 1.0` 时直接返回，
  不更新 `peak_speed` / `peak_key_stroke` / `peak_code_length`；
  1 秒后正常取最大（速度取最大、击键取最大、码长取最小，与原逻辑一致）。
- 时间口径仍是 `TimeAdvanced` 累计值（QTimer 0.15 秒步长），
  单调时钟重实现后时间会更准，但门槛本身不依赖时钟来源；
  live 与回放都走同一分支，故 `verify_replay()` 仍通过。
- 不改 CHANGELOG：峰值是派生指标，1 秒内不计峰值对主速度、
  键准无影响，属内部精度修正。

## 后果

- 第一秒的虚高峰值不再进入峰值；1 秒后峰值口径不变。
- 历史峰值不受影响（已完成会话的峰值快照已落盘，不重算）。
