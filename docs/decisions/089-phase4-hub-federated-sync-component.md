# ADR-089: Phase 4 载文中心常驻联邦接线组件化——抽成 HubFederatedSync，页面只剩实例与信号接线（Phase 4-part18）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part17（ADR-088）把 TextLoadHubPage 的第一组 AppBridge
Connections（以 `root.active` 为开关的本地/练单器同步，12 个处理器）
抽成 HubBridgeSync 后，页面仍持有第二组 Connections：不依赖
`root.active` 的常驻联邦接线（8 个处理器：textLoaded / textLoadFailed /
联邦条目加载状态变化 / 晴发文失败 / AI 失败 / 联邦条目加载失败 /
源级状态变化 / 联邦条目到达）。ADR-088 的“不做”把本组列为下一轮
候选的完整子系统。本轮按同一模式落地本组：转发在组件内，页面只做
信号动作执行。

## 决策

- 新增 `src/qml/hub/HubFederatedSync.qml`（qmldir 注册 `module hub`，
  与 HubLaunchHandler / HubBridgeSync 同目录，因为它属于载文中心而非
  跟打页），第二组 Connections 整体迁入，行为逐字保留：
  - 输入只有一个：`bridge`（只作 Connections target，不调其方法；
    超时定时器停止、面板 errorText 写入、属性写入与列表整形仍在
    页面接线里调/写）；
  - 本组绝无 `enabled` 开关：这是与 HubBridgeSync 最关键的区别——
    联邦条目载文后 hub 可能已被 push 到 TypingPage，`root.active`
    为 false，若抄用 active 开关，textLoaded 落地信号会被守卫丢弃，
    载入跟打按钮的 busy 状态无法清除；原块本就没有开关，逐字保留
    不加；
  - 判定在组件、动作在页面：组件发八路信号，页面接线执行——
    `textLoadedRequested`（停超时定时器并清 federatedContentLoading）、
    `textLoadFailedRequested`（busy 为真时才停定时器、清 busy、写
    errorMessage 并清 statusMessage；busy 为假时原体不动作，守卫
    留在页面接线里，不提前到组件）、
    `federatedEntriesLoadingChangedRequested`（桥接
    federatedEntriesLoading 为真时写“正在加载条目…”，桥接属性守卫
    留在页面接线里）、`wenlaiLoadFailedRequested` / `aiTextFailedRequested`
    （写对应面板 errorText；载文落在 TypingPage，失败原因要留存在
    来源面板上，用户回到 hub 时能看到）、
    `federatedEntriesLoadFailedRequested`（写 reposEntriesError、清
    statusMessage、停超时定时器并清 busy）、
    `federatedSourceStatusChangedRequested`（只更新该源组健康状态，
    绝不写 reposEntriesError；当前处于开源文库且该源失败时写
    “源刷新失败，正在显示缓存快照”；状态字典合并仍在页面接线里）、
    `federatedEntriesLoadedRequested`（总是更新数据并清
    reposEntriesError，状态消息仅在当前处于开源文库时写入，避免
    后台刷新结果覆盖其他 tab 的状态消息；`SrcBehav.syncItems`
    整形点仍在页面接线里，不动）；
  - 处理器体逐字搬运到页面接线，组件只做一对一转发，不合并、
    不改守卫形态（textLoaded 的原注释、源级失败不盖全局错误页的
    注释、快照显示与后台 revalidate 共用一路的注释均保留在组件内）。
- 页面改动只做机械替换：删第二组 Connections，增一处组件实例与
  八路信号接线；HubBridgeSync 上方的注释同步更新（常驻联邦 Connections
  已迁出，只剩 addRepoDialog 内的订阅 Connections 仍在页面）。
- 既有测试同步：新增 `tests/test_qml_hub_federated_sync.py`（5 测）：
  组件与 qmldir 注册、8 个处理器齐全且无 enabled 开关、八路信号声明、
  组件不直写页面属性/不调桥接方法/不碰定时器与面板、页面实例绑定
  与八路接线齐全且无第二组处理器残留；`tests/test_qml_pages.py`
  的联邦 busy 测试同步改为分两处断言（处理器在组件内，接线清 busy
  在页面内，另断言组件无 enabled 开关）。
- 页面行数 1093 → 1097 行：删第二组 Connections，增实例与八路接线
  及注释——接线体逐字搬运且注释保留在两处，本轮页面行数净增 4 行，
  收益是接线归属清晰（常驻联邦接线全部收进 hub 目录）而非行数减少；
  组件本身 113 行。

## 不做

- 不动 addRepoDialog 内的订阅 Connections：它们不是本组常驻联邦接线；
- 不改守卫与时序：无 enabled 开关、失败处理器内的
  federatedContentLoading 守卫、条目加载状态的桥接属性守卫、源级
  失败不盖全局错误页、快照与 revalidate 共用一路的语义均不变；
- 不把列表整形（`SrcBehav.syncItems`）与状态字典合并迁入组件
  （整形点与合并点在页面接线，动它们会改动既有语义）；
- 不碰 TypingPage 的同名接线与 SettingsPage。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），加载
  失败与绑定环见提交信息；HubFederatedSync 与 TextLoadHubPage 均加载成功。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_federated_sync.py 5 测通过；ruff 新/改测试文件
  check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线及上一轮 part17 全量结果逐项比对无新增失败
  （既有环境性失败）。

## 后续

- 载文中心剩余大块：选择与展示函数（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress）、对话框群
  （addRepoDialog / deleteConfirmDialog / renameDialog /
  progressRestoreDialog）；下一轮按同一模式评估其中一个完整子系统，
  或转入分发瘦身（Phase 4 后段）。
