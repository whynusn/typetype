# ADR-083: Phase 4 分片配置跳转与分片状态同步组件化——抽成 TypingHubNavigator 与 TypingSliceStatus（Phase 4-part12）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part1 至 part11（ADR-072 至 082）抽出状态条、快捷键、
字体配置、通知、发文格式、结束处理、分片导航触发、载文结果处理、
页面激活恢复、历史记录与 pane 文本生命周期后，`TypingPage.qml`
函数区仍混写着两组分片子系统：一是 `openSliceConfig`（打开分片
配置：写回缓存 hub 实例 initialSource 再 push，两步顺序决定缓存
实例能否切到 custom 页签）；二是分片状态同步与切分
（`syncSliceStatus` / `syncSliceCriteria` / `sliceStatusPrimaryText` /
`sliceStatusSecondaryText` 与 `sliceStatusText` / `sliceCriteriaText`
两个页面属性）。两组各含一个容易在抽取时丢掉的细节：跳转两步
顺序不可调换，且 push 必须解析到与页面原调用同一绝对 URL 才能
共用单实例缓存；状态与达标条件必须成对同步，且状态信号到达时
只改状态文本、达标条件文本不动。本轮按同一模式整体抽出，函数区
只剩字帖刷新 `refreshZitiHint`。

## 决策

- 新增 `src/qml/typing/TypingHubNavigator.qml`（qmldir 注册），
  分片配置跳转整体迁入，行为逐字保留：
  - `openSliceConfig()`：先按 objectName 找缓存的 TextLoadHubPage
    实例并写回 `initialSource = "custom"`（找到即 break），再 push；
    无 Window 或无 navigationView 时不做任何事；
  - push 地址由页面原 `Qt.resolvedUrl("TextLoadHubPage.qml")` 改为
    组件位置的 `Qt.resolvedUrl("../pages/TextLoadHubPage.qml")`——
    resolvedUrl 按组件文件位置解析，两者解析到同一绝对 URL，
    仍共用 NavigationView 单实例缓存，语义等价；
  - 组件自身是 Item，在 Item 作用域内解析 Window.window（与
    TypingNotifier 惯例一致），不碰 appBridge / typingPage。
- 新增 `src/qml/typing/TypingSliceStatus.qml`（qmldir 注册），
  分片状态属性、同步与切分整体迁入，行为逐字保留：
  - `property string sliceStatusText / sliceCriteriaText`：原页面
    两个属性迁入组件，页面不再持有；
  - `sync(status, criteria)`：原两次同步调用合并为一次，状态在前、
    条件在后，与原调用顺序一致；分片模式变化与页面激活恢复两处
    调用方均从 appBridge 取值后传入，组件不直引 appBridge；
  - `readonly property string primaryText / secondaryText`：原两个
    切分函数改为派生属性，仍按 `"  |  "` 切分，主文本取第 0 段、
    副文本取第 1 段（无分隔符时副文本为空串，与原
    `parts.length > 1` 判定等价）；状态条绑定改走派生属性；
  - 分片状态信号到达时调用方直接赋值组件的 sliceStatusText，
    不经 sync，达标条件文本不动。
- 调用方改动只做机械替换，不改语义：工具栏分片配置请求与快捷键
  分片配置请求两处调 `typingHubNavigator.openSliceConfig()`；
  分片模式变化与页面激活恢复两处调 `typingSliceStatus.sync(...)`；
  `TypingPage` 行数 560 → 541 行。
- 既有组件注释同步：TypingActivationHandler 中“调用方执行
  syncSliceStatus 与 syncSliceCriteria”的注释改为
  TypingSliceStatus.sync；SliceStatusBar 的展示属性注释改为
  “调用方从 TypingSliceStatus 派生后传入”，避免注释指向已删除的
  页面函数与属性。

## 不做

- 本轮不动字帖刷新 `refreshZitiHint`——它是函数区最后一处函数，
  与上 pane 文本、光标位置与 appBridge 字帖查询三方耦合，是下一
  批次的抽取对象；
- 不把 Connections 收敛进组件：光标/字帖、LowerPane 焦点、工具栏
  请求、分片状态同步四组 Connections 的守卫与转发仍在页面（见
  ADR-082 后续）；
- 不改分片状态文本格式：`"  |  "` 分隔与主/副两段结构保持原样，
  不引入新的状态文本协议。

## 验证

- ui_probe 冒烟：51 个目标（新增组件 2 个），加载失败 0、绑定环
  0、警告 0。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- qmllint：TypingSliceStatus 0 消息；TypingHubNavigator 仅 Info 级
  `missing-property`（navigationView 为 Main 注入的动态属性，原页面
  代码同此情形）；`TypingPage` 仅 Info 级未用导入与
  `Unqualified access`（全页既有上下文属性模式）；三者均 0 警告。
- 新增 `tests/test_qml_typing_hub_navigator_slice_status.py`（4 测）：
  组件与 qmldir 注册、跳转两步顺序与缓存实例判定、状态属性与
  派生切分与成对同步顺序、两组件不引业务对象、页面实例与调用点
  计数与旧函数/旧属性零残留；连同既有 typing QML 测试 13 份共
  65 测通过。
- 既有测试同步更新：快捷键分片配置断言改为新组件调用、激活恢复
  分片同步断言改为 TypingSliceStatus.sync。
- ruff：新测试与改动测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线逐项比对无新增失败（既有环境性失败）。

## 后续

- 跟打页函数区收尾：下一 Phase 4 批次按同一模式抽出字帖刷新，
  函数区归零；随后收敛剩余 Connections（光标/字帖、LowerPane
  焦点、工具栏请求、分片状态同步），页面只剩组件实例、信号接线
  与布局。
