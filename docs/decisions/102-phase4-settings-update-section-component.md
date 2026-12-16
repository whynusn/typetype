# ADR-102: Phase 4 设置页关于与更新子系统组件化——抽成 UpdateSection，页面只留实例（Phase 4-part31）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part30（ADR-101）收尾时载文中心逻辑本体已全部组件化，
页面只剩 GridLayout 布局壳，ADR-101 的「后续」点名评估布局壳或
转入分发瘦身。本轮不追布局壳（壳内含左右栏实例的 Layout 约束，
抽离收益有限、绑定风险高），转而收尾设置页最后一个整块内联
子系统：关于与更新（ADR-014 落地的 OTA 更新区）。此前设置页
已有 WenlaiSection / AiSection / KeyboardDevicesSection 三个区块
组件各自状态自洽，更新区是最后一块仍由页面直接持有状态与
Connections 的区块；抽成后设置页只剩外观（主题/字体）、网络、
字提示三组内联卡片，四个区块组件模式至此齐整。

该子系统只有一处绑定结构陷阱：忽略按钮的 ToolTip 原写
`visible: hovered`。在原页面里，hovered 解析到 FluentPage
（QQC Page 自带 hovered），并非按钮本身；组件根为 ColumnLayout，
无 ambient hovered 可解析，冒烟孤立加载即报
`Unable to assign [undefined] to bool`（改动前树冒烟 0 警告，
抽取后首跑 1 警告，git worktree 对照实证）。探针复现确认：
同一子树在 FluentPage 根下不告警、在 ColumnLayout 根下报
`hovered is not defined`。因此迁移时把绑定显式化为按钮自身
hovered，这也是该提示的本意（悬停忽略按钮时显示），而非照搬
原页面解析到整页 hovered 的偶然语义。

## 决策

- 新增 `src/qml/settings/UpdateSection.qml`（qmldir 注册
  `module settings`，与 WenlaiSection / AiSection /
  KeyboardDevicesSection 同目录；根为 ColumnLayout，与三区块
  约定一致：标题行在组件内，桥接经上下文 appBridge 直引，
  不另设 bridge 属性），行为逐字保留，仅一处显式化：
  - 七项更新状态整体迁入组件：updateChecking /
    updateDownloading / updateAvailable / updateVersion /
    updateErrorText / updateProgress / updateChecked；
  - 当前版本卡片（手动检查入口：置 checking、清错误与版本、
    调 `appBridge.checkForUpdate()`，检查中与下载中禁用按钮）
    与更新状态卡片（检查中 / 已是最新 / 发现新版本 /
    下载进度 / 错误）整体迁入；
  - 三路更新信号处理整体迁入组件内 Connections：
    onUpdateCheckFinished（含 wasManual 判定：仅手动检查落地
    「已是最新」反馈，自动检查静默）、
    onUpdateDownloadProgress、onUpdateStatusChanged
   （`error:` 前缀进错误态，downloading / done 只改下载态）；
  - 忽略按钮具名 `dismissButton`，ToolTip 改为
    `visible: dismissButton.hovered`（见背景陷阱说明）；
    组件不直引页面其他区块的状态与控件（字提示模型、
    主题/字体控件、网络卡片均不在组件内）。
- 页面改动只做机械替换：删七项更新状态属性与关于与更新
  整块（两卡片 + 更新 Connections），增 UpdateSection 实例
  （`Layout.fillWidth: true`）；页头注释同步为四区块已拆；
  字提示 Connections 与其余卡片不动；页面 API 不变
  （更新状态本就只在区块内消费，无外部引用）。
- 既有测试同步：新增 `tests/test_qml_settings_update_section.py`
  （4 测）：组件与 qmldir 注册、七项状态与两卡片及检查/
  下载/忽略三路动作、更新信号三路处理与显式 hovered 绑定、
  组件无页面其他区块直引、页面只做实例化且无更新状态与
  更新信号处理残留、字提示接线仍在页面（误删防护）。

## 不做

- 不动外观 / 网络 / 字提示三组内联卡片与字提示 Connections；
- 不改更新检查、下载、忽略的后端行为（update_adapter /
  update_checker 均不动）与文案、守卫、可见性条件；
- 不碰载文中心、跟打页与 FontManagerDialog（其 ToolTip 同款
  ambient hovered 写法在 Dialog 根下不告警，不属本轮范围）；
- 不抽载文中心 GridLayout 布局壳（ADR-101 已评估收益有限）。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，72 个目标（71 → 72，
  随 part31 +1），加载失败 0、绑定环 0、警告 0（显式 hovered
  绑定后，首跑的 1 警告消除；UpdateSection 与 SettingsPage
  均加载成功且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_settings_update_section.py 4 测通过；与
  tests/test_qml_pages.py 合跑 14 项均通过；ruff 新测试文件
  check 与 format check 均通过。
- 全量 pytest：26 failed、1741 passed、4 skipped、3 errors（合计
  1774 测，较 part30 合计 1770 测 +4，即本轮新增 4 测）；失败 /
  错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点——29 个全部为基线已有节点（更新检查 httpx、
  内置源容器装配、规则解释器、ui_probe 真机 / 场景既有环境性
  失败）；另有 5 个基线节点本轮通过（含冒烟警告测试，随本轮
  警告消除而转绿）。细节见
  hidden_files/full_run_phase4_part31.txt。
- 页面行数 522 → 346 行（删更新整块约 183 行、增组件实例与
  注释约 7 行，净 -176）；组件本身 204 行（含文件头约定注释）。

## 后续

- 设置页四个区块组件模式齐整；下一轮按 ADR-101 的后续评估
  分发瘦身（Phase 4 后段），或收尾设置页剩余三组内联卡片
  （外观 / 网络 / 字提示）中可独立成区块的一组。
