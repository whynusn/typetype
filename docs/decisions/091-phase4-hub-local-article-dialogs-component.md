# ADR-091: Phase 4 载文中心本地文章管理对话框组件化——抽成 HubDeleteArticleDialog / HubRenameArticleDialog，页面只剩实例与打开入口（Phase 4-part20）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part19（ADR-090）收尾时把载文中心剩余大块列为下一轮候选，
其中对话框群剩余三项之一是 deleteConfirmDialog / renameDialog。
本轮按同一模式落地其中一个完整子系统：本地文章管理对话框群。

原内联 Dialog（TextLoadHubPage 约 52 行）自包含程度高：删除确认
只有一段确认文本与一次桥接调用，重命名只有一行输入与打开回填 /
确认调用；两者只通过右栏重命名 / 删除按钮的两处 open() 入口与
外界相连，页面级副作用为零——删除 / 重命名成功后的列表重载本就
由 HubBridgeSync 的本地文章变更接线（onLocalArticleMutationRequested）
执行，不在对话框内。

## 决策

- 新增 `src/qml/hub/HubDeleteArticleDialog.qml` 与
  `src/qml/hub/HubRenameArticleDialog.qml`（qmldir 注册 `module hub`，
  与 HubAddRepoDialog 同目录，因为它们属于载文中心而非通用
  components/ 对话框），Dialog 本体整体迁入，行为逐字保留：
  - 输入只有两项：`bridge`（页面以 `bridge: appBridge` 供给，
    对话框自身删除 / 重命名调用的接收方）、`selectedItem`
    （页面以 `selectedItem: root.selectedItem` 供给，标题与 id
    经 TextSourceBehaviors 分派，与原内联实现一致）；
  - 删除：确认文本用 `articleTitle(selectedItem)`，确认时用
    `articleId(selectedItem)` 调 `deleteLocalArticle`，空桥接 /
    空 id 守卫不变；
  - 重命名：打开时用 `articleTitle(selectedItem)` 回填并全选聚焦，
    确认时空名称 / 空桥接 / 空 id 均不调用 `renameLocalArticle`，
    均不变；
  - 约定说明：对话框自身的删除 / 重命名调用走 bridge 属性，
    这是对话框的本职操作，与 HubAddRepoDialog 的桥接约定一致；
    页面级副作用（本轮为零）与成功后的重载一律不在组件内，
    组件内不写页面属性、不调页面函数。
- 页面改动只做机械替换：删两处内联 Dialog 块，增两处组件实例；
  右栏按钮的打开入口沿用新实例 id（`deleteArticleDialog.open()` /
  `renameArticleDialog.open()`），其余启用条件（选中且非内置）
  不变；HubBridgeSync 的变更接线与删除 / 重命名成功后的重载
  路径不变。
- 至此 TextLoadHubPage 不再有任何内联 Dialog 块：对话框区只剩
  组件实例（RepoConfigDialog / SourceInfoDialog /
  SubscriptionsDialog / HubAddRepoDialog / HubDeleteArticleDialog /
  HubRenameArticleDialog / SliceProgressRestoreDialog），对话框群
  组件化收尾。
- 既有测试同步：新增 `tests/test_qml_hub_local_article_dialogs.py`
  （4 测）：组件与 qmldir 注册、删除本体与桥接调用及守卫、
  重命名本体与打开回填及确认守卫、页面实例绑定与打开入口齐全
  且无内联 Dialog 与旧 id 及桥接调用残留；
  `tests/test_qml_pages.py` 的桥接契约测试同步改为从组件内断言
  deleteLocalArticle / renameLocalArticle（页面只留实例）。

- 页面行数 977 → 950 行（删两处内联 Dialog 块，增两处实例及注释）；
  两个组件本身共 84 行（含文件头约定注释）。

## 不做

- 不动 progressRestoreDialog：它的恢复编排与 HubLaunchHandler 交织
  （launchCustom / startTypingFromRequest），不是本轮的完整子系统，
  留待后续轮次按同一模式评估；
- 不改守卫与时序：空桥接 / 空 id / 空名称守卫、打开回填全选聚焦、
  成功后经 HubBridgeSync 重载的路径均不变；
- 不改右栏按钮的启用条件与可见条件（选中且非内置才可重命名 / 删除）；
- 不碰 TypingPage 与 SettingsPage。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），61 个
  目标，加载失败 0、绑定环 0、警告 0；HubDeleteArticleDialog、
  HubRenameArticleDialog 与 TextLoadHubPage 均加载成功。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_local_article_dialogs.py 4 测通过；相关目标
  测试 20 测通过；ruff 新/改测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线及上一轮 part19 全量结果逐项比对无新增失败
  （既有环境性失败）。

## 后续

- 载文中心剩余大块：选择与展示函数（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress）、进度恢复
  对话框的恢复编排（progressRestoreDialog 实例的接线体）；
  下一轮按同一模式评估其中一个完整子系统，或转入分发瘦身
  （Phase 4 后段）。
