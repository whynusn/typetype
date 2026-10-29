# ADR-073: Phase 4 剩余状态条组件化——跟打页四块内联条抽成组件（Phase 4-part2）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1（ADR-072）抽出分段状态条后，`TypingPage.qml` 仍有四块
内联展示条：AI 生成提示条、已暂停提示条、字帖提示条（zitiHintBar）、
底部合计条（typingTotalsBar）。四块均为纯展示、无交互，依赖清晰，
适合按同一模式一次性收尾：本轮后 TypingPage 不再残留内联状态条，
页面只剩布局编排与各 Pane/组件实例。

## 决策

- 新增 `src/qml/typing/` 四个组件（qmldir 注册），原内联块整体迁入，
  视觉与行为逐字保留：
  - `AiLoadingBar.qml`：AI 生成提示条（BusyIndicator + “AI 正在生成文本”），
    纯静态，无属性、无信号。
  - `PausedBar.qml`：已暂停提示条（居中“已暂停”），纯静态，无属性、无信号。
  - `ZitiHintBar.qml`：字帖提示条，展示属性 `schemeText / hintText`
   （调用方从 `appBridge.zitiCurrentScheme / typingPage.currentZitiHint` 传入）。
  - `TypingTotalsBar.qml`：底部合计条，展示属性 `titleText / statsText`
   （派生文案仍由调用方拼好后传入，与 SliceStatusBar 保留派生函数在
    调用方的惯例一致；无 appBridge 时 statsText 为空串，与原内联行为一致）。
- 组件不直接碰 `appBridge`；可见性与外层 Layout 仍由调用方控制
  （与 ADR-072 一致）：AI 条仅 `aiTextLoading` 时显示、暂停条仅
  `typingPaused` 时显示、字帖条仅 `zitiEnabled && currentZitiHint 非空`
  时显示、合计条常驻。原字帖条可见条件引用的内部 id
  `zitiHintText.text` 改为调用方直接读 `typingPage.currentZitiHint`
 （同一事实源，无语义变化）。
- `TypingPage` 行数 825 → 731 行；页内不再残留内联 Rectangle 状态条。

## 不做

- 本轮不动 UpperPane / LowerPane / ScoreArea 等已有组件，也不动
  TypingPage 的键盘处理、载文 Connections 与分片派生函数。
- 不把四块静态/展示条合并成一个“通用状态条”：四者文案、配色、
  边框语义各不相同，合并只会换来条件分支，不产生复用。

## 验证

- `ui_probe` 冒烟：39 个目标（新增 4 个组件计入发现覆盖），加载失败 0、
  绑定环 0、警告 0；其中新组件与改动后的 TypingPage 均 0 错误 0 警告。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 `tests/test_qml_typing_status_bars.py`（5 测）：组件与 qmldir
  注册、展示属性声明、页面实例绑定一一对应、组件不引 appBridge、
  页内无旧内联块残留；与 part1 测试合计 11 过。
- ruff check / format 干净（新测试文件；QML 无 Python 改动）。
- 全量 pytest 与 `fail_after.txt` 基线逐项比对（见提交信息）。

## 后续

- TypingPage 状态条组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页重做中的更大单元（如输入/阅读 Pane 的进一步拆分或
  分发瘦身），不再以状态条为单位开新批次。
