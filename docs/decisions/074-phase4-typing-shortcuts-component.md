# ADR-074: Phase 4 键盘快捷键子系统组件化——跟打页 Shortcut 与按键分发抽成 TypingShortcuts（Phase 4-part3）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1/part2（ADR-072/073）抽出状态条后，`TypingPage.qml`
仍有约 140 行键盘子系统与页面混写：11 个 WindowShortcut 块
（Ctrl/Meta+R/O/U/P/E、Ctrl+D）与 `handleKeyPressEvent` 按键分发
函数（Enter 暂停、Ctrl± 缩放、F2/F3/F4、Ctrl+L/V）。它是跟打页
内聚完整、依赖清晰的又一个子系统，适合按同一模式整体抽出：
本轮后页面不再残留 Shortcut 块与按键分发函数，只剩布局编排
与各 Pane/组件实例及转发接线。

## 决策

- 新增 `src/qml/typing/TypingShortcuts.qml`（qmldir 注册），原
  Shortcut 块与分发函数整体迁入，视觉与行为逐字保留：
  - 11 个 Shortcut 的 sequence / WindowShortcut 上下文不变，
    `enabled` 由原 `typingPage.active` 改为组件属性 `active`
    （调用方绑定 `typingPage.active`，语义不变）。
  - `handleKeyPressEvent` 改名 `handleKeyPress`，全部分支与守卫
    不变（Enter 暂停、缩放钳制仍在调用方做 Math.min/max，
    上限 72 / 下限 8 / 步进 2；F2/F3/F4、Ctrl+L/V 不变；
    Ctrl+R/O/U/D/P/E 仍不写分发分支，由 Shortcut 接管）。
- 组件接口收敛为**属性 + 信号**，不直接碰 `appBridge` /
  `toolLine` / 页面函数（与 ADR-072/073 惯例一致）：属性
  `active`；信号 `randomRequested / prevSegmentRequested /
  nextSegmentRequested / sendTextRequested / aiTextRequested /
  pauseToggled / zoomInRequested / zoomOutRequested /
  sliceConfigRequested / retypeRequested / shuffleRequested /
  clipboardLoadRequested`，由 `TypingPage` 接信号后转发给
  trigger 函数 / toolLine / appBridge（原地保留 wenlaiLoading
  等守卫：trigger 函数内部已有守卫，Ctrl+E / 暂停 / 乱序 /
  剪贴板转发保留原 `if (appBridge)` 守卫）。
- 焦点链路是本轮唯一需要显式保真的点：Keys 事件从输入区沿
  祖先链冒泡到页面根，不会横向到达兄弟组件；因此页面根仍
  保留一行 `Keys.onPressed` 分发（调用组件的 `handleKeyPress`），
  不把 Keys 处理整个搬进组件（搬进去会收不到事件，F3 等
  退化为“必须先点输入区”）。Shortcut 为 WindowShortcut
  上下文，不依赖焦点，放组件内即可生效。
- `TypingPage` 行数 731 → 613 行；页内不再残留 Shortcut 块。

## 不做

- 本轮不动 UpperPane / LowerPane / ScoreArea 等已有组件，也
  不动 TypingPage 的载文 Connections、分片派生函数与
  onActiveChanged 焦点恢复（场景 app_typing_shortcuts 依赖的
  “切回后直接按 F3”仍由 onActiveChanged + 页面根分发保证）。
- 不把缩放状态收进组件：字体配置（FontMetrics）仍属页面，
  组件只发缩放方向信号，钳制逻辑留在调用方。

## 验证

- `ui_probe` 冒烟：40 个目标（新增组件计入发现覆盖），加载失败 0、
  绑定环 0、警告 0；其中新组件与改动后的 TypingPage 均 0 错误 0 警告。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 `tests/test_qml_typing_shortcuts.py`（6 测）：组件与 qmldir
  注册、11 个 sequence 与信号声明、按键分发全分支与无死分支
  （Key_R/Key_P 用词边界断言，避开 Key_Return/Key_Plus 子串
  误判）、页面信号接线与缩放钳制、单分发入口、组件不引
  appBridge/toolLine/页面 id、页内无 Shortcut 残留；既有
  `tests/test_qml_shortcuts.py` 跟随新结构更新断言（sequence
  与 Enter 分发放到组件查，页面查信号接线），意图不变。
- ruff check / format 干净（全仓 4 个 E402 为 HEAD 既有）。
- 全量 pytest 与 `fail_after.txt` 基线逐项比对（见提交信息）。

## 后续

- 跟打页键盘子系统组件化至此收尾；下一 Phase 4 批次按同一
  模式处理跟打页重做中的更大单元（如字体配置抽取或分发瘦身），
  不再以快捷键为单位开新批次。
