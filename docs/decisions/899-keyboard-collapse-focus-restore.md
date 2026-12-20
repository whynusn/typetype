# ADR-899: CI 收口（五）——键盘收起组后焦点行落回组头

<!-- 状态: accepted | 决策日期: 2026-12-21 | 最后验证: 2026-12-21 -->

> 日期：2026-12-21 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，开源文库键盘路径（模型只读槽 +
> QML 焦点行恢复 + 场景契约），无界面变化。

## 背景（实证）

PR #55 head 3f6624f4（ADR-898 推送后）CI 十六项
检查十五绿，macOS 一事件失败（另一事件同 head
macOS 全过），唯一失败
`tests/ui_probe/test_scenario.py::test_every_scenario_passes`
（1 failed / 15759 passed）：场景
app-open-library-keyboard 五步 assert 连环失败——
Right 展开断言 groupExpanded 仍 false、Down×3 后
currentIndex 仍 0、classic_sentences 行不存在、
Enter 后 rowSelected 仍 false、载入断言
typingReader 仍是旧文。texts PR #2 全绿、
assetdeck PR #1 全绿、hub PR #2 仅 hub-checks
红（verify 无签名既有治理例外）；无新评审
（Copilot 仍为 2026-12-08 一条）。

推演与五步逐一吻合：Left 在条目行收起组成功，
紧接着的 Right 没能重新展开；Down 在只剩组头
的列表里卡在 currentIndex 0；classic 行不存在；
Enter 落在组头把组展开（行出现但未选中），再
Enter 又收起，载入从未发生。Linux 本地同场景
全过，零间隔连按 Left→Right 变体也全过，收起
后 currentIndex 立刻落 0、组头 rowFocused——
收起删掉当前条目行后，ListView 的
currentIndex/currentItem 清理时序平台间不
一致：macOS 上 Right 到达时当前行或已消失、或
delegate 的 expanded 角色缓存仍是旧值，
`_setCurrentGroupExpanded` 读缓存判定
「已展开」直接返回，Right 被吞。这不只是场景
时序问题：真人键盘用户在条目行按 Left 收起、
立刻按 Right 展开，同样会丢焦点行、吞按键。

另：失败 detail 里 failures（期望 vs 实际）排
在 node/props 之后，测试摘要截断 200 字符恰好
把关键值切掉，CI 日志只剩节点路径。

## 决策

- **展开态问模型真值**：`OpenLibraryListModel`
  复活只读槽 `isExpanded(key)`（ADR-643 因无
  调用方删除，今有 QML 调用方），QML
  `_setCurrentGroupExpanded` 以它判定，不再读
  delegate 的 expanded 角色缓存（角色保留作
  展示）。未知组 False，毒化键走 is_expanded
  既有口径。
- **切换后焦点行确定落回**：模型只读槽
  `groupRowIndex(key, kind)` 给组头/历史行当前
  行号（未知组/毒化键/非 header·history 一律
  -1）；QML `_restoreKeyboardRow` 在左/右键与
  组头/历史行 Enter·Space 切换后把
  currentIndex 设到该行并 forceActiveFocus。
  多组时落回本组组头，不是列表首行；历史行
  切换后行号移位同样落回历史行。焦点行状态
  仍只在 QML 层，模型不持有
  rowFocused/currentIndex（H9 守卫同步新契约，
  推翻其「不新增模型调用」一条）。
- **场景契约**：app-open-library-keyboard 在
  Left 收起断言后加 currentIndex 回组头 +
  组头 rowFocused 两断言，锁死「焦点行不随
  被删行消失」。
- **失败摘要可读**：test_every_scenario_passes
  把 failures 前置再截断，CI 日志直接看得到
  期望与实际。

## 验证

- 新增 tests/test_adr899_keyboard_focus_restore.py
  6 则：isExpanded 真值口径、groupRowIndex
  多组/历史移位/毒化拒绝、QML 接线、场景契约、
  失败摘要前置。H9 守卫与 ADR-643 死面守卫
  同步新契约（isExpanded 有调用方）。
- 目标 + 相关回归（open_library_model / H9 /
  ADR-643 / ADR-551）102 passed；场景本地
  49/49 + 零间隔变体 46/46，零噪声；ruff
  check/format 全仓、ADR 索引/分层/动态执行
  过；全量与基线比对见提交信息。
- 无界面变化、无截图。推送后三平台 CI 复核
  macOS 转绿。
