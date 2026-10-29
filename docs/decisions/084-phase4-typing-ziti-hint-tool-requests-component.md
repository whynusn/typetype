# ADR-084: Phase 4 字帖提示与工具栏请求转发组件化——抽成 TypingZitiHint 与 TypingToolRequests，TypingPage 具名函数区清零（Phase 4-part13）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part12（ADR-072 至 083）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发、载文结果处理、
页面激活恢复、历史记录、pane 文本生命周期、分片配置跳转与分片
状态同步后，`TypingPage.qml` 函数区只剩最后一处具名函数
`refreshZitiHint` 与属性 `currentZitiHint`，另有一处以 ToolLine
为 target 的 Connections（六路工具栏请求转发）仍以页面接线形态
存在。两组各含一个容易在抽取时丢掉的细节：字帖刷新里光标越界
时字符为空串、提示随之为空串的三目判定，且要查的字符由组件内
的光标/文本判定产出、调用方事前无法算出；工具栏转发里
`requestAiText` 从未进过这处 Connections（一直由 ToolLine 实例
自身的 `onRequestAiText` 直调），且原 Connections 以
`typingPage.active` 为转发开关。本轮按同一模式整体抽出，页面
不再定义具名自有函数（根 Keys 处理仍是一行分发，见
TypingShortcuts 注释）。

## 决策

- 新增 `src/qml/typing/TypingZitiHint.qml`（qmldir 注册），
  字帖提示整体迁入，行为逐字保留：
  - `property string currentHint`：原页面属性 `currentZitiHint`
    迁入组件，页面不再持有；ZitiHintBar 的 hintText 与可见性
    改绑组件提示文本；
  - `refresh(zitiEnabled, cursorPos, upperText, hintForChar)`：
    原 `refreshZitiHint` 整体迁入，未启用字帖时提示为空串
    （调用方在 appBridge 为空时传入 zitiEnabled false、
    cursorPos -1，与原 `!appBridge || !appBridge.zitiEnabled`
    守卫等价）；光标越界（< 0 或 >= 文本长度）时字符为空串，
    提示为空串，与原三目判定等价；有字符时提示 = 回调返回的字帖，
    与原 `appBridge.getZitiHint(ch)` 等价；
  - 查帖回调随每次 refresh 调用以函数参数传入，不存为 var
    属性：初版以 `property var hintForChar` 绑定函数值时
    qmllint 报 `use-proper-function` 警告，改函数参数后新组件
    qmllint 0 消息；组件不直引 appBridge / upperPane /
    typingPage，刷新输入一律由调用方供给；
  - 调用点只做机械替换：载文成功接线、光标位置变化与字帖状态
    变化两处 Connections 共 3 处，均从 appBridge 取值后传入。
- 新增 `src/qml/typing/TypingToolRequests.qml`（qmldir 注册），
  工具栏请求转发整体迁入，行为逐字保留：
  - 内部 Connections 以组件的 `toolLine` 属性为 target、
    `active` 属性为开关，页面以 `toolLine: toolLine` 与
    `active: typingPage.active` 供给，与原 Connections 的
    target 与 `enabled: typingPage.active` 守卫等价；
  - 六路转发信号与原 Connections 一一对应（顺序一致）：
    requestShuffle / requestLoadTextFromClipboard /
    requestLoadWenlai / requestRetype / requestOpenSliceConfig /
    requestSendText，组件不直引 appBridge / upperPane /
    typingPage，一律发信号，由页面接信号后执行；原接线体逐字
    搬运（包括 shuffle 与剪贴板载文的无守卫原体、发文的空文本
    守卫与 TypingShareFormatter 组装、复制与成功通知）；
  - `requestAiText` 不在本组件内：它从未进过原 Connections，
    仍由 ToolLine 实例自身的 `onRequestAiText` 直调，本轮不动，
    避免把未进过原接线的信号误收进转发层。
- 调用方改动只做机械替换，不改语义：`TypingPage` 行数
  541 → 542 行（新增两处组件实例与注释，删函数区与原
  Connections，净增 1 行）；页面不再定义具名自有函数。
- 既有组件注释同步：ZitiHintBar 的展示属性注释改为
  “调用方从 TypingZitiHint.currentHint 传入”；
  TypingLoadResultHandler 文件头“载文成功接线”注释改为
  `typingZitiHint.refresh`，避免注释指向已删除的页面函数与属性。

## 不做

- 不动光标/字帖之外的剩余 Connections：LowerPane 焦点同步、
  分片状态同步（sliceStatusChanged / sliceModeChanged）仍在页面，
  是下一批次的收敛对象；
- 不改发文格式组装：仍走 TypingShareFormatter，本轮只搬运接线体；
- 不给工具栏转发加新守卫：shuffle 与剪贴板载文原体无守卫，
  接线原样执行，不借机“顺手加固”造成行为漂移；
- 不改字帖提示的触发时机：仍是载文成功、光标变化、字帖状态
  变化三处，不新增刷新点。

## 验证

- ui_probe 冒烟：53 个目标（新增组件 2 个），加载失败 0、绑定环
  0、警告 0（冒烟覆盖新组件真实加载，含函数参数回调的调用点）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- qmllint：TypingZitiHint 与 TypingToolRequests 均 0 消息；
  TypingPage 仅 Info 级未用导入与 `Unqualified access`（全页既有
  上下文属性模式）；三者均 0 警告（初版 var 函数属性的警告已
  由函数参数设计消除）。
- 新增 `tests/test_qml_typing_ziti_hint_tool_requests.py`（4 测）：
  组件与 qmldir 注册、字帖刷新守卫与越界取字与回调调用、六路
  转发信号与 target/active 守卫与 requestAiText 排除、两组件不引
  业务对象、页面实例与调用点计数与旧函数/旧属性/旧 Connections
  零残留；连同 typing QML 测试（`test_qml_typing_*.py` 12 份与
  `test_qml_pages.py`）共 63 测通过。
- 既有测试同步更新：字帖提示条断言改为 TypingZitiHint.currentHint、
  载文成功接线断言改为 typingZitiHint.refresh、发文接线断言改为
  TypingToolRequests 的 onSendTextRequested（原 Connections 体逐字
  搬运，formatter 参数断言不变）。
- ruff：新测试与改动测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 跟打页接线收尾：下一 Phase 4 批次按同一模式收敛剩余
  Connections（LowerPane 焦点同步、分片状态同步），页面只剩
  组件实例、信号接线与布局；随后评估跟打页重做与分发瘦身
  （Phase 4 后段）的切入点。
