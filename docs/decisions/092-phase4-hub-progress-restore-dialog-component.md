# ADR-092: Phase 4 载文中心进度恢复对话框组件化——抽成 HubProgressRestoreDialog，页面只剩实例、输入供给与信号接线（Phase 4-part21）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part20（ADR-091）收尾时把载文中心剩余大块列为下一轮候选，
其中之一是进度恢复对话框的恢复编排（progressRestoreDialog 实例的
接线体）。本轮按同一模式落地这个完整子系统：进度恢复对话框群。

原内联 SliceProgressRestoreDialog 实例（TextLoadHubPage 约 32 行）
的接线体自包含程度高：两路恢复编排（onRestoreAccepted /
onStartFresh）只通过 bridge 的恢复应用调用与 hubLaunchHandler 的
启动分发与外界相连；打开上下文（_source / _restoreId /
_restoreTitle / progressInfo）只由 continueLastProgress 的两分支
在 open() 之前写好。恢复应用是对话框的本职操作，启动分发住在
页面实例上——两者边界清晰，可以整体迁出而不改时序。

## 决策

- 新增 `src/qml/hub/HubProgressRestoreDialog.qml`（qmldir 注册
  `module hub`，与 HubAddRepoDialog 同目录，因为它属于载文中心
  而非通用 components/ 对话框；根类型即 SliceProgressRestoreDialog，
  本体整体迁入），行为逐字保留：
  - 输入四项（页面以绑定供给，恢复时刻现取，不提前缓存）：
    `bridge`（页面以 `bridge: appBridge` 供给，恢复应用调用的
    接收方）、`customText` / `customSourceLabel`（自定义来源两件套，
    页面从 textLoadPanel 转发，含 `||` 回退）、`progressKeyType`
    （非自定义来源的进度 key 类型，页面以 `root.progressKeyType()`
    绑定供给，随 currentSource / selectedItem / 预览内容变化而
    更新，对话框打开期间选中项不变）；
  - 打开入口 `openRestore(source, restoreId, restoreTitle,
    progressInfo)`：把打开时才确定的四项一次写好再 open()，
    与原两分支的赋值 + open() 顺序一致；continueLastProgress
    的两分支各收敛为一次 openRestore 调用；
  - 接受恢复：`_source === ""` 视为自定义（与原守卫相同）；
    custom 分支用 `getProgressKey("custom_text", customText)` +
    `applySliceProgressRestore(key, true, customSourceLabel)` 后发
    `launchCustomRequested(rp)`，rp 原样透传不做 JSON 解析
    （原 launchCustom(rp) 即收字符串 rp，组件不擅自“修正”）；
    其余分支 `prepareSliceProgressRestore(key, _restoreTitle)` 后
    取 `getRestoredSliceSettings()` 解析并发
    `startFromRequestRequested(settings)`；
  - 重新开始：custom 分支 `applySliceProgressRestore(key, false,
    label)` 后发无参 `launchCustomRequested()`（与原
    launchCustom() 一致）；其余分支
    `applySliceProgressRestore(key, false, _restoreTitle)` 后发
    `launchRequested()`；
  - 约定说明：恢复应用调用是对话框本职操作，走组件内 bridge
    属性（与 HubDeleteArticleDialog / HubAddRepoDialog 的桥接约定
    一致）；启动分发一律发信号，由页面接线调 hubLaunchHandler
    （启动编排住在页面实例上，组件不直引它，与 HubLaunchHandler
    的信号约定一致）；组件内不直引 appBridge、不写页面属性、
    不调页面函数、不读 textLoadPanel。
- 页面改动只做机械替换：删内联对话框实例与两路接线体，增组件
  实例与三路信号接线（launchCustom / startTypingFromRequest /
  launch）；continueLastProgress 两分支的四行赋值 + open() 各改为
  一次 openRestore 调用；其余启用条件与无进度时直接 launch 的
  回退路径不变。
- 至此 TextLoadHubPage 不再有任何内联恢复编排：对话框区只剩
  组件实例（RepoConfigDialog / SourceInfoDialog /
  SubscriptionsDialog / HubAddRepoDialog / HubDeleteArticleDialog /
  HubRenameArticleDialog / HubProgressRestoreDialog），对话框群
  组件化收尾（ADR-091 的“对话框区只剩组件实例”至此含恢复对话框
  在内完整成立）。
- 既有测试同步：新增 `tests/test_qml_hub_progress_restore_dialog.py`
  （5 测）：组件与 qmldir 注册、根类型与输入属性及 openRestore、
  接受恢复两分支、重新开始两分支与无直引约束、页面只做实例化
  与接线及 openRestore 打开且无内联本体与恢复调用残留；
  `tests/test_qml_pages.py` 的桥接契约测试同步改为从组件内断言
  applySliceProgressRestore / prepareSliceProgressRestore /
  getRestoredSliceSettings（页面只留实例）。

- 页面行数 950 → 931 行（删内联对话框实例与接线体，增组件实例
  及注释；continueLastProgress 两分支各省 4 行）；组件本身
  98 行（含文件头约定注释）。

## 不做

- 不动选择与展示函数（selectListItem / itemDisplay* /
  checkProgress / continueLastProgress 本体）：continueLastProgress
  只是把打开调用收敛为 openRestore，其进度查询与回退逻辑
  不变，函数本体整体抽取留待后续轮次按同一模式评估；
- 不改守卫与时序：_source === "" 视为自定义、custom 的 rp 原样
  透传、无进度时直接 launch、恢复对话框关闭后再发恢复信号
  （SliceProgressRestoreDialog 本体行为）均不变；
- 不碰 TypingPage 与 SettingsPage；不改 SliceProgressRestoreDialog
  本体（typing/ 下的弹窗仍是被包装的同一组件）。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），62 个
  目标，加载失败 0、绑定环 0、警告 0；HubProgressRestoreDialog
  与 TextLoadHubPage 均加载成功。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_progress_restore_dialog.py 5 测通过；相关目标
  测试 15 测通过；ruff 新/改测试文件 check 与 format check 均通过。
- 全量 pytest：见提交信息；失败节点集按节点 ID 与
  `fail_after.txt` 基线及上一轮 part20 全量结果逐项比对无新增失败
  （既有环境性失败）。

## 后续

- 载文中心剩余大块：选择与展示函数（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress 本体）；
  下一轮按同一模式评估其中一个完整子系统，或转入分发瘦身
  （Phase 4 后段）。
