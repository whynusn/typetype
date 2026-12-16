# ADR-142: 分片源历史分段恢复（重实现）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

用户问“这个我不是实现了吗”：查后是部分实现。物化文本路
（`startMaterializedText`）与联邦 inline 路（`startFederatedEntry` 的
`sliceOpts`）已用历史记录 `rp` 的 `slice_size` / `current_slice` 优先于
面板值，但分片源路（`HubLaunchHandler.startSegmentedSource`，Phase 4
从 `TextLoadHubPage` 逐字搬运而来）仍只用面板的 `sliceSize` /
`startSlice` / `totalSlices`。结果是点“继续上次进度”时，历史里的
每段字数（例如 10）会被面板默认值（例如 100）覆盖，段数与实际
载文都不对。fork wllwwa 37d5d56 修的是旧单体页的同一问题，
直接贴不上组件化后的 `HubLaunchHandler`，故在此重实现，非
cherry-pick。

## 决策

- `startSegmentedSource`：`s = rp || {}`，`size` 取
  `s.slice_size > 0 ? s.slice_size : root.sliceSize`，`index` 取
  `s.current_slice > 0 ? s.current_slice : root.startSlice`，总段数按
  恢复后的段大小重算 `Math.max(1, Math.ceil(request.fullSize / size))`，
  再钳制段号；全文仍 `size = request.fullSize, index = 1`。
- `fullSize` 未知时回退面板总段数，避免 `NaN` 钳制；普通载入
  （`rp` 为空）仍用面板值，行为不变。
- 测试：原“钳制用面板总段数”断言改为“钳制用重算总段数”，
  新增 `test_segmented_source_restores_history_segment_size` 锁死
  rp 优先与重算逻辑；不改 CHANGELOG（用户不可见的恢复路径修正，
  除非用户在继续进度时已踩到该 bug）。

## 后果

- 继续上次进度时分片大小与段号与历史一致；普通载入与全文不受影响。
- 联邦分片路（`segmentIndex` 恒为 1）与物化路不在本次改动内，
  仍按各自原有 rp 口径走。
