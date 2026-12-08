# ADR-096: Phase 4 载文中心左栏来源栈组件化——抽成 HubSourceStack，页面不再持有左栏面板（Phase 4-part25）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part24（ADR-095）收尾后，TextLoadHubPage 仍留有最后一块
大体量内联区：左侧 StackLayout 六面板（本地文库 / 开源文库 /
练单器 / 晴发文 / AI 推荐 / 自定义，约 147 行），以及散落在页面各处
的面板直引：选择与展示函数、启动编排、进度恢复对话框读
textLoadPanel，联邦接线写 wenlaiPanel / aiPanel 的 errorText。
ADR-095 后续已点名左栏来源栈为下一候选，但附带一个前置顾虑：
面板 id 被多处引用，整体迁出需先重构面板属性转发。本轮按同一模式
把这个完整子系统落地，转发设计一次解决该顾虑：自定义面板属性以
只读属性转发，即时源错误以方法转发，其余处理器体全部留在页面
信号接线里。

原内联块自包含程度高：六面板顺序即 sourceKeys 顺序，StackLayout
currentIndex 即 currentSourceIndex；各面板的 loading / 刷新动画
状态均可由 bridge 只读读取；本地 / 练单器的清错 + 桥接加载、
开源文库的选中 / 载入、晴发文 / AI 的导航 + 桥接载文、导入导航
的处理器体都是页面动作，不属于面板本职——面板只负责转发信号。
唯一需要特殊处理的直引有两类，见决策。

## 决策

- 新增 `src/qml/hub/HubSourceStack.qml`（qmldir 注册 `module hub`，
  与其余载文中心组件同目录；根类型即 StackLayout，页面侧实例以
  原内联 StackLayout 的 Layout.* 承接 GridLayout 外层布局），行为
  逐字保留：
  - 输入（页面以绑定供给，组件内不读页面函数、不调桥接方法）：
    `bridge`（仅作 loading / 刷新动画状态的只读读取，全部带
    null 守卫；刷新调用仍是页面信号接线里的桥接调用）、
    `currentSourceIndex`（驱动 StackLayout currentIndex）/
    `currentSource`（驱动各面板 loading 守卫）、`localItems` /
    `trainerItems` / `federatedEntries` / `selectedItem` /
    `federatedSourceStatuses`（三列表与联邦状态直传）、
    `localListError` / `trainerListError` / `reposEntriesError`
    （三列表错误文案直传，喂给对应面板 errorText）；
  - 自定义面板转发（页面原先直读 textLoadPanel，面板迁入组件后
    id 不再对外可见）：只读属性 `customContentText` /
    `customContentLength` / `customSelectedSourceKey` /
    `customSelectedSourceLabel`，均为直接 QML 属性绑定，不经
    JS 库函数指针（AGENTS.md 绑定依赖陷阱）；`||` 回退仍在页面
    接线处，与原内联一致（key 回退 "custom"、label 回退
    qsTr("自定义文本") 或 ""，按调用处原样保留）；
  - 即时源错误写入（晴发文 / AI 面板 errorText 原先由两处直接
    赋值：本面板主操作清错、联邦接线写错）：方法
    `setWenlaiError(message)` / `setAiError(message)`，仍是直接
    赋值语义，不走绑定——避免清错赋值冲掉绑定；本面板主操作
    清错仍在组件内，先清错再发信号，顺序与原内联一致；
  - 分发信号十五路（页面接线执行原内联处理器体，时序与守卫不变）：
    本地 `localItemClicked` / `localRefreshRequested` /
    `importRequested`（导入按钮：页面接线导航到上传页）；开源
    `reposEntryClicked` / `reposEntryActivated` /
    `reposRefreshRequested` / `reposRefreshSourceRequested` /
    `reposAddRepoRequested` / `reposSubscriptionsRequested` /
    `reposSourceInfoRequested` / `reposManageRepoRequested`；
    练单器 `trainerItemClicked` / `trainerRefreshRequested`；
    即时源 `wenlaiLoadRequested` / `aiLoadRequested`（页面接线
    导航 + Qt.callLater 桥接载文调用，与原内联一致）。
- 页面改动只做机械替换：删内联 StackLayout 六面板，增组件实例与
  十五路信号接线；选择与展示函数、启动编排、进度恢复对话框、
  联邦接线、右栏信息卡自定义可见性判断全部改走组件转发属性 /
  方法；右栏、启动编排、桥接与联邦接线、对话框区不动。
- 至此 TextLoadHubPage 不再持有任何左栏面板实例：localPanel /
  trainerPanel / wenlaiPanel / aiPanel / textLoadPanel / leftStack
  均只存在于 HubSourceStack 内。
- 既有测试同步：新增 `tests/test_qml_hub_source_stack.py`（6 测）：
  组件与 qmldir 注册、根 StackLayout 与输入、六面板顺序与信号
  转发及 bridge 只读守卫、自定义转发与即时源错误方法、无页面
  直引约束、页面只做实例化与接线且无内联面板残留；
  `tests/test_qml_hub_federated_sync.py` 同步两处断言：联邦接线
  写错改走 `hubSourceStack.setWenlaiError / setAiError`；
  `tests/test_qml_hub_launch_handler.py` 同步一处断言：启动编排
  customText 改走 `hubSourceStack.customContentText`；
  `tests/test_qml_hub_progress_restore_dialog.py` 同步三处断言：
  进度恢复 customText / customSourceLabel 与 continueLastProgress
  的 openRestore label 改走组件转发属性；
  `tests/test_qml_pages.py` 的桥接契约测试把 refs 来源扩到
  HubSourceStack（列表 loading 与源级刷新动画状态现经组件内
  root.bridge 读取，契约引用分布在页面 + JS + 该组件三处）；
  `tests/test_qml_hub_repo_dialogs.py` 同步一处断言：订阅入口
  页面接线改名为 onReposSubscriptionsRequested。

## 不做

- 不动右栏切片面板区（分隔线、TextInfoCard、SliceSettingsPanel /
  SliceCriteriaPanel）与选择与展示函数本体（selectListItem /
  itemDisplay* / checkProgress / continueLastProgress 本体，仍在
  页面；本轮只改它们读面板的方式，不改逻辑）；
- 不动顶部来源切换 Segmented 与 GridLayout 断点布局；
- 不改守卫与时序：六面板顺序与 currentIndex 驱动、loading 守卫、
  源级刷新动画并发集合语义、双击选中 + 载入的 Qt.callLater
  路径、晴发文 / AI 先清错再发信号的顺序均不变；不碰 TypingPage
  与 SettingsPage；不改 components/ 与 typing/ 下各面板本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），66 个
  目标（65 → 66，随 part25 +1），加载失败 0、绑定环 0、警告 0；
  HubSourceStack 与 TextLoadHubPage 均加载成功且无消息。
- `tools/ui_probe/lint.py` 全树扫描：0 违规。
- 新增 tests/test_qml_hub_source_stack.py 6 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_federated_sync.py、
  tests/test_qml_hub_launch_handler.py、
  tests/test_qml_hub_progress_restore_dialog.py、
  tests/test_qml_hub_repo_dialogs.py 等载文中心组件测试合跑
  62 测通过；ruff 新测试文件与同步文件 check 与 format check
  均通过。
- 全量 pytest：26 failed、1707 passed、4 skipped、3 errors（合计
  1740 测，较基线合计 1734 测 +6，即本轮新增 6 测）；失败 / 错误
  节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：无新增
  失败节点，29 个全部是基线已有节点（update_checker、builtin、
  container、规则解释器、app_run / 隔离、场景类既有环境性失败）；
  另有 5 个基线节点本轮通过（冒烟警告由 1 降为 0 后
  test_qml_smoke::test_no_unexpected_warnings 通过，及 4 个场景 /
  隔离类既有波动节点），test_scenario::test_every_scenario_passes
  仍在失败集内（ERROR 变 FAILED，同一节点）；故无新增失败，
  不带红提交成立。
- 页面行数 859 → 795 行（删内联六面板约 147 行，增组件实例与
  接线约 83 行）；组件本身 196 行（含文件头约定注释）。

## 后续

- 载文中心剩余大块：右栏切片面板区；选择与展示函数本体；
  下一轮按同一模式评估其中一个完整子系统，或转入分发瘦身
  （Phase 4 后段）。
