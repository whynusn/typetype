# ADR-100: Phase 4 载文中心激活编排与导航子系统组件化——抽成 HubActivationHandler，页面只留实例与信号接线（Phase 4-part29）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part28（ADR-099）收尾后，TextLoadHubPage 剩余的最后一块
内联逻辑是激活编排与导航子系统：页面激活编排（onActiveChanged /
onCurrentSourceChanged）、成功通知辅助（_notifySuccess）与跟打页
跳转（navigateToTyping）。ADR-099 的「后续」已点名该子系统为下一
候选；本轮按同一模式将其整体落地。此后页面剩余内联区只剩顶部
Segmented 与 GridLayout 壳、各组件实例及信号接线——载文中心逻辑
本体至此全部组件化。

该子系统有两处时序 / 作用域陷阱：其一，激活执行顺序——来源变化
时 currentSource 的写入会同步触发来源切换处理（复位、加载），
其后才清 initialSource、再读切片偏好，顺序调换会改变复位与加载
的时序（来源未变时则直接加载、再读偏好，不复位）；其二，通知与
跳转的作用域——原页面注释已载明，Connections 不是 Item，在其
作用域里写 Window.window 会在每次信号分发时报警告，必须收敛到
Item 作用域内的函数里解析（AGENTS.md 已载陷阱，TypingNotifier /
TypingHubNavigator 为同类先例）；其三，跳转 URL 的基准——
Qt.resolvedUrl 以调用文件所在目录为基准，组件位于 hub/ 目录，
故须用 ../pages/TypingPage.qml 拼出与原页面内联调用相同的
pages/TypingPage.qml 绝对 URL（与 TypingHubNavigator 的反向跳转
惯例一致）。

## 决策

- 新增 `src/qml/hub/HubActivationHandler.qml`（qmldir 注册 `module hub`，
  与其余载文中心组件同目录；根为 Item，非可视处理器，与
  HubLoadDispatcher 的处理器约定一致），行为逐字保留：
  - 输入（页面以绑定供给，组件内不调页面函数、不写页面属性，
    避免绑定被组件内写断）：`active` / `initialSource` /
    `currentSource`（页面属性原样绑定）；
  - 激活编排信号化：激活时（非激活不做任何事）initialSource 与
    currentSource 不同时只发 `applyInitialSourceRequested`（页面
    接线先写 currentSource、再清 initialSource；写入同步触发本
    组件的 onCurrentSourceChanged，先复位、再发加载——与原体
    执行顺序一致），来源未变时直接发 `loadCurrentRequested`，
    两种情形最后都发 `loadSlicePrefsRequested`（原体激活末尾无
    条件读切片偏好）；来源切换时先发 `sourceResetRequested`
    （页面接线复位选中项 / 预览 / 错误 / 状态 / 三路列表错误 /
    hasProgress 八项，与原体复位表一一对应），激活状态下再发
    `loadCurrentRequested`（if (active) 守卫逐字保留）；
  - 通知与跳转为组件函数：`notifySuccess(message, duration)` 与
    `navigateToTyping()` 逐字搬运，函数体在组件 Item 作用域内
    解析 Window.window（与 TypingNotifier / TypingHubNavigator
    惯例一致）；页面各调用点直接调组件函数（启动编排
    onNavigateRequested、晴发文 / AI 即时源加载、添加订阅成功
    通知三处调用点一一对应改走组件函数），页面不再保留同名函数。
- 页面改动只做机械替换：删激活编排 / 通知 / 跳转本体，增
  HubActivationHandler 实例（输入绑定与四路信号接线）；顶部
  Segmented 与 GridLayout 壳、各组件实例及信号接线不动；页面
  API 不变（loadCurrentSource / loadSlicePrefs 等薄转发函数名与
  readyForLoad 等属性名不变，右栏输入与刷新分发仍走原调用点）。
- 既有测试同步：新增 `tests/test_qml_hub_activation_handler.py`（7 测）：
  组件与 qmldir 注册、输入与四路信号、激活本体、来源切换本体、
  通知与跳转本体、组件无页面直引、页面只做实例化与信号接线且
  无激活与导航本体残留；`tests/test_qml_pages.py` 的跳转断言、
  `tests/test_qml_hub_add_repo_dialog.py` 的通知调用点断言、
  `tests/test_qml_hub_launch_handler.py` 的跳转调用点断言同步为
  组件函数调用；其余载文中心组件测试无需改动。

## 不做

- 不动顶部来源切换 Segmented 与 GridLayout 断点布局；
- 不改激活顺序、复位表、通知文案与跳转目标；
  不碰 TypingPage 与 SettingsPage；不改 components/ 与 typing/ 下
  各面板本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，70 个目标（69 → 70，随 part29 +1），
  加载失败 0、绑定环 0、警告 0；HubActivationHandler 与 TextLoadHubPage
  均加载成功且无消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_hub_activation_handler.py 7 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_load_dispatcher.py、
  tests/test_qml_hub_selection_handler.py、tests/test_qml_hub_source_stack.py、
  tests/test_qml_hub_launch_handler.py、tests/test_qml_hub_add_repo_dialog.py、
  tests/test_qml_hub_right_panel.py、tests/test_qml_hub_action_bar.py、
  tests/test_qml_hub_bridge_sync.py、tests/test_qml_hub_federated_sync.py、
  tests/test_qml_hub_progress_restore_dialog.py 等载文中心组件测试合跑 78 项均通过；
  ruff 新测试文件与同步文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1733 passed、4 skipped、3 errors（合计
  1766 测，较 part28 合计 1759 测 +7，即本轮新增 7 测）；失败 /
  错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点，29 个全部是基线已有节点（更新检查 httpx、
  内置源容器装配、规则解释器、ui_probe 真机 / 场景既有环境性
  失败）；另有 5 个基线节点本轮通过，故无新增失败，不带红提交成立。
  细节见 hidden_files/full_run_phase4_part29.txt。
- 页面行数 724 → 713 行（删本体约 50 行、增组件实例与注释约 40 行，
  净 -11）；组件本身 87 行（含文件头约定注释）。

## 后续

- 载文中心逻辑本体至此全部组件化，页面剩余内联区只剩顶部
  Segmented 与 GridLayout 壳；下一轮按同一模式评估该布局壳是否
  值得组件化，或转入分发瘦身（Phase 4 后段）。
