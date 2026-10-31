# ADR-113: Phase 4 载文中心主布局组件化——最后的内联布局壳抽成 hub/ 组件，页面不再持有布局本体（Phase 4-part42）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part41（ADR-112）收尾跟打页布局时已点名：载文中心页
（TextLoadHubPage，691 行）的剩余内联为核心本体，留待后段评估，
不与跟打页混做。本轮评估载文中心页后确认：页面的逻辑子系统
此前已全部组件化（part16–part30），页面仅剩最后的内联
ColumnLayout 本体未抽取——顶部来源切换 + 主体 GridLayout
（左栏来源栈 / 右栏面板）；其余皆为组件实例、信号接线、薄转发
函数与页面属性。布局抽取后，载文中心页的组件化在布局层正式
收口；跟打页与载文中心页至此均只剩实例与接线。

布局抽取的难点不在顺序与尺寸（逐字搬运即可），而在页面其余
接线仍以原名直引布局内对象：hubSourceStack / hubRightPanel 在
选择与展示、启动编排、偏好加载、就绪判定、联邦接线、恢复对话
框等十余处出现；hubSourceSwitcher.sourceKeys 派生
currentSourceIndex；若只把对象迁入组件而不透出，全部接线都要
改名，改动面与回归风险远大于布局本身。

## 决策

- 新增 `src/qml/hub/HubMainLayout.qml`（qmldir 注册
  `module hub`，根为 Item、内层 ColumnLayout 撑满父项，与
  TypingMainLayout 同构），布局本体逐字保留：顺序、断点、
  尺寸、边距与可见性条件均与原内联一致。
- 输入一律由页面以属性供给，组件内不新增桥接直引与对话框
  直引（与 HubSourceStack / HubRightPanel 的约定一致）：
  共享与左栏十五件套（bridge / currentSourceIndex / currentSource /
  localItems / trainerItems / federatedEntries / selectedItem /
  federatedSourceStatuses / localListError / trainerListError /
  reposEntriesError / pageHeight / wideMode / isListSource，其中
  pageHeight 为页面可视高度、供 GridLayout 高度兜底
  `max(implicitHeight, pageHeight - 180)`）；右栏十八件套
  （panelTitle / panelInfoTextId / panelInfoCharCount /
  panelInfoContent / panelInfoVisible / panelSupportsEdit /
  panelHasSelected / panelSelectedIsBundled / panelErrorMessage /
  panelStatusMessage / panelSupportsRefresh / panelSupportsProgress /
  panelCurrentSourceLoading / panelCanContinue /
  panelFederatedContentLoading / panelReadyForLoad，页面以
  itemDisplay* 函数与 SrcBehav 能力位供给）。
- 输出以属性别名转发：sourceKeys（只读，切换组件转发，页面
  currentSourceIndex 仍由此派生，定义只此一份）/
  hubSourceStack / hubRightPanel 指向布局内对应对象，绑定链为
  直接 QML 属性读取，不经 JS 库函数指针（AGENTS.md 陷阱）。
  页面以同名别名承接，其余接线代码逐字不变——这是本轮刻意
  保留的最小改动面。
- 动作以二十二路信号转发，页面接线执行原内联本体与守卫：
  sourceSelected（切源）/ 左栏十五路 / 右栏五路（重命名 /
  删除 / 刷新 / 继续 / 载入），另加 sliceModeCheckedMirrored
  一路（见陷阱与修正）。
- TextLoadHubPage 由 691 行缩为 659 行：内联 ColumnLayout
  替换为 HubMainLayout 实例与输入供给、信号接线；页面只留
  组件实例、信号接线、薄转发函数与两行布局别名，不再持有
  任何布局本体。页面侧实例以 `Layout.fillWidth: true` 承接
  FluentPage 内容区 ColumnLayout 的宽度（AGENTS.md：
  FluentPage 内容区子项必须用 `Layout.*` 而非 `anchors`），
  高度由组件隐式高度承接内容高度。

## 陷阱与修正（本轮实测，须逐字保留）

- 分片开关镜像不用别名：HubRightPanel 的 sliceModeChecked
  为组件自有属性（见 ADR-107 文件头陷阱说明），内层复选框
  改值时若页面以绑定供给，绑定会被内层赋值打断、此后分叉。
  故布局内以 `onSliceModeCheckedChanged` 把新值经
  sliceModeCheckedMirrored(bool checked) 信号送回页面镜像，
  页面只写 `onSliceModeCheckedMirrored: root.sliceModeChecked
  = checked`，绝不写 sliceModeChecked 绑定；页面值不回供给
  组件，不构成回路。
- 独立冒烟零宽陷阱：组件根若直接用 ColumnLayout 并写
  `width: parent.width`，独立冒烟加载时父项为 null，宽度绑定
  无从求值。修正：根改为 Item（与 TypingMainLayout 同构）、
  内层 ColumnLayout 以 `anchors.fill: parent` 撑满，隐式宽高
  由内层 ColumnLayout 供给；修正后冒烟 91 目标 0 失败 0 绑定环
  0 警告（90 → 91，新组件 +1；上一轮的 1 既有警告随布局抽取
  消除）。
- GridLayout 高度兜底的 root 引用：原内联
  `root.height - 180` 的 root 是页面；迁入组件后必须改为
  pageHeight 输入属性（页面以 `root.height` 供给），不得在
  组件内直引页面根，否则独立加载时页面根不可见。
- 左栏 Layout.* 的 root 引用：原内联 `root.wideMode` /
  `root.isListSource` 在组件内必须改为布局根
  （hubLayout.wideMode / hubLayout.isListSource），而信号接线
  体迁回页面后其中的 root 仍指页面——同一标识在两处含义
  不同，搬运时须逐处核对，不可全局替换。

## 不做

- 不改布局顺序、断点、尺寸、边距、可见性条件与各子组件本体；
- 不改页面其余接线的动作、守卫与调用顺序（选择去重守卫、
  联邦超时启停、恢复对话框打开入口、分片开关镜像方向均逐字保留）；
- 不碰跟打页与三仓（open-typing-texts / ott-source-hub）；
  Phase 4 下一轮评估分发瘦身或载文中心薄转发函数区的进一步
  收敛，不在本轮混做。

## 验证

- ui_probe 冒烟：91 个目标（90 → 91，新组件 +1），加载失败 0、
  绑定环 0、警告 0。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_hub_main_layout.py（组件与 qmldir 注册、
  根结构、单实例与二十二路转发、输入 / 别名 / 信号、组件零
  页面引用、页面实例与接线、页面零布局本体）。
- 既有测试改指组件的断言同步迁移：来源切换、来源栈、操作区、
  标题行、右栏、页面级、加载分派（共 7 份），其余断言不变；
  目标测试合跑 43 过。
- 新增测试文件与改动测试文件 ruff check / format 通过。
- 全量 pytest：26 failed、1790 passed、4 skipped、3 errors
  （合计 1823 测，较 part41 合计 1817 测 +6，即本轮新增 6 测）；
  与 fail_after.txt 基线 34 节点比对：失败节点现为 29 个，
  6 个基线节点消除（含 test_no_unexpected_warnings，随冒烟
  警告清零而转绿），唯一“新增”行是场景测试由基线中的 ERROR
  变为 FAILED——经干净树（git stash）复测，同一 InvalidURL
  装配失败在 HEAD 上已存在，属既有环境性失败，非本轮回归；
  其余节点与基线一致，无新增代码回归。细节见
  hidden_files/fail_run_part42.txt。

## 后续

- 载文中心页布局层收口；页面现只剩组件实例、信号接线、薄转发
  函数与布局别名。
- Phase 4 下一轮评估分发瘦身或薄转发函数区收敛，不与本轮混做。
