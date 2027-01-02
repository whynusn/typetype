# ADR-789: 键盘焦点行在模型晚到/重建后不得缺席

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-786/788 记录的 keyboard-nav 场景
> 间歇抖动根因收口（CI 三轮推送前的本地修复）。

## 背景（实证）

`app-typing-keyboard-nav` 场景本地 3 轮复现 1 轮失败：
切到载文页、本地列表 `forceActiveFocus` 后 `activeFocus`
为 true 但 `currentIndex` 恒 -1，焦点环不亮，Down 只落
首行、Enter 选错行（6 步连锁失败）。

根因是真产品问题，不是测试时序：
`TextSourceListPanel.onSourceItemsChanged` 经
`Qt.callLater(rebuild)` 异步重建，`rebuild()` 末尾无条件
`listView.currentIndex = -1`（不自动选中首行口径）。
获焦在前、重建在后时，获焦补的首行被重建打回 -1，且
不再有获焦事件补回——键盘用户 Tab 进列表后焦点环缺席、
方向键从 -1 起步。同款隐患在全部「获焦补首行」列表上：
模型在获焦后才到（count 为 0 时获焦）同样错过补行。

## 决策

- **TextSourceListPanel.rebuild 保焦点行**：重建前记原
  `currentIndex`；列表正持有键盘焦点且重建后有行时，
  恢复原行（越界钳末行），无原行从首行起。未获焦
  （搜索过滤等）仍 -1，不自动选中口径不变。
- **其余四处 ListView 加 onCountChanged 守卫**（订阅
  管理、开源文库组列表、字体管理、发现页）：与获焦
  守卫同口径，模型晚到/重建后补首行。
- **HistoryArea 加 onRowsChanged 守卫**：行集晚到补
  首行、缩短钳末行；未获焦不自动选行。

## 后果

- 键盘焦点行不再依赖「获焦与模型到达的先后」；
  keyboard-nav 场景修复后本地 5/5 通过（修复前 2/3）。
- 鼠标/未获焦路径逐字不变：不自动选中、高亮等于
  真实选择（ADR-449）口径保留。
- 静态契约测试 `test_adr789_focus_row_rebuild.py`
  锁死六处守卫。
