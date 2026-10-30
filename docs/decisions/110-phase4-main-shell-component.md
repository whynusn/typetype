# ADR-110: Phase 4 主壳组件化——导航定义与全局通知抽成 shell/ 组件，Main.qml 只留窗口属性与接线（Phase 4-part39）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part38（ADR-109）收尾上传页时已在“后续”中点名主壳为
下一轮：Main.qml 是最后一个未组件化的壳——五项导航定义（跟打 /
载文 / 薄弱字 / 个人中心 / 设置）与全局通知子系统（通知管理器实例
+ 自动检查更新提示接线）全部内联于窗口根；全仓 grep 已证实两组
内部标识除 Main.qml 本身外无任何外部引用，唯有一处外部契约必须
保住：各页经 `Window.window.appNotificationManager` 调全局通知
（UploadTextPage、TypingNotifier、HubActivationHandler 等多处），
故管理器实例必须仍以同名别名挂在窗口根上。两组是主壳的全部
可抽取子系统，整壳收尾后 Phase 4 已组件化的范围再添一壳；
窗口失活暂停（`onActiveChanged` 调
`pauseTypingFromWindowDeactivate`）是窗口自身的 active 行为，
不是子系统，留壳。

## 决策

- 新增 `src/qml/shell/MainNavigation.qml`（qmldir 注册
  `module shell`，根为 QtObject 纯数据定义，不持有窗口状态、不直引
  appBridge），行为逐字保留：五项标题 / 图标 / 位置与原
  `navigationItems` 逐字一致；页面仍用 `Qt.resolvedUrl` 解析——
  本文件位于 `src/qml/shell/`，故用 `"../pages/..."`，解析后的
  绝对 URL 与原 Main.qml 的 `"pages/..."` 完全一致，共用
  NavigationView 单实例缓存（TypingHubNavigator 的分片配置跳转
  push 的也是同一绝对 URL，见其文件头注释）；defaultPage 不在
  本组件内，仍由 Main.qml 持有（它是窗口的初始页选择，不是导航
  定义本身）。
- 新增 `src/qml/shell/MainGlobalNotifier.qml`（根为 Item），行为
  逐字保留：AppNotificationManager 实例的顶部居中锚定 / 上边距
  12 / 宽 `min(parent.width - 48, 420)` / z 999 逐字一致——父级由
  窗口换为组件根 Item，主壳以 `anchors.fill: parent` 实例化本组件，
  故管理器相对窗口的几何不变；更新提示 Connections 逐字一致
  （守卫 appBridge 非空，available 且 version 非空时弹 6000ms
  提示，文案不变）；处理器直接调组件内 id，不经 Window.window
  （Connections 不是 Item，附加属性无从解析，见 AGENTS.md 陷阱）；
  管理器以 `notificationManager` 别名转发，主壳的
  `appNotificationManager` 别名经此别名链到实例，各页调用不变。
- 主壳改动只做机械替换：Main.qml 由 87 行缩为 41 行，只留
  窗口尺寸 / 最小尺寸 / 标题、失活暂停接线、appNotificationManager
  别名、两组件实例与 `navigationItems: mainNavigation.items` 绑定、
  defaultPage；主壳不再直接导入 QtQuick.Controls（QQC）与
  QtQuick.Layouts（均随两组迁入组件或本来无用）与 managers 目录。

## 不做

- 不改五项导航的标题 / 页面 / 图标 / 位置、窗口尺寸与标题、
  失活暂停接线、通知锚定与提示文案、defaultPage（信号化与别名化
  为等价替换，语义不变）；
- 不改 AppNotificationManager 本体（managers/ 目录不动）与各页
  的 `Window.window.appNotificationManager` 调用点；
- 不碰跟打页（TypingPage，539 行核心画布）与载文中心页
  （TextLoadHubPage，691 行核心编排）——二者剩余内联为核心本体而非
  可独立抽取的子系统，留待 Phase 4 后段评估。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，88 个目标（86 → 88，随
  part39 +2），加载失败 0、绑定环 0；唯一 1 条警告为 Main.qml 的
  `qt.qml.propertyCache.append`（`enabled` 成员覆盖），已用 stash
  对照基线：86 目标基线轮同样有该警告（仅类型编号不同），属既有
  环境波动，本轮无新增警告。
- `tools/ui_probe/lint.py` 全树扫描：退出 0（新组件 Connections
  不引用 Window.window，符合静态门禁）。
- 新增 tests/test_qml_main_shell.py 4 测通过；与
  tests/test_qml_pages.py（含随组件迁移的载文入口断言）、
  tests/test_qml_shortcuts.py（失活暂停断言仍在主壳）、
  tests/test_qml_upload_page.py、tests/test_qml_weakchars_page.py、
  tests/test_qml_profile_page_complete.py 合跑 24 项均通过；ruff
  新测试文件与改动测试文件 check 与 format check 均通过
  （test_qml_pages.py 既有导入排序由 ruff --fix 顺手修正）。
- 全量 pytest：28 failed、1773 passed、4 skipped、6 errors（合计
  1811 测，较 part38 合计 1807 测 +4，即本轮新增 4 测）；失败 /
  错误节点 34 个全部属于 fail_after.txt 基线 34 个，无新增失败
  节点（节点数较 part38 轮的 29 个多出 5 个，均为基线内 ui_probe
  环境敏感节点的显隐波动，非新回归）。细节见
  hidden_files/full_run_phase4_part39.txt。

## 后续

- 主壳组件化至此完成；Phase 4 下一轮按 ADR-109 的后续转入分发
  瘦身（Phase 4 后段），或评估跟打页 / 载文中心核心布局本体；
  二者不在同一轮内混做。
