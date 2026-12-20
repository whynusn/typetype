# ADR-898: CI 收口（四）——FetchDeadline 剩余量钳总预算

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，utils/ott_sdk 两份 FetchDeadline，
> 无界面变化。

## 背景（实证）

PR #55 head 265bb12d（ADR-897 推送后）CI 十六项
检查：十五项双事件全绿，Windows 一事件失败
（另一事件 Windows 成功），失败恰 3 例——
`test_capped_timeout_poison[inf/nan/base2]` 断言
`30.000000000000057 <= 30` 不成立。texts PR #2
全绿、assetdeck PR #1 全绿、hub PR #2 仅
hub-checks 红（verify 无签名既有治理例外）；
无新评审（Copilot 仍为 2026-12-08 一条）。

根因：`remaining()` = `(start + total) - now`。
Windows 单调钟粒度粗，构造与首读落在同一 tick
时 now == start，浮点加法舍入使
`(start + 30) - start` 可超 30（本机确定性复现：
start=500.49469980918883 时恰得 CI 实测的
30.000000000000057）。Linux/macOS 单调钟细粒度、
now > start，超额被已流逝时间吃掉，故只在
Windows 间歇出现（同 head 另一事件即全绿）。

## 决策

- **剩余量钳总预算**：utils 与 ott_sdk 两份
  `FetchDeadline.remaining()` 一律
  `min(total_s, end - now)`——剩余量永不大于
  总预算，时钟回拨同款钳住；正常倒计时与过期
  负值逐字不变。`capped_timeout` 各阶段随之
  永不超总预算。
- **毒化 fail-closed 补齐**：`_end` / `total_s`
  事后被改成 NaN/inf/串/None/bool/容器/非正数
  一律按到期（remaining=0）；`_end` 改成巨数
  被总预算钳住。utils 份此前 `_end` 毒化会裸
  参与减法（NaN 剩余绕守卫），与 ott_sdk 份
  （ADR-724）同口径收口。
- 其余 deadline 减法面（ott_script_runner
  seccomp 探针、subprocess_output 等待）只作
  select/wait 超时、无上限断言，epsilon 超额
  无害，不动。

## 验证

- 新增 tests/test_adr898_deadline_remaining_clamp.py
  37 则：CI 同值确定性复现、capped_timeout 四
  阶段不超总预算、时钟回拨、两份毒化矩阵、
  正常倒计时不变。
- 目标 + 相关回归（ADR-723/724/666）288 passed；
  ruff check/format 全仓、ADR 索引/分层/动态
  执行过；全量与基线比对见提交信息。
- 无界面变化、无截图。推送后三平台 CI 复核
  Windows 转绿。
