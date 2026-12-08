# ADR-078: Phase 4 分片导航触发组件化——trigger* 三函数抽成 TypingSegmentNavigator（Phase 4-part7）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1 至 part6（ADR-072/073/074/075/076/077）抽出状态条、
快捷键、字体配置、通知、发文格式与结束处理后，`TypingPage.qml`
仍混写着分片导航触发子系统：`triggerRandomWenlaiText` /
`triggerPrevSegment` / `triggerNextSegment` 三个函数，内含
wenlaiLoading 守卫与晴发文段/分片段二选一判定，被快捷键接线
与工具栏载文入口两处调用。它不属于页面布局编排，适合按同一模式
整体抽出：本轮后页面不再残留任何导航触发函数定义与分支判定，
只剩组件实例、信号接线与判定输入供给。

## 决策

- 新增 `src/qml/typing/TypingSegmentNavigator.qml`（qmldir 注册），原
  三个 trigger 函数的全部判定整体迁入，行为逐字保留：
  - `requestRandom(wenlaiLoading)`：加载中静默返回，否则
    `randomRequested`；
  - `requestPrev(wenlaiLoading, isWenlaiActive, sliceMode)` /
    `requestNext(...)`：加载中静默返回；`isWenlaiActive` 且非分片
    模式时发晴发文段信号（`prev/nextWenlaiRequested`），否则发
    分片段信号（`prev/nextSliceRequested`）。
- 组件接口收敛为**判定输入参数与信号**，不直接碰 `appBridge` /
  `toolLine` / `typingPage`（与 ADR-072 至 077 惯例一致）：判定输入
  一律由调用方以参数传入，appBridge 调用一律由页面信号接线执行；
  appBridge 为空时调用方按原逻辑传入默认值（wenlaiLoading false、
  其余 false），信号接线内再守卫 appBridge 为空不执行——与原
  trigger 函数 appBridge 为空时无动作等价。
- 调用方改动只做机械替换，不改语义：删除页面三个 trigger 函数
  定义；快捷键三路接线与工具栏 `onRequestLoadWenlai` 改调组件
  函数并供给完整判定输入；信号接线五路动作与原函数体逐一对应
  （随机→`loadRandomWenlaiText`、上一段晴发文→
  `loadPrevWenlaiSegment`、上一段分片→`loadPrevSlice`、下一段
  晴发文→`loadNextWenlaiSegment`、下一段分片→`loadNextSlice`）。
- `TypingPage` 行数 558 → 554 行：三函数删除节省的行数被组件实例
  与五路信号接线部分占去，导航触发判定彻底离页。
- 受影响的既有测试随接线同步更新（不是放宽断言）：快捷键组件
  测试三路转发目标改为 `typingSegmentNavigator.request*(`，QML
  快捷键桥测试两处 trigger 断言改为组件函数调用断言；新测试
  `tests/test_qml_typing_segment_navigator.py`（3 测）锁死组件信号、
  全部分支、页面五路接线与 trigger 函数零残留。

## 不做

- 本轮不动分片状态条自身的导航按钮接线（`SliceStatusBar` 的
  `onPrevSliceRequested` / `onNextSliceRequested` 直接调分片
  appBridge 方法，那是纯分片导航，不含晴发文段二选一判定），
  也不动载文 Connections 的信号处理本身与 `onActiveChanged`
  焦点恢复（留待后续批次）。
- 不把分片导航的 appBridge 调用收进组件：组件保持无副作用的
  纯判定，动作执行仍在调用方。

## 验证

- `ui_probe` 冒烟：45 个目标（新增组件 1 个），加载失败 0、绑定环
  0、警告 0；TypingPage 与新组件均为 0 消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 `tests/test_qml_typing_segment_navigator.py`（3 测）：组件与
  qmldir 注册、五信号与全部判定分支、组件不引业务对象、页面
  五路信号接线齐全与动作对应、页面 trigger 函数零残留、快捷键
  与工具栏调用点供给完整判定输入；连同既有 typing 组件测试与
  QML 快捷键桥测试共 29 测通过。
- ruff：新增与改动测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息中的基线比对结果；失败集与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 分片导航触发组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页剩余的更大单元（如载文 Connections 收敛或
  `onActiveChanged` 焦点恢复收敛），不再以导航触发为单位开新批次。
