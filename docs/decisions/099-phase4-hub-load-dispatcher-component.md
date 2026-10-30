# ADR-099: Phase 4 载文中心加载分派与就绪判定子系统组件化——抽成 HubLoadDispatcher，页面只留薄转发（Phase 4-part28）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part27（ADR-098）收尾后，TextLoadHubPage 剩余的最后一块
大体量内联逻辑是加载分派与就绪判定子系统：来源列表加载分派
（loadCurrentSource）、切片偏好加载（loadSlicePrefs）、当前来源
加载状态（currentSourceLoading）、就绪判定（canLoad /
canContinue）与联邦载文超时兜底定时器（federatedLoadTimeoutTimer）。
ADR-098 的「后续」已点名该子系统为下一候选；本轮按同一模式将其
整体落地。此后页面剩余内联区只剩激活编排（onActiveChanged /
onCurrentSourceChanged）、通知辅助（_notifySuccess）、跟打页跳转
（navigateToTyping）、顶部 Segmented 与 GridLayout 壳。

该子系统有三处时序 / 绑定陷阱：其一，分派顺序——repos 来源须先
同步 per-source 健康状态（零网络）再走注册表列表分派，顺序颠倒
会改变状态消息与快照读取的时序；其二，readyForLoad 的绑定依赖——
custom 字数必须经 QML 属性直接读取，不得经 .pragma library 函数
指针间接读取，否则绑定抓不到依赖（AGENTS.md 已载陷阱）；其三，
超时定时器的启停横跨两路接线——启动编排接线 restart、三处联邦
接线 stop，迁入组件后三处调用点必须一一对应改走组件方法。

## 决策

- 新增 `src/qml/hub/HubLoadDispatcher.qml`（qmldir 注册 `module hub`，
  与其余载文中心组件同目录；根为 Item，非可视处理器，与
  HubSelectionHandler 的处理器约定一致），行为逐字保留：
  - 输入（页面以绑定供给，组件内不读左右栏面板、不调页面函数、
    不直引对话框与启动编排）：`bridge`（页面 appBridge；空守卫与
    分派 / 偏好 / 加载状态的本职桥接调用）；`currentSource` /
    `selectedItem`（分派与判定输入）；`customTextLength`（页面从
    hubSourceStack 原样转发的自定义字数，QML 属性绑定直读）；
    `hasProgress`（继续判定输入）；
  - 加载分派返回值化：桥接为空返回 `{ applied: false }`（页面不做
    任何赋值）；repos 先取 `getFederatedSourceStatuses() || {}` 再调
    `SrcBehav.loadList`（顺序与原体一致），返回
    `{ applied, isRepos, federatedStatuses, statusMessage }`，页面按
    isRepos 写 federatedSourceStatuses、有 statusMessage 才写
    statusMessage（无列表来源的 null 消息守卫逐字保留）；
  - 切片偏好返回值化：桥接 / 偏好为空或 key_stroke_min 未定义时
    返回 null（页面不写面板）；否则返回归一化偏好对象（speed /
    accuracy / passCount 默认值与 onFailAction 三路映射逐字保留），
    页面按字段写回 hubRightPanel 各面板属性（面板写入仍在页面）；
  - 就绪判定：`currentSourceLoading` 直接调 `SrcBehav.isLoading`
    （该函数实现只读桥接各来源 loading 标志与 sourceKey，hub 入参
    未被使用，故组件内传 null，不把页面根传进组件）；`canLoad`
    桥接为空 false、custom 只看 customTextLength > 0、其余来源只看
    selectedItem 非空（repos 不依赖预览内容）；`canContinue` =
    hasProgress && canLoad()；页面 readyForLoad 属性仍为 canLoad()
    && !currentSourceLoading() && !hubRightPanel.validationMessage
    的绑定，绑定链每一环均为 QML 属性直接读取；
  - 联邦超时定时器整体迁入：单发 45s 定时器（与后端
    RegistryAdapter._ENTRIES_REFRESH_TIMEOUT_S = 45 对齐），超时只发
    `federatedLoadTimedOut` 信号，页面接线执行原 onTriggered 体
    （federatedContentLoading 守卫、busy 清除、超时报错、状态消息
    清空）；启停由 `restartFederatedTimeout` /
    `stopFederatedTimeout` 方法供给页面各接线调用（启动编排接线
    一处 restart、联邦接线三处 stop 一一对应）。
- 页面改动只做机械替换：删分派 / 偏好 / 判定 / 定时器本体，增薄转发
  函数与 HubLoadDispatcher 实例（超时信号接线）；激活编排、通知辅助、
  跟打页跳转、顶部 Segmented 与 GridLayout 壳不动；页面 API 不变
  （loadCurrentSource / loadSlicePrefs / currentSourceLoading /
  canLoad / canContinue / readyForLoad 仍为原函数名与属性名，右栏
  输入与刷新分发仍走原调用点）。
- 既有测试同步：新增 `tests/test_qml_hub_load_dispatcher.py`（7 测）：
  组件与 qmldir 注册、输入与超时信号及启停方法、分派本体、偏好
  归一化本体、就绪与定时器本体、组件无页面直引、页面只做实例化
  与薄转发及信号接线且无分派与判定本体残留；
  `tests/test_qml_hub_federated_sync.py` 与
  `tests/test_qml_hub_launch_handler.py` 的页面接线断言同步为组件
  启停方法调用；`tests/test_qml_pages.py` 的桥接契约引用统计计入
  新组件源码（与 part25 计入 HubSourceStack 同一先例），其余载文
  中心组件测试无需改动（右栏输入与刷新分发断言仍成立）。

## 不做

- 不动激活编排（onActiveChanged / onCurrentSourceChanged）本体；
- 不动通知辅助（_notifySuccess）与跟打页跳转（navigateToTyping）；
- 不动顶部来源切换 Segmented 与 GridLayout 断点布局；
- 不改分派顺序、偏好默认值、就绪语义与超时 45s 间隔；
  不碰 TypingPage 与 SettingsPage；不改 components/ 与 typing/ 下
  各面板本体。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，69 个目标（68 → 69，随 part28 +1），
  加载失败 0、绑定环 0、警告 0；HubLoadDispatcher 与 TextLoadHubPage
  均加载成功且无消息。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_hub_load_dispatcher.py 7 测通过；与
  tests/test_qml_pages.py、tests/test_qml_hub_federated_sync.py、
  tests/test_qml_hub_launch_handler.py、tests/test_qml_hub_right_panel.py、
  tests/test_qml_hub_action_bar.py、tests/test_qml_hub_selection_handler.py、
  tests/test_qml_hub_bridge_sync.py、tests/test_qml_hub_progress_restore_dialog.py
  等载文中心组件测试合跑通过（目标测试合跑 59 项均通过）；ruff
  新测试文件与同步文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1726 passed、4 skipped、3 errors（合计
  1759 测，较 part27 合计 1752 测 +7，即本轮新增 7 测）；失败 /
  错误节点集 29 个，与 part27 运行逐项一致、无新增，逐项比对
  `fail_after.txt` 基线（34 个）后：无新增失败节点，29 个全部是
  基线已有节点（更新检查 httpx、内置源容器装配、规则解释器、
  ui_probe 真机 / 场景既有环境性失败）；另有 5 个基线节点本轮
  通过，故无新增失败，不带红提交成立。
  细节见 hidden_files/full_run_phase4_part28.txt。
- 页面行数 723 → 724 行（删本体约 60 行、增组件实例与注释约 60 行，
  净 +1）；组件本身 139 行（含文件头约定注释）。

## 后续

- 载文中心剩余内联逻辑：激活编排、通知辅助、跟打页跳转、顶部
  Segmented 与 GridLayout 壳；下一轮按同一模式评估该收尾子系统，
  或转入分发瘦身（Phase 4 后段）。
