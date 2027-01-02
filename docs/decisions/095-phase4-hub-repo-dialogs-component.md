# ADR-095: Phase 4 载文中心订阅管理对话框组组件化——抽成 HubRepoDialogs，页面对话框区全部组件化（Phase 4-part24）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part23（ADR-094）收尾后，TextLoadHubPage 的对话框区仍留有
最后三块内联对话框：订阅源配置（RepoConfigDialog）、源详情
（SourceInfoDialog）、我的订阅（SubscriptionsDialog）。三者互联：
源详情「管理该源」与我的订阅每行「管理」都先给订阅源配置对话框
写 repoId / repoUrl 再打开；我的订阅「添加订阅」则打开添加订阅
对话框（后者已在 part19 抽成 HubAddRepoDialog）。本轮按同一模式
落地这个完整子系统：订阅管理对话框组。抽完后页面不再有任何内联
对话框实例，对话框区全部组件化。

原内联块（TextLoadHubPage 对话框区，约 30 行）自包含程度高：
三对话框本体均已是 components/ 下的独立 Dialog，只差页面级的
实例与接线；两路管理接线体逐字相同，可以收敛为一次调用而不改
语义；添加订阅的打开动作不属于本组本职，走信号回页面——边界
清晰，可以整体迁出而不改时序与守卫。

## 决策

- 新增 `src/qml/hub/HubRepoDialogs.qml`（qmldir 注册 `module hub`，
  与 HubAddRepoDialog 同目录，因为它属于载文中心而非通用
  components/ 对话框；根类型为 Item，内含三对话框实例），行为
  逐字保留：
  - 打开入口三方法（页面 / 左栏以方法调用，不再直写对话框
    id 与字段）：
    `openRepoConfig(repoId, url)`（先写 repoId 后写 repoUrl，
    再 open()，字段赋值顺序与原接线一致；源详情与我的订阅
    两路管理接线收敛为此一次调用）；
    `openSourceInfo(authority, sourceLabel, sourceType, repoId, repoUrl)`
    （五字段一次写齐再 open()；按 authority 查条目并取
    `_source_label` / `_source_type` / `_repo_id` / `_repo_url`
    回退的查找仍在页面左栏处理器里，查条目本身不是对话框
    本职，故留在页面；查不到条目时各字段回退 authority / ""，
    与原内联一致）；
    `openSubscriptions()`（原 `subscriptionsDialog.open()`）；
  - 分发信号一路：`addRepoRequested`（我的订阅「添加订阅」，
    页面接线打开 addRepoDialog；组件内不直开添加订阅对话框）；
  - 约定说明：三对话框本体仍直接走全局 appBridge
    （components/ 下对话框的既有惯例，与 HubAddRepoDialog 的
    桥接约定一致），本组件不新增 bridge 属性、不调桥接方法、
    不读页面函数与选中项；对话框自身的启用 / 信任 / 删除 /
    刷新覆盖操作仍在各自本体里。
- 页面改动只做机械替换：删三对话框内联实例与两路管理接线，
  增组件实例与一路信号接线；左栏三处入口（源组头管理、源详情、
  我的订阅）改走组件方法；右栏、启动编排、桥接与联邦接线不动。
- 至此 TextLoadHubPage 对话框区不再有任何内联对话框：订阅源配置、
  源详情、我的订阅只存在于 HubRepoDialogs 内；添加订阅、
  本地文章管理、进度恢复此前已分别组件化。
- 既有测试同步：新增 `tests/test_qml_hub_repo_dialogs.py`（5 测）：
  组件与 qmldir 注册、根类型与三方法及一路信号、三对话框本体
  与内部接线、无页面直引约束、页面只做实例化与接线且无内联
  对话框残留；
  `tests/test_qml_pages.py` 同步一处断言：页面不再含
  `SubscriptionsDialog` 实例，改为断言 `HubRepoDialogs` 实例与
  组件内含三对话框；
  `tests/test_qml_hub_add_repo_dialog.py` 同步一处断言：我的订阅
  `onAddRequested` 接线已随三对话框迁入组件（组件内发
  `addRepoRequested`，页面接线打开 addRepoDialog），页面不再直
  写该接线；
  `src/qml/hub/HubAddRepoDialog.qml` 文件头注释同步一行：订阅
  入口现经 HubRepoDialogs 转发，打开目标不变。

## 不做

- 不动左栏来源栈（local / repos / trainer / wenlai / ai / custom
  六面板实例）：面板 id 仍被 HubFederatedSync 接线、进度恢复
  输入与 canLoad 引用，整体迁出需先重构面板属性转发，留待
  后续轮次按同一模式评估；
- 不动右栏切片面板区（分隔线、TextInfoCard、SliceSettingsPanel /
  SliceCriteriaPanel）与选择展示函数（selectListItem / itemDisplay* /
  checkProgress / continueLastProgress 本体，ADR-094 后续所列）；
- 不改守卫与时序：两路管理接线的字段赋值顺序、源详情的条目
  查找回退、添加订阅的信号接线同步执行均不变；不碰 TypingPage
  与 SettingsPage；不改 components/ 下三对话框本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），65 个
  目标（63 → 64 → 65，随 part23/part24 各 +1），加载失败 0、
  绑定环 0、警告 1；HubRepoDialogs 与 TextLoadHubPage 均加载成功
  且无消息；唯一警告是 Main.qml 的 RinUI Base `enabled` 覆盖警告，
  经 HEAD 工作树对照冒烟证实为既有警告（HEAD 同样 64 目标 1 警告，
  同一目标同一消息），非本轮引入。
- `tools/ui_probe/lint.py` 全树扫描：0 违规。
- 新增 tests/test_qml_hub_repo_dialogs.py 5 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_add_repo_dialog.py 等
  载文中心组件测试合跑 60 测通过；ruff 新测试文件与
  add_repo 同步文件 check 与 format check 均通过；
  test_qml_pages.py 的 format check 通过，其 check 有一处 HEAD
  已存在的 I001（导入行，本轮未动），不计入本轮。
- 全量 pytest：28 failed、1696 passed、4 skipped、6 errors；
  失败 / 错误节点集与 `fail_after.txt` 基线逐项比对完全一致
  （34 个节点，集合相等），无新增失败：其中场景类失败的根因是
  子进程缺 `yaml` 模块、冒烟警告门禁命中上述既有 Main 警告，
  均为既有环境性失败。
- 页面行数 878 → 859 行（删三对话框内联实例与接线，增组件实例
  及注释）；组件本身 83 行（含文件头约定注释）。

## 后续

- 载文中心剩余大块：左栏来源栈（六面板实例，需先重构面板属性
  转发，让 wenlaiPanel / aiPanel / textLoadPanel 的页面引用改走
  组件别名或信号）；右栏切片面板区；选择与展示函数本体；
  下一轮按同一模式评估其中一个完整子系统，或转入分发瘦身
  （Phase 4 后段）。
