# ADR-086: Phase 4 光标/字帖同步组件化——抽成 TypingCursorSync，两路重复刷新体合并为一路信号（Phase 4-part15）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part14（ADR-072 至 085）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发、载文结果处理、
页面激活恢复、历史记录、pane 文本生命周期、分片配置跳转与分片
状态同步、字帖提示与工具栏请求转发、桥接同步接线后，
`TypingPage.qml` 仍有一处光标/字帖状态 Connections：光标位置变化
与字帖状态变化两路。ADR-085 曾把这两路定性为“向已抽出 handler
的薄转发，留在页面是接线层而非残留逻辑”。本轮复核发现该定性
漏掉一个事实：两路原体逐字相同——均调一次
`typingZitiHint.refresh`，且均不读信号参数（光标参数 newPos 被
丢弃，刷新输入事后从 appBridge 重取）。薄转发本身不是问题，
重复体才是：同一刷新在两种触发下语义相同，改一处漏一处即是
漂移。合并转发后页面刷新调用点由 3 处（载文成功 1 + 光标 1 +
字帖状态 1）减为 2 处，载文成功接线不动。

## 决策

- 新增 `src/qml/typing/TypingCursorSync.qml`（qmldir 注册），
  两路 Connections 整体迁入，行为逐字保留：
  - `property var bridge`：页面以 `bridge: appBridge` 供给；
    appBridge 是上下文注入的 QObject、不是 Item，不能用 Item
    类型属性承接，故用 var（与 TypingBridgeSync 惯例一致）；
  - `property bool active`：页面以 `typingPage.active` 供给，
    与原 Connections 的 `enabled: typingPage.active` 守卫等价
    （页面切换后旧事件不干扰）；bridge 为空时 target 亦为空，
    两路信号均不分发；
  - 两路处理体均只发 `zitiRefreshRequested`，不持有刷新输入、
    不直写刷新、不直引 appBridge / upperPane / typingPage /
    typingZitiHint；页面接线在信号到达时从 appBridge /
    upperPane 现取刷新输入（zitiEnabled、getCursorPos、
    upperPane.text、查帖回调），与原两路调用点在信号到达时
    现取的时序一致；
  - 查帖回调不存为 var 属性（qmllint 会对 var 函数属性报
    use-proper-function 警告），随每次刷新调用以函数参数传入，
    与 TypingZitiHint 的约定一致。
- 调用方改动只做机械替换，不改语义：`TypingPage` 行数
  542 → 539 行（删两路 Connections，增一处组件实例与注释，
  净减 3 行）；页面不再有 `onCursorPosChanged` /
  `onZitiStateChanged` 处理体，刷新调用点计数 3 → 2，查帖回调
  计数 3 → 2（part13 测试同步更新）。
- 既有测试同步：part13 测试的刷新调用点与查帖回调计数由 3
  改为 2，注释说明合并原因；其余 part13 断言（守卫、回调随调
  传入、提示条绑定）不变。

## 不做

- 不动载文结果转发与历史记录/跟打结束转发：它们各路原体不同，
  不存在本轮所针对的逐字重复问题，仍留在页面作薄转发；
- 不改守卫：光标/字帖同步仍守卫 active，不借机放宽为无守卫；
- 不改刷新语义：不读 newPos 参数、不提前缓存光标位置，刷新
  输入仍在信号到达时现取；
- 不碰 SettingsPage 的同名 `onZitiStateChanged`（另一页面的独立
  接线，与本组件无关）。

## 验证

- ui_probe 冒烟：见提交信息；加载失败 0、绑定环 0，警告与
  真基线同类同源（Main.qml 既有 propertyCache 警告）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- qmllint：TypingCursorSync 0 警告；TypingPage 仅 Info 级
  未用导入与 `Unqualified access`（全页既有上下文属性模式）。
- 新增 `tests/test_qml_typing_cursor_sync.py`（3 测）：组件与
  qmldir 注册、两路合并为一路信号与守卫与不直引业务对象、
  页面实例与接线与旧 Connections 零残留；连同 typing QML 测试
  与 `test_qml_pages.py` 共通过（见提交信息）。
- ruff：新测试文件与改动测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 跟打页组件化至此：页面剩余逻辑只剩组件实例、薄转发接线
  （向已抽出 handler 的转发，各路原体不同、无重复体）、
  onActiveChanged 两步转发与布局编排；随后评估跟打页重做与
  分发瘦身（Phase 4 后段）的切入点，或转入 TextLoadHubPage
  （1235 行，当前最大单页）组件化的可行性评估——后者不在本轮
  范围内，需先做现状盘点再立项。
