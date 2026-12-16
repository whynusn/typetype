# ADR-085: Phase 4 桥接同步接线组件化——抽成 TypingBridgeSync，跟打页同步型 Connections 清零（Phase 4-part14）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part13（ADR-072 至 084）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发、载文结果处理、
页面激活恢复、历史记录、pane 文本生命周期、分片配置跳转与分片
状态同步、字帖提示与工具栏请求转发后，`TypingPage.qml` 仍有两处
以业务对象为 target 的同步型 Connections：LowerPane 焦点同步与
分片状态同步。ADR-084 的后续已点名这两处是下一批次的收敛对象。
两组各含一个容易在抽取时丢掉的细节：焦点同步守卫
`typingPage.active`，分片状态同步只守卫 bridge 非空、不守卫
active；两处守卫各不相同，不可合并为一路，否则其中一方的守卫
语义会被改掉。另有一个容易丢掉的细节：分片状态信号到达时只改
状态文本、达标条件文本不动（与 TypingSliceStatus 的约定一致），
成对同步只发生在分片模式变化时。

## 决策

- 新增 `src/qml/typing/TypingBridgeSync.qml`（qmldir 注册），
  两处同步型 Connections 整体迁入，行为逐字保留：
  - `property var bridge`：页面以 `bridge: appBridge` 供给；
    appBridge 是上下文注入的 QObject、不是 Item，不能用 Item
    类型属性承接，故用 var（与 TypingToolRequests 的 toolLine
    以 Item 供给的惯例对应：供给类型按源对象类型取）；
  - `property Item lowerPane`：页面以 `lowerPane: lowerPane`
    供给，id 作用域内前向引用，实例化顺序不影响绑定；
  - `property bool active`：页面以 `typingPage.active` 供给，
    只约束焦点同步一路；
  - 焦点同步：内部 Connections 以 `root.lowerPane` 为 target、
    `root.active` 为开关，信号到达时只发
    `lowerPaneFocusRequested(hasFocus)`，接线调
    `appBridge.setLowerPaneFocused(hasFocus)`，原体逐字搬运；
  - 分片状态同步：内部 Connections 以 `root.bridge` 为 target、
    `root.bridge !== null` 为开关（与原
    `enabled: appBridge !== null` 等价；bridge 为空时 target
    亦为空，两路信号均不分发）；`sliceStatusChanged` 到达时
    只发 `sliceStatusRequested(status)`，接线只改
    `typingSliceStatus.sliceStatusText`、达标条件文本不动；
    `sliceModeChanged` 到达时只发 `sliceModeRequested`，接线调
    `typingSliceStatus.sync`，从 appBridge 取值后成对传入；
  - 组件不直引 appBridge / upperPane / typingPage，不直写
    sliceStatus（状态写入与成对同步一律由接线方执行），
    三路信号均按既有 `*Requested` 命名惯例（与
    TypingToolRequests 的六路转发信号一致），避免与源信号
    同名（`lowerPaneFocusChanged` / `sliceStatusChanged` /
    `sliceModeChanged`）在 Connections 作用域内产生歧义。
- 调用方改动只做机械替换，不改语义：`TypingPage` 行数
  547 → 540 行（删两处 Connections，增一处组件实例与注释，
  净减 7 行）；页面不再有以 lowerPane 为 target 的
  Connections，也不再有守卫 bridge 非空的分片状态 Connections。
- 既有测试同步：分片状态文本赋值断言仍在页面（信号接线体
  内，`typingSliceStatus.sliceStatusText = status;` 计数仍为 1），
  成对同步调用点计数仍为 2（页面激活恢复 1、模式变化接线 1），
  part12 测试无需改动。

## 不做

- 不动其余三处 Connections：载文结果转发、光标/字帖状态转发、
  历史记录/跟打结束转发——它们只是向已抽出的 handler 组件
  （TypingLoadResultHandler / TypingZitiHint /
  TypingHistoryHandler / TypingEndedHandler）做薄转发，本身不含
  判定逻辑，留在页面是接线层而非残留逻辑；
- 不改两处同步的守卫：焦点同步仍守卫 active，分片状态同步
  仍只守卫 bridge 非空，不借机统一守卫造成行为漂移；
- 不改分片状态信号的语义：状态信号到达时不触发成对同步，
  达标条件文本不动。

## 验证

- ui_probe 冒烟：54 个目标（新增组件 1 个），加载失败 0、绑定环
  0、警告 1（与真基线 53 目标、警告 1 逐项相同：Main.qml 的
  propertyCache 警告为既有，与本轮改动无关）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- qmllint：TypingBridgeSync 0 警告；TypingPage 仅 Info 级
  未用导入与 `Unqualified access`（全页既有上下文属性模式）。
- 新增 `tests/test_qml_typing_bridge_sync.py`（3 测）：组件与
  qmldir 注册、两处守卫与三路信号映射与不直引业务对象、
  页面实例与接线与旧 Connections 零残留；连同 typing QML 测试
  与 `test_qml_pages.py` 共 66 测通过。
- ruff：新测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 跟打页组件化收尾已完成同步型接线：页面剩余逻辑只剩组件
  实例、薄转发接线（向已抽出 handler 的转发）、onActiveChanged
  两步转发与布局编排；随后评估跟打页重做与分发瘦身
  （Phase 4 后段）的切入点。
