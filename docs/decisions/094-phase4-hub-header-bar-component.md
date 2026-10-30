# ADR-094: Phase 4 载文中心右栏标题行组件化——抽成 HubHeaderBar，页面只剩实例、输入供给与信号接线（Phase 4-part23）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part22（ADR-093）收尾后，载文中心右栏底部操作区已组件化，
但右栏顶部仍留有一块内联 UI：标题行（打开图标 + 标题文案 +
来源专属重命名 / 删除按钮行）。本轮按同一模式落地这个完整子系统：右栏标题行。

原内联块（TextLoadHubPage 右栏 ColumnLayout 顶部，约 40 行）
自包含程度高：图标与标题只读 itemDisplayTitle()；编辑按钮行的可见性
只读当前来源能力位与选中状态；两按钮的启用条件只读选中项与内置标志；
点击行为分别是打开重命名 / 删除对话框——两者都是页面级对话框实例，
不属于标题行本职。可见性 / 启用条件可以整体迁入组件（能力位与选中
状态以布尔值供给），打开动作走信号回页面——边界清晰，可以整体
迁出而不改时序与守卫。

## 决策

- 新增 `src/qml/hub/HubHeaderBar.qml`（qmldir 注册 `module hub`，
  与 HubActionBar 同目录，因为它属于载文中心而非通用 components/
  对话框；根类型为 RowLayout，标题行整体迁入），行为逐字保留：
  - 输入四项（页面以绑定供给）：
    `title`（页面以 `root.itemDisplayTitle()` 供给，标题 Text 的
    BodyStrong 与 ElideRight 不变）、
    `supportsEdit`（页面从 `SrcBehav.capabilities[currentSource]`
    查后以布尔值传入，组件内不读 TextSourceBehaviors）、
    `hasSelected`（页面以 `root.selectedItem !== null` 供给，
    编辑按钮行的 visible 与两按钮的 enabled 同取此值）、
    `selectedIsBundled`（页面以 `root.selectedItem ?
    root.selectedItem.isBundled : false` 供给，两按钮的 enabled
    取反；无选中时传 false，行已隐藏，与原内联
    `root.selectedItem && !root.selectedItem.isBundled` 在
    可见路径上的取值一致）；
  - 图标：`ic_fluent_open_20_regular`，18×18，primaryColor，与原内联一致；
  - 编辑按钮行：`visible: supportsEdit && hasSelected`，spacing 4；
  - 重命名 / 删除按钮：16 号 ToolButton、flat、图标与 ToolTip 文案
    （`重命名` / `删除`，`visible: parent.hovered`）不变；
    enabled 同取 `hasSelected && !selectedIsBundled`；点击只发
    `renameRequested` / `deleteRequested`；
  - 间距约定：根 RowLayout 的 spacing 取 8，与原内联行一致；
    根实例在页面侧以 `Layout.fillWidth: true` 与
    `Layout.preferredHeight: 28` 承接原内联行的外层布局；
  - 约定说明：打开动作一律发信号，由页面接线执行原内联
    onClicked 本体（重命名接线调 `renameArticleDialog.open()`，
    删除接线调 `deleteArticleDialog.open()`）；组件内不直引
    appBridge、不调页面函数、不读对话框 id、不读 SrcBehav、
    不读选中项对象。
- 页面改动只做机械替换：删内联标题行，增组件实例与两路信号接线；
  右栏其余部分（分隔线、TextInfoCard、SliceSettingsPanel /
  SliceCriteriaPanel、HubActionBar）不动。
- 至此 TextLoadHubPage 右栏顶部不再有任何内联标题行：打开图标、
  标题文案与重命名 / 删除按钮只存在于 HubHeaderBar 内。
- 既有测试同步：新增 `tests/test_qml_hub_header_bar.py`（5 测）：
  组件与 qmldir 注册、根类型与输入属性及两路信号、标题与编辑行
  逻辑、无页面直引约束、页面只做实例化与接线且无内联标题行残留；
  `tests/test_qml_pages.py` 无需改动（本轮不移动任何桥接调用，
  对话框打开仍在页面接线体内）；
  `tests/test_qml_hub_local_article_dialogs.py` 同步一处断言：
  其打开断言由原内联 `onClicked: …Dialog.open()` 改为
  HubHeaderBar 的 `onRenameRequested / onDeleteRequested` 接线，
  其余断言（实例供给、旧 id 与调用迁出）不变。

- 页面行数 903 → 878 行（删内联标题行，增组件实例及注释）；
  组件本身 77 行（含文件头约定注释）。

## 不做

- 不动右栏其余内联 UI（分隔线、TextInfoCard、SliceSettingsPanel /
  SliceCriteriaPanel）：切片面板的 id 仍被 HubLaunchHandler 输入与
  loadSlicePrefs 引用，整体迁出需先重构面板属性转发，留待后续轮次
  按同一模式评估；
- 不动选择与展示函数（selectListItem / itemDisplay* / checkProgress /
  continueLastProgress 本体，ADR-093 后续所列）：标题文案的供给
  只是调 itemDisplayTitle()，函数本体整体抽取留待后续轮次；
- 不改守卫与时序：编辑行的 supportsEdit 与选中双条件、两按钮的
  内置禁用、ToolTip 的 hover 可见均不变；信号接线同步执行，
  与原 onClicked 时序一致；
- 不碰 TypingPage 与 SettingsPage；不改 RinUI ToolButton / IconWidget 本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），64 个
  目标，加载失败 0、绑定环 0、警告 0；HubHeaderBar 与
  TextLoadHubPage 均加载成功（63 → 64，+1 个新组件目标）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_header_bar.py 5 测通过；与
  tests/test_qml_hub_action_bar.py、tests/test_qml_pages.py 合跑
  21 测通过；ruff 新测试文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1696 passed、4 skipped、3 errors；
  通过数较 part22 的 1691 增加 5（即新增 5 测，含同步后恢复的
  本地文章对话框 1 测）；失败节点集与 part22 全量结果逐项比对
  完全一致，与 fail_after.txt 基线比对无新增失败（既有环境性
  失败，失败集为基线子集）。

## 后续

- 载文中心剩余大块：右栏切片面板区（分隔线、TextInfoCard、
  SliceSettingsPanel / SliceCriteriaPanel，需先重构面板属性转发）；
  选择与展示函数（selectListItem / itemDisplay* / checkProgress /
  continueLastProgress 本体）；下一轮按同一模式评估其中一个
  完整子系统，或转入分发瘦身（Phase 4 后段）。
