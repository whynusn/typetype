# ADR-104: Phase 4 设置页网络子系统组件化——抽成 NetworkSection，页面只留实例（Phase 4-part33）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part32（ADR-103）收尾时设置页已齐整五个区块组件
（WenlaiSection / AiSection / KeyboardDevicesSection /
UpdateSection / AppearanceSection），
但页面仍内联两组卡片：网络（打字历史 / 开源文库）与字提示。
ADR-103 的「后续」点名收尾其中可独立成区块的一组。本轮抽
网络：它是两组中状态最自洽的一组——打字历史卡片只依赖
appBridge 的打字历史属性与写回槽，开关卡片只依赖脚本开关
属性与等值守卫写回，且此前全仓 grep 已证实
historyMaxSpinBox / registryUrlCard / ottScriptsSwitch 除
SettingsPage 本身与 part32 测试的页面残留守卫外无任何外部
引用（页面 API 不变的前提成立；ProfilePage 只读
typingHistoryCount 属性，不碰页面控件）。

该子系统没有 UpdateSection 式的 ambient 属性陷阱，也没有
AppearanceSection 式的加载时序点：两卡片均不依赖 FluentPage
附加属性、无 Connections、无模型、无对话框，整体平移后解析
不变；原页面两卡片与组件的导入集合一致（QtQuick / QQC /
Layouts / RinUI / components），SpinBox 与 Switch 的解析与
原页面相同。

## 决策

- 新增 `src/qml/settings/NetworkSection.qml`（qmldir 注册
  `module settings`，根为 ColumnLayout，与 AppearanceSection /
  UpdateSection 约定一致：标题行在组件内，桥接经上下文
  appBridge 直引，不另设 bridge 属性），行为逐字保留：
  - 网络标题行 + 打字历史卡片整体迁入：SpinBox 范围
    100–100000、步长 1000、初值取 typingHistoryMaxRecords
    （缺省 2000）、改值调 setTypingHistoryMaxRecords，
    当前条数取 typingHistoryCount；
  - 开源文库卡片整体迁入：远程脚本 Switch 初值取
    scriptsEnabled，等值守卫后调 setScriptsEnabled（防绑定
    回写反馈环的注释逐字保留），Windows 默认关闭的沙箱说明
    与中立工具免责说明逐字保留。
  - 组件不直引页面其他区块的状态与控件（字提示模型、
    外观 / 更新 / 晴发文 / AI / 键盘区块均不在组件内）。
- 页面改动只做机械替换：删网络标题行与两卡片，增
  NetworkSection 实例（`Layout.fillWidth: true`，保持原顺序：
  外观区块之后、晴发文区块之前）；页头注释同步为六区块已拆，
  本页只保留字提示；页面 API 不变（网络状态本就只在区块内
  消费，无外部控件引用）。
- 既有测试同步：新增 `tests/test_qml_settings_network_section.py`
  （3 测）：组件与 qmldir 注册、网络两卡片与写回守卫及组件无
  页面其他区块直引、页面只做实例化且无网络状态残留、字提示
  接线与字提示卡片仍在页面（误删防护）；part32 测试的「网络
  卡片仍在页面」守卫随本轮过期，改为字提示单守卫并注明
  part33 迁移（Appearance 组件本身的网络禁引断言不受影响）。

## 不做

- 不动字提示（方案卡片、字提示模型与同步函数、字提示
  Connections 与页面 onCompleted 的字提示加载）；
- 不改打字历史上限、当前条数、脚本开关的后端行为与文案、
  范围、步长、守卫、可见性条件；
- 不碰载文中心、跟打页与 WenlaiSection / AiSection /
  KeyboardDevicesSection / UpdateSection / AppearanceSection
  五个既有区块组件。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，74 个目标（73 → 74，
  随 part33 +1），加载失败 0、绑定环 0、警告 0
  （NetworkSection 与 SettingsPage 均加载成功且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_settings_network_section.py 3 测通过；与
  tests/test_qml_settings_appearance_section.py、
  tests/test_qml_settings_update_section.py 及
  tests/test_qml_pages.py 合跑 21 项均通过；ruff 新测试文件与
  part32 测试文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1748 passed、4 skipped、3 errors（合计
  1781 测，较 part32 合计 1778 测 +3，即本轮新增 3 测）；
  失败 / 错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点——29 个与 part32 失败集完全一致（更新检查
  httpx、内置源容器装配、规则解释器、ui_probe 真机 / 场景既有
  环境性失败；其中 test_every_scenario_passes 与 part32 相同由
  ERROR 转为 FAILED，节点本身基线已有，非新增）；另有 5 个基线
  节点本轮通过（含冒烟警告测试）。细节见
  hidden_files/full_run_phase4_part33.txt。
- 页面行数 239 → 158 行（删网络整块约 87 行、增组件实例与
  注释约 6 行，净 -81）；组件本身 103 行（含文件头约定注释）。

## 后续

- 设置页六区块组件模式齐整；页面剩余内联只有字提示一组
  卡片与接线，下一轮按同一模式评估字提示区块的独立成组
  （注意字提示开关 objectName 被 ui_probe 场景按名查找，
  迁移时须保留 objectName 并复核场景），或按 ADR-101 的
  后续转入分发瘦身（Phase 4 后段）。
