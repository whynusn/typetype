# ADR-098: Phase 4 载文中心选择与展示子系统组件化——抽成 HubSelectionHandler，页面只留薄转发（Phase 4-part27）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part26（ADR-097）收尾后，TextLoadHubPage 剩余的最后一块
大体量内联逻辑是选择与展示子系统：列表同步（_syncToCurrentList）、
选择（selectListItem，含去重守卫 _lastSelectedRaw）、信息卡展示
（itemDisplay*）、进度 key / identifier（progressKeyType /
progressIdentifier）、进度检查（checkProgress）与继续上次进度编排
（continueLastProgress）。ADR-097 的「后续」已点名该子系统为下一
候选；本轮按同一模式将其整体落地。此后页面剩余内联区只剩顶部
Segmented、GridLayout 壳、来源加载分派（loadCurrentSource）、
就绪判定（canLoad / canContinue / readyForLoad）、联邦超时定时器
与各组件实例及信号接线。

该子系统自包含程度高但有一个时序陷阱：原 selectListItem 先写
selectedItem = raw、previewContent = "" 再算状态消息标题（经
itemDisplayTitle()，按 root.currentSource 分派）；若把选择本体原样
搬进组件并让组件函数直接读自身 selectedItem 绑定属性，标题算的
将是旧选中项。另一处时序点是继续上次进度：custom 分支文本为空时
直接返回、不写 errorMessage、不启动；非 custom 分支未选中时才写
报错；两分支的恢复信息缺失 / 存在分别对应启动 / 恢复打开，动作
必须与原体一一对应。

## 决策

- 新增 `src/qml/hub/HubSelectionHandler.qml`（qmldir 注册 `module hub`，
  与其余载文中心组件同目录；根为 Item，非可视处理器，与
  HubLaunchHandler 的处理器约定一致），行为逐字保留：
  - 输入（页面以绑定供给，组件内不读 hubSourceStack、不调页面函数、
    不直引对话框与启动编排；桥接只作本子系统本职调用，与
    HubProgressRestoreDialog 的对话框本职调用同类）：
    `bridge`（页面 appBridge；空守卫与进度检查的 hasSliceProgress /
    getProgressKey、继续进度的 getSliceProgressInfo / getProgressKey）；
    `currentSource` / `selectedItem` / `previewContent`（选择与展示输入）；
    `localItems` / `trainerItems`（选择查表输入）；
    `customText` / `customSourceLabel` / `customTextLength`（自定义三件套，
    页面从 hubSourceStack 原样转发，不做 || 回退——cardTitle 的回退
    在 TextSourceBehaviors 内）；
  - 去重守卫 `_lastSelectedRaw` 随选择本体迁入组件（原页面属性），
    仅本函数读写：越界清零、选中更新；开源条目直接点击不走本函数，
    故不更新守卫，与原行为一致；
  - 选择返回值化（组件内不写页面属性，页面接线按返回值执行赋值）：
    越界 `{ applied: false, clearSelected: true }`（页面只置
    selectedItem = null，守卫清零已在组件内完成）；
    重复点击 `{ applied: false, dedup: true }`（页面不做任何赋值）；
    选中 `{ applied: true, selected, statusMessage, needsPreview,
    previewId }`（页面写 selectedItem / previewContent "" /
    errorMessage "" / statusMessage / hasProgress false；needsPreview 时
    有 previewId 则调 SrcBehav.startPreview、否则调 checkProgress，
    无 needsPreview 时调 checkProgress）；
    查表只映射 localItems / trainerItems：itemsListPropertyName 对任意
    来源都返回 sourceKey + "Items"，但 selectListItem 只被本地 / 练单器
    两路点击调用（开源条目点击走 HubSourceStack 的 reposEntryClicked /
    reposEntryActivated 信号），其余来源无列表可查；原页面
    root[propName] 对 local / trainer 以外同样取不到列表，映射与原
    行为等价，且避免在组件内用字符串下标访问 QML 属性；
    状态消息标题按 root.currentSource（非 source 入参）、新选中项与空
    预览内容直接调 SrcBehav.cardTitle 算出，消除「组件读旧 selectedItem
    绑定算标题」的时序陷阱；预览分支三条件（能力位、选中项、桥接）
    齐备才走预览，否则走进度检查，与原体逐字一致；
  - 列表同步返回值化：`syncToCurrentList(rawData)` 调
    SrcBehav.itemsListPropertyName / syncItems，返回
    `{ propName, items, statusMessage }`，页面按 propName 写回对应列表
    并写 statusMessage；propName 为空时页面不做任何赋值；
  - 展示与进度（入参改为组件绑定属性，调用点与原页面调用一一对应）：
    `cardTitle` / `cardId`（恒返回 null）/ `cardCharCount` /
    `cardContent` 直接调 SrcBehav.card*；`progressKey` /
    `progressIdentifier` 直接调 SrcBehav.progressKeyAndId 取分量；
    `checkProgress` 返回 bool（桥接 / 选中项空守卫、identifier 为空时
    false 逐字保留），页面写 hasProgress；
  - 继续上次进度动作信号化（页面接线执行，组件内不直引对话框与
    启动编排）：`continueError(message)`（页面写 errorMessage，仅
    非 custom 未选中一路）；`continueLaunchRequested()`（页面调
    hubLaunchHandler.launch()，恢复信息缺失一路）； 
    `continueRestoreRequested(source, restoreId, restoreTitle,
    progressInfo)`（页面调 progressRestoreDialog.openRestore()，入参与
    原体 openRestore 调用一一对应）；custom 文本为空时直接返回，
    不发信号、不写 errorMessage，与原体一致。
- 页面改动只做机械替换：删选择本体各函数体，增薄转发函数与
  HubSelectionHandler 实例（三路继续信号接线）；来源加载分派
  （loadCurrentSource）、就绪判定、联邦超时定时器、顶部 Segmented
  与 GridLayout 壳不动；HubLaunchHandler 的 itemTitle 绑定仍走
  root.itemDisplayTitle()，语义不变。
- 既有测试同步：新增 `tests/test_qml_hub_selection_handler.py`（6 测）：
  组件与 qmldir 注册、输入与三路信号及去重守卫、选择本体、展示 /
  进度 / 继续本体、组件无页面直引、页面只做实例化与薄转发及信号
  接线且无选择本体残留；`tests/test_qml_hub_progress_restore_dialog.py`
  同步打开入口断言：openRestore 调用由两分支两处收敛为继续信号
  接线一处；其余载文中心组件测试无需改动
  （root.selectListItem / root.checkProgress / itemTitle 绑定等接线
  断言仍成立）。

## 不做

- 不动来源加载分派（loadCurrentSource）与就绪判定
  （canLoad / canContinue / readyForLoad）本体；
- 不动顶部来源切换 Segmented 与 GridLayout 断点布局；
- 不改守卫与时序：去重、预览三条件、进度空守卫、继续进度的
  custom 空文本直接返回与未选中报错、恢复打开 / 启动分发均不变；
  不碰 TypingPage 与 SettingsPage；不改 components/ 与 typing/ 下
  各面板本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，68 个目标（67 → 68，随 part27 +1），
  加载失败 0、绑定环 0、警告 0；HubSelectionHandler 与 TextLoadHubPage
  均加载成功且无消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_hub_selection_handler.py 6 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_source_stack.py、
  tests/test_qml_hub_launch_handler.py、tests/test_qml_hub_bridge_sync.py、
  tests/test_qml_hub_right_panel.py、
  tests/test_qml_hub_progress_restore_dialog.py 等载文中心组件测试合跑
  通过（目标测试合跑 42 项后、同步进度恢复测试后 11 项均通过）；ruff
  新测试文件与同步文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1719 passed、4 skipped、3 errors（合计
  1752 测，较 part26 合计 1746 测 +6，即本轮新增 6 测）；失败 /
  错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点，29 个全部是基线已有节点（更新检查 httpx、内置源、
  容器装配、规则解释器、ui_probe 真机 / 场景 InvalidURL 既有环境性
  失败）；另有 5 个基线节点本轮通过，故无新增失败，不带红提交成立。
  细节见 hidden_files/full_run_phase4_part27.txt。
- 页面行数 740 → 723 行；组件本身 212 行（含文件头约定注释）。

## 后续

- 载文中心剩余内联逻辑：来源加载分派（loadCurrentSource）与就绪
  判定（canLoad / canContinue / readyForLoad）、顶部 Segmented 与
  GridLayout 壳、联邦超时定时器；下一轮按同一模式评估该收尾子系统，
  或转入分发瘦身（Phase 4 后段）。
