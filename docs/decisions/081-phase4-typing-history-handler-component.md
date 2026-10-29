# ADR-081: Phase 4 历史记录组件化——onHistoryRecordUpdated 抽成 TypingHistoryHandler（Phase 4-part10）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part9（ADR-072 至 080）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发、载文结果处理
与页面激活恢复后，`TypingPage.qml` 的 `onHistoryRecordUpdated`
仍混写着历史记录子系统：segmentNo 缺失补空（防 TableModel
role 警告）、新记录插第 0 行、超 200 行截断尾部旧行。它是
typingEnded/history Connections 块里最后一处成组的历史判定代码，
且含一个容易在抽取时丢掉的顺序细节：归一化必须在插入之前完成，
插入的即是归一化后的记录；截断必须在插入之后跑（未超限时即是
空操作）。本轮按同一模式整体抽出。

## 决策

- 新增 `src/qml/typing/TypingHistoryHandler.qml`（qmldir 注册），
  历史记录判定整体迁入，行为逐字保留：
  - `property int maxRows: 200`：原页面 `historyMaxRows` 迁入组件，
    页面不再持有；
  - `handleRecord(newRecord)`：segmentNo 为 undefined 时先补 `""`，
    再发 `insertRecordRequested(newRecord)`，最后发
    `trimRecordsRequested(maxRows)`——插入在前、截断在后，与原
    内联 insertRow + while 顺序一致；截断信号无条件发出，原
    while 在未超限时即是空操作，语义等价；
  - `insertRecordRequested(var record)` / `trimRecordsRequested(int maxRows)`：
    调用方分别执行 `insertRow(0, record)` 与 removeRow 循环。
- 组件接口收敛为**判定输入参数与信号**，不直接碰 `appBridge` /
  `upperPane` / `lowerPane` / `typingPage` / `historyArea` /
  `tableModel`（与 ADR-072 至 080 惯例一致）；var 类型信号已有
  `RepoEntriesPanel.entryClicked(var entry)` 先例。
- 调用方改动只做机械替换，不改语义：页面 `onHistoryRecordUpdated`
  缩为一行组件调用；后台定时器守卫（Connections 的
  `enabled: typingPage.active`）仍在页面，不属于本组件；
  `onTypingEnded` 分片结果收集与分支判定仍走 TypingEndedHandler，
  本轮不动。
- `TypingPage` 行数 573 → 582 行：组件实例与两路信号接线新增的
  行数多于内联历史代码省下的行数，行数不是本轮目标——归一化与
  上限判定彻底离页才是（与 part9 相同的取舍）。

## 不做

- 本轮不动其余 Connections（光标/字帖、LowerPane 焦点、工具栏
  请求、分片状态同步）与页面其余函数；分片状态文本切分函数与
  pane 操作函数（`applyLoadedText` / `handleRetypeRequest` 等）
  留待后续批次。
- 不把插入与截断的表模型操作收进组件：组件保持无副作用的判定
  与信号，动作执行仍在调用方。

## 验证

- `ui_probe` 冒烟：48 个目标（新增组件 1 个），加载失败 0、绑定环
  0、警告 0；TypingPage 与新组件均为 0 消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- `qmllint`：新组件 0 警告；`TypingPage` 0 警告（仅 Info 级
  `Unqualified access`，为全页既有上下文属性模式）。
- 新增 `tests/test_qml_typing_history_handler.py`（3 测）：组件与
  qmldir 注册、两路信号与归一化-插入-截断顺序、组件不引业务对象、
  页面两路信号接线齐全与动作对应、页面转发唯一且无判定残留、
  页面历史上限常量零残留；连同既有 typing 组件测试共 41 测通过。
- ruff：新测试文件 check 与 format check 均通过。
- 全量 pytest：1633 通过，26 失败 + 3 错误 + 4 跳过；失败节点集
  按节点 ID 与 `fail_after.txt` 基线逐项比对无新增失败，基线中
  5 个 ui_probe 项（隔离/场景/冒烟警告）本轮通过，剩余失败均为
  既有环境性失败（更新检查 httpx、内置源、容器装配、规则解释器、
  ui_probe 真机/场景）。

## 后续

- 历史记录组件化至此收尾；下一 Phase 4 批次按同一模式处理
  跟打页剩余 Connections 收敛（如光标/字帖、LowerPane 焦点、
  工具栏请求、分片状态同步），不再以历史记录为单位开新批次。
