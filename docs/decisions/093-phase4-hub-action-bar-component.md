# ADR-093: Phase 4 载文中心右栏操作区组件化——抽成 HubActionBar，页面只剩实例、输入供给与信号接线（Phase 4-part22）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part21（ADR-092）收尾后，载文中心对话框群已组件化收尾，
但右栏仍留有一块内联 UI：底部状态文案 + 操作按钮行（刷新 /
继续上次进度 / 联邦载文 Busy / 载入跟打）。本轮按同一模式落地
这个完整子系统：右栏操作区。

原内联块（TextLoadHubPage 右栏 ColumnLayout 尾部，约 55 行）
自包含程度高：状态文案只读 errorMessage / statusMessage 两路
属性；三按钮的可见性与启用条件只读当前来源能力位、加载状态、
可继续状态与就绪表达；点击行为分别是刷新分发、继续进度与启动
跟打——三者都是页面级动作（刷新要调 loadCurrentSource 或桥接
refreshFederatedAll，继续要调 continueLastProgress，启动要调
hubLaunchHandler.launch），不属于操作区本职。可见性 / 启用条件
可以整体迁入组件，动作分发走信号回页面——边界清晰，可以整体
迁出而不改时序与守卫。

## 决策

- 新增 `src/qml/hub/HubActionBar.qml`（qmldir 注册 `module hub`，
  与 HubProgressRestoreDialog 同目录，因为它属于载文中心而非
  通用 components/ 对话框；根类型为 ColumnLayout，状态文案与
  按钮行整体迁入），行为逐字保留：
  - 输入十项（页面以绑定供给）：
    `errorMessage` / `statusMessage`（状态文案两路）、
    `currentSource`（仅用于刷新按钮的 repos 排除）、
    `supportsRefresh` / `supportsProgress`（当前来源的能力位，
    页面从 `SrcBehav.capabilities[currentSource]` 查后以布尔值
    传入，组件内不读 TextSourceBehaviors）、
    `currentSourceLoading`（页面以 `root.currentSourceLoading()`
    供给，刷新按钮 enabled 取反；函数调用绑定已有
    HubLaunchHandler 的 `itemTitle: root.itemDisplayTitle()` 在
    先，不引入新绑定机制）、`canContinue`（页面以
    `root.canContinue()` 供给，继续按钮的 visible 与 enabled
    同取此值）、`federatedContentLoading`（Busy 的 running /
    visible 与载入跟打按钮的高亮 / enabled 取反均取此值）、
    `readyForLoad`（页面以 `root.readyForLoad` 供给，载入跟打
    按钮的高亮与 enabled 同取 readyForLoad 且
    !federatedContentLoading）；
  - 状态文案：有错误时显示错误，否则显示状态；文案为空时不
    显示；错误时用 systemCriticalColor，否则用
    textSecondaryColor，与原内联 Text 的三元逻辑一致；
  - 刷新按钮：visible 为 supportsRefresh 且 currentSource 不是
    repos（开源文库左栏自带「刷新全部」与源级刷新，右栏不再
    重复）；enabled 为 !currentSourceLoading；点击只发
    `refreshRequested`；
  - 继续按钮：visible 与 enabled 同取 canContinue；点击只发
    `continueRequested`；
  - 联邦载文 Busy：running 与 visible 同取
    federatedContentLoading（`visible: running`，与原内联一致）；
  - 载入跟打按钮：highlighted 与 enabled 同取 readyForLoad 且
    !federatedContentLoading；点击只发 `launchRequested`；
  - 间距约定：根 ColumnLayout 的 spacing 取 10，与原右栏
    ColumnLayout 的 spacing 一致，状态文案与按钮行的间距与
    抽取前相同；根实例在页面侧以 `Layout.fillWidth: true`
    承接原两块的外层布局；
  - 约定说明：动作分发一律发信号，由页面接线执行原内联
    onClicked 本体（刷新接线：无桥接直接返回；repos 走
    refreshFederatedAll，其余走 loadCurrentSource——该分支在
    页面侧原样保留，仅作防卫，正常路径因 visible 已排除
    repos 而走不到；继续接线调 continueLastProgress；启动接线
    调 hubLaunchHandler.launch()）；组件内不直引 appBridge、
    不调页面函数、不读面板 id（textLoadPanel /
    sliceSettingsPanel / sliceCriteriaPanel）、不读 SrcBehav。
- 页面改动只做机械替换：删内联状态文案与按钮行，增组件实例
  与三路信号接线；右栏其余部分（标题行、TextInfoCard、
  SliceSettingsPanel / SliceCriteriaPanel）不动。
- 至此 TextLoadHubPage 右栏不再有任何内联操作区：状态文案与
  三按钮 + Busy 只存在于 HubActionBar 内。
- 既有测试同步：新增 `tests/test_qml_hub_action_bar.py`（6 测）：
  组件与 qmldir 注册、根类型与输入属性及三路信号、状态文案
  逻辑、三按钮与 Busy 的可见性 / 启用逻辑、无页面直引约束、
  页面只做实例化与接线且无内联按钮文案残留；
  `tests/test_qml_pages.py` 无需改动（本轮不移动任何桥接调用，
  刷新分发与启动分发仍在页面接线体内）。

- 页面行数 931 → 903 行（删内联状态文案与按钮行，增组件实例
  及注释）；组件本身 107 行（含文件头约定注释）。

## 不做

- 不动右栏其余内联 UI（标题行与重命名 / 删除按钮、TextInfoCard、
  SliceSettingsPanel / SliceCriteriaPanel）：切片面板的 id 仍被
  HubLaunchHandler 输入与 loadSlicePrefs 引用，整体迁出需先重
  构面板属性转发，留待后续轮次按同一模式评估；
- 不动选择与展示函数（selectListItem / itemDisplay* /
  checkProgress / continueLastProgress 本体，ADR-092 后续所列）：
  继续按钮的接线只是调 continueLastProgress，其进度查询与
  回退逻辑不变，函数本体整体抽取留待后续轮次；
- 不改守卫与时序：刷新按钮的 repos 排除、继续按钮的
  canContinue 双条件、载入跟打按钮的高亮与启用双条件、联邦
  Busy 的 running / visible 联动均不变；信号接线同步执行，
  与原 onClicked 时序一致；
- 不碰 TypingPage 与 SettingsPage；不改 RinUI Button /
  BusyIndicator 本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标（按 qmldir/目录发现），63 个
  目标，加载失败 0、绑定环 0、警告 0；HubActionBar 与
  TextLoadHubPage 均加载成功（62 → 63，+1 个新组件目标）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 tests/test_qml_hub_action_bar.py 6 测通过；与
  tests/test_qml_pages.py 合跑 16 测通过；ruff 新测试文件 check
  与 format check 均通过。
- 全量 pytest：26 failed、1691 passed、4 skipped、3 errors；
  通过数较 part21 的 1685 增加 6（即新增 6 测）；失败节点集与
  part21 全量结果逐项比对完全一致，与 fail_after.txt 基线比对
  无新增失败（既有环境性失败，失败集为基线子集）。

## 后续

- 载文中心剩余大块：右栏标题行与切片面板区（标题行、重命名 /
  删除按钮、TextInfoCard、SliceSettingsPanel /
  SliceCriteriaPanel，需先重构面板属性转发）；选择与展示函数
  （selectListItem / itemDisplay* / checkProgress /
  continueLastProgress 本体）；下一轮按同一模式评估其中一个
  完整子系统，或转入分发瘦身（Phase 4 后段）。
