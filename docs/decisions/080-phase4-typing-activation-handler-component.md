# ADR-080: Phase 4 页面激活恢复组件化——onActiveChanged 抽成 TypingActivationHandler（Phase 4-part9）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1 至 part8（ADR-072 至 079）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发与载文结果处理后，
`TypingPage.qml` 的 `onActiveChanged` 仍混写着页面激活恢复子系统：
切回本页焦点交回输入区、分片状态与达标条件同步、首次激活复位
（标题/序号回写与启动源自动载文）、readOnly 恢复（重打或重载文）
四路动作与判定分支。它是页面里最后一处成组的状态恢复代码，
且含一个容易在抽取时丢掉的时序细节：首次激活的载文是同步调用，
`requestLoadText` 内部的 `prepare_for_text_load()` 会立即把
`textReadOnly` 置 `true`，原内联恢复分支读的是执行完首次载文后
的 live 状态——若抽取时把 `textReadOnly` 只作一次调用时快照传入，
首次激活 + readOnly + 上 pane 为空 + 有 startupKey 的边角下会
丢掉原代码会发出的第二路载文。本轮按同一模式整体抽出，并用
两步调用保住该时序。

## 决策

- 新增 `src/qml/typing/TypingActivationHandler.qml`（qmldir 注册），
  激活恢复判定整体迁入，行为逐字保留：
  - `property bool firstActivation: true`：原页面属性迁入组件，
    页面不再持有；
  - `handleActivated(active, hasBridge, sliceMode, startupKey)`
    （第一步）：非激活直接返回；先发 `focusInputRequested` 与
    `sliceSyncRequested`（原顺序：焦点在前、同步在后；调用方
    在接线里做 `Qt.callLater(lowerPane.focusInput)` 与
    `syncSliceStatus` / `syncSliceCriteria`）；有 Bridge 且非分片
    模式且首次激活时翻转标记、发 `resetTitleAndIdRequested`
    （调用方执行 `setTextTitle(defaultTextTitle)` 与
    `setTextId(0)`），有 startupKey 时发
    `loadTextRequested(startupKey)`，无可用本地来源时不发载文，
    避免空 key 触发“未知文本来源()”误报；无 Bridge 时标记保持
    true，与原守卫等价；
  - `handleReadOnlyRecovery(active, hasBridge, textReadOnly,
    loadErrorMessage, upperTextLength, startupKey)`（第二步）：
    非激活、无 Bridge 或非 readOnly 直接返回；无载文错误且上
    pane 有文本时发 `retypeRequested`（调用方执行
    `handleRetypeRequest`），否则无错误且有 startupKey 时发
    `loadTextRequested(startupKey)`。
- 两步调用的顺序不可调换：页面 `onActiveChanged` 必须先调
  `handleActivated`、再以新鲜的 `appBridge.textReadOnly` 调
  `handleReadOnlyRecovery`，两步之间不得插入其他改动 Bridge
  状态的动作——这是保住原内联“首次载文同步置 readOnly 后恢复
  分支读 live 状态”语义的唯一办法，组件文件头与页面注释均已
  写明。
- 组件接口收敛为**判定输入参数与信号**，不直接碰 `appBridge` /
  `upperPane` / `lowerPane` / `typingPage`（与 ADR-072 至 079
  惯例一致）；多参信号带类型声明
  （`loadTextRequested(string key)`）。
- 调用方改动只做机械替换，不改语义：页面 `onActiveChanged`
  缩为两路组件调用，`active` 不守卫的语义由组件内 `if (!active)
  return` 承接；焦点 `callLater`、同步、复位、载文、重打的
  动作执行仍在页面信号接线。
- `TypingPage` 行数 564 → 573 行：组件实例与五路信号接线新增的
  行数多于内联恢复代码省下的行数，行数不是本轮目标——判定
  逻辑与首次标记彻底离页才是。
- 受影响的既有测试：无——`firstActivation` 与 `onActiveChanged`
  内联代码无既有测试直接依赖（快捷键测试的 `onActiveChanged`
  断言针对 `Main.qml`）；新测试
  `tests/test_qml_typing_activation_handler.py`（3 测）锁死组件
  信号、两步判定分支、页面五路接线、两步转发顺序与新鲜
  `textReadOnly` 传入、页面首次标记零残留。

## 不做

- 本轮不动其余 Connections（光标/字帖、历史与结束、LowerPane
  焦点、工具栏、分片状态）与页面其余函数（`syncSliceStatus` /
  `syncSliceCriteria` 仍在页面，组件只发同步信号；分片状态
  文本切分函数留待后续批次）。
- 不把焦点、同步、复位、载文、重打的动作执行收进组件：
  组件保持无副作用的判定与信号，动作执行仍在调用方。

## 验证

- `ui_probe` 冒烟：47 个目标（新增组件 1 个），加载失败 0、绑定环
  0、警告 1；唯一警告位于 Main.qml（既有 `propertyCache.append`
  警告，part8 轮次基线对照同样存在）；TypingPage 与新组件均为
  0 消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- `qmllint`：新组件 0 警告；`TypingPage` 0 警告（仅 Info 级
  `Unqualified access`，为全页既有上下文属性模式）。
- 新增 `tests/test_qml_typing_activation_handler.py`（3 测）：组件与
  qmldir 注册、五路信号与两步判定分支、组件不引业务对象、
  页面五路信号接线齐全与动作对应、两步转发顺序与新鲜
  `textReadOnly`、页面首次标记零残留；连同既有 typing 组件测试
  共 38 测通过。
- ruff：新测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息中的基线比对结果；失败集与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 页面激活恢复组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页剩余 Connections 收敛（如光标/字帖、历史记录、
  工具栏请求、分片状态同步），不再以激活恢复为单位开新批次。
