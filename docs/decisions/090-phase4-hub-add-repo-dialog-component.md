# ADR-090: Phase 4 载文中心添加订阅对话框组件化——抽成 HubAddRepoDialog，页面只剩实例与信号接线（Phase 4-part19）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part18（ADR-089）收尾时把载文中心剩余大块列为下一轮候选：
选择与展示函数（selectListItem / itemDisplay* / checkProgress /
continueLastProgress）与对话框群（addRepoDialog / deleteConfirmDialog /
renameDialog / progressRestoreDialog）。本轮按同一模式落地其中一个
完整子系统：添加订阅对话框。

原内联 Dialog（TextLoadHubPage 约 135 行）自包含程度最高：URL 输入、
预览按钮、目录仓库列表、错误提示全部 UI，加订阅 Connections 三路
（reposLoadFailed / reposChanged / repoManifestPreviewed）与自身状态
四项（_error / _awaitingAdd / _preview / _directoryRepos），只通过
两处 open() 入口与外界相连（RepoEntriesPanel 的 onAddRepoRequested、
SubscriptionsDialog 的 onAddRequested），页面级副作用仅三处：
订阅成功写 statusMessage 并发成功通知、预览请求发出 / 结果到达置
页面 repoManifestPreviewLoading 真 / 假。

## 决策

- 新增 `src/qml/hub/HubAddRepoDialog.qml`（qmldir 注册 `module hub`，
  与 HubLaunchHandler / HubBridgeSync / HubFederatedSync 同目录，
  因为它属于载文中心而非通用 components/ 对话框），Dialog 本体
  整体迁入，行为逐字保留：
  - 输入只有一个：`bridge`（页面以 `bridge: appBridge` 供给；
    订阅 Connections 的 target，也是对话框自身 addRepo /
    previewRepoManifest 调用的接收方）；
  - 自身状态四项原名保留（_error / _awaitingAdd / _preview /
    _directoryRepos），onOpened 清空与聚焦、onAccepted 置
    _awaitingAdd 后调 addRepo、失败重开（onReposLoadFailed 内
    root.open()）均留在组件内；
  - 页面级副作用走三路信号，页面接线同步执行：
    `subscriptionAddedRequested`（写 statusMessage 并发成功通知）、
    `previewStartedRequested` / `previewFinishedRequested`（置
    repoManifestPreviewLoading 真 / 假；结果到达的信号先于
    _error / _preview 回写发射，与原先置标志的顺序一致）；
  - 目录直加不置 _awaitingAdd 的原语义保留：目录 Repeater
    按钮只调 bridge.addRepo 并关闭，不发成功信号，故目录添加
    成功时不弹成功通知——与原内联实现一致，不是遗漏。
- 约定说明：对话框自身的 addRepo / previewRepoManifest 调用走
  bridge 属性，这是对话框的本职操作，与 components/ 下
  RepoConfigDialog 直接走 appBridge 的惯例一致；与 Hub*Sync /
  HubLaunchHandler“组件不调桥接方法”的惯例有别，差别在于
  Sync/Handler 是转发层而 Dialog 是操作主体——页面级副作用
  （状态消息、通知、预览加载标志）一律走信号，不直写页面
  属性、不调页面函数。
- 页面改动只做机械替换：删内联 Dialog 块，增一处组件实例与
  三路信号接线；两处 open() 入口（onAddRepoRequested /
  onAddRequested）沿用原实例 id `addRepoDialog`，不变；
  HubBridgeSync / HubFederatedSync 上方的注释同步更新（订阅
  对话框 Connections 已迁出，不再“仍留在页面”）。
- 既有测试同步：新增 `tests/test_qml_hub_add_repo_dialog.py`
  （6 测）：组件与 qmldir 注册、Dialog 本体与自身状态及桥接、
  三路订阅处理器齐全、信号声明与无页面直写、目录直加语义与
  预览信号顺序、页面实例绑定与三路接线齐全且无内联 Dialog
  与处理器残留；`tests/test_qml_pages.py` 的桥接契约测试同步
  改为从组件内断言 addRepo / previewRepoManifest（页面只留
  实例，不断言页面内含这两处引用）。

- 页面行数 1097 → 977 行（删内联 Dialog 块，增实例与三路接线
  及注释）；组件本身 169 行（含文件头约定注释）。

## 不做

- 不动 deleteConfirmDialog / renameDialog / progressRestoreDialog：
  它们与选择/进度函数交织（articleTitle / articleId /
  progressKeyType / progressRestoreDialog 的恢复编排），不是本轮
  的完整子系统，留待后续轮次按同一模式评估；
- 不改守卫与时序：_awaitingAdd 守卫、目录直加不发成功信号、
  失败重开、预览信号先于回写、onAccepted 的空 URL 与空桥接
  守卫均不变；
- 不把页面 repoManifestPreviewLoading 属性删掉：它仍是页面
  属性，由三路信号接线置值（目前除这两处写外无其他读写，
  保留属性即保留外部可观测接口，不在本轮顺手清理）；
- 不碰 TypingPage 与 SettingsPage。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），59 个
  目标，加载失败 0、绑定环 0、警告 0；HubAddRepoDialog 与
  TextLoadHubPage 均加载成功。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_add_repo_dialog.py 6 测通过；相关目标
  测试 35 测通过；ruff 新/改测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线及上一轮 part18 全量结果逐项比对无新增失败
  （既有环境性失败）。

## 后续

- 载文中心剩余大块：选择与展示函数（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress）、对话框群
  剩余三项（deleteConfirmDialog / renameDialog /
  progressRestoreDialog）；下一轮按同一模式评估其中一个完整子系统，
  或转入分发瘦身（Phase 4 后段）。
