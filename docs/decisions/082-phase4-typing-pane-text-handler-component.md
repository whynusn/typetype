# ADR-082: Phase 4 pane 文本生命周期组件化——四路 pane 操作抽成 TypingPaneTextHandler（Phase 4-part11）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part10（ADR-072 至 081）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发、载文结果处理、
页面激活恢复与历史记录后，`TypingPage.qml` 函数区仍混写着 pane
文本生命周期：`applyLoadedText`（载文落地）、`handleRetypeRequest`
（重打当前段）、`_setUpperTextSafe`（安全设上文）、
`_clearTypingPanes`（分片结算三路共用的清 pane）。四者是同一子系统
的不同入口：都以“清下 pane / 设上文 / 载文回调 / 延迟同步 lastText”
的原语编排而成，且含两个容易在抽取时丢掉的顺序细节——载文落地
必须先清错误、再清下 pane、再安全设上文、再调 handleLoadedText、
再置顶滚动、最后延迟同步；清下 pane 必须用 suppressTextChanged
守卫包裹，否则清空格触发 onTextChanged 计入打字统计。本轮按同一
模式整体抽出，页面函数区不再持有任何 pane 文本操作。

## 决策

- 新增 `src/qml/typing/TypingPaneTextHandler.qml`（qmldir 注册），
  四路编排整体迁入，行为逐字保留：
  - `applyLoadedText(plainText)`：依次发 `clearLoadErrorRequested`、
    `clearLowerPaneRequested`、`setUpperTextRequested(plainText)`、
    `loadedTextRequested(plainText)`、`scrollUpperToTopRequested`、
    `syncLastTextRequested`——与原函数体内六步顺序一致；
  - `handleRetypeRequest(upperText)`：依次发 `clearLowerPaneRequested`、
    `loadedTextRequested(upperText)`、`syncLastTextRequested`；文本
    内容由调用方以调用时上 pane 文本供给，文本对象仍由页面接线
    取 `upperPane.textDocument`，与原内联
    `handleLoadedText(upperPane.textDocument, upperPane.text)` 等价；
  - `clearTypingPanes()`：先发 `clearLowerPaneRequested`，再发
    `setUpperTextRequested("")`（光标归 0 后赋值），与原三处逐字
    相同的清 pane 代码块等价；
  - `setUpperTextSafe(plainText)`：只发 `setUpperTextRequested`，
    不含置顶滚动。
- 组件接口收敛为**编排输入参数与信号**，不直接碰 `appBridge` /
  `upperPane` / `lowerPane` / `typingPage` / `textDocument`（与
  ADR-072 至 081 惯例一致）；pane 原语仍在页面接线（那是原语，
  不是编排判定）：
  - 清下 pane = suppressTextChanged 置 true、text 清空、再置 false；
  - 设上文 = setCursorAndScroll(0, false) 后赋值，避免旧文长光标
    靠后、新文更短时赋值瞬间越界警告；
  - 置顶滚动 = setCursorAndScroll(0, true)，只在载文落地后执行；
  - 延迟同步 lastText 用 Qt.callLater，捕获异步 onTextChanged 事件
    （如 IME preedit 清除）后才同步；
  - 载文回调接线统一守卫 appBridge：原载文落地调 handleLoadedText
    时未守卫，但载文落地只可能由 appBridge 的 textLoaded 信号触发，
    调用时 Bridge 必定存在；重打路径原先守卫，两路在可达状态下
    语义等价。
- 调用方改动只做机械替换，不改语义：载文成功接线调
  `typingPaneTextHandler.applyLoadedText(text)`、AI 局部接线调
  `setUpperTextSafe(text)`、分片结算三路调 `clearTypingPanes()`、
  结束推进重打 / 工具栏重打 / 快捷键重打 / 激活恢复重打四处调
  `handleRetypeRequest(upperPane.text)`；`TypingPage` 行数 582 →
  560 行，函数区只剩分片状态同步、打开分片配置、字帖刷新与状态
  文本切分。
- 既有组件注释同步：TypingLoadResultHandler 与
  TypingActivationHandler 中“调用方执行 …”的注释改为新组件调用，
  避免注释指向已删除的页面函数。

## 不做

- 本轮不动分片状态同步与切分函数（`syncSliceStatus` /
  `syncSliceCriteria` / `sliceStatusPrimaryText` /
  `sliceStatusSecondaryText`）、打开分片配置与字帖刷新——它们是
  下一批次的抽取对象；
- 不把 pane 原语收进组件：组件保持无副作用的编排与信号，动作
  执行仍在调用方；
- 不改 Bridge / 后端注释中“QML 侧 applyLoadedText”的表述所指的
  链路语义（载文落地仍经同一信号链，只是函数归属换成组件）。

## 验证

- `ui_probe` 冒烟：49 个目标（新增组件 1 个），加载失败 0、绑定环
  0、警告 0；TypingPage 与新组件均为 0 消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- `qmllint`：新组件 0 警告；`TypingPage` 0 警告（仅 Info 级
  `Unqualified access`，为全页既有上下文属性模式）。
- 新增 `tests/test_qml_typing_pane_text_handler.py`（4 测）：组件与
  qmldir 注册、六路信号与四路编排顺序、组件不引业务对象、页面
  六路信号接线齐全与 pane 原语对应、全部调用点计数与页面函数
  零残留；连同既有 typing 组件测试共 45 测通过。
- 既有测试同步更新：结束处理（清 pane 断言改为组件调用）、快捷键、
  载文结果、激活恢复四份测试的重打/载文断言改为新组件调用。
- ruff：新测试与改动测试文件 check 与 format check 均通过。
- 全量 pytest：1637 通过，26 失败 + 3 错误 + 4 跳过；失败节点集
  按节点 ID 与 `fail_after.txt` 基线逐项比对无新增失败，基线中
  5 个 ui_probe 项（隔离/场景/冒烟警告）本轮通过，剩余失败均为
  既有环境性失败（更新检查 httpx、内置源、容器装配、规则解释器、
  ui_probe 真机/场景）。

## 后续

- pane 文本生命周期组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页剩余函数（分片状态同步与切分、字帖刷新）与剩余
  Connections 收敛（光标/字帖、LowerPane 焦点、工具栏请求、分片
  状态同步），不再以 pane 操作为单位开新批次。
