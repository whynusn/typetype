# ADR-105: Phase 4 设置页字提示子系统组件化——抽成 ZitiSection，页面只留实例（Phase 4-part34）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part33（ADR-104）收尾时设置页已齐整六个区块组件
（WenlaiSection / AiSection / KeyboardDevicesSection /
UpdateSection / AppearanceSection / NetworkSection），
但页面仍内联最后一组：字提示（方案卡片、方案模型与同步
函数、两路字提示信号处理与页面 onCompleted 的字提示加载）。
ADR-104 的「后续」点名按同一模式评估字提示区块的独立成组，
并提醒字提示开关 objectName 被 ui_probe 场景按名查找，迁移时
须保留 objectName 并复核场景。本轮即收尾这一组：它是设置页
最后一块内联，抽完后页面不再持有任何区块状态、模型与信号
处理，只做七区块编排。

该子系统状态自洽：方案模型、同步锁、同步函数与两路信号处理
只消费 appBridge 的字提示属性与槽（zitiEnabled /
zitiCurrentScheme / zitiLoadedCount / loadZitiSchemes /
loadZitiScheme / setZitiEnabled），此前全仓 grep 已证实
zitiSchemeModel / zitiEnabledSwitch / zitiSchemeCombo /
syncZitiSchemeModel / syncingZitiControls 除 SettingsPage 本身
与三份设置区块测试的页面残留守卫外无任何外部引用（TypingPage
只读 zitiEnabled / getZitiHint，不碰页面控件；ui_probe 设置场景
按 objectName 查找开关，组件内保留即不影响场景寻址）。

## 决策

- 新增 `src/qml/settings/ZitiSection.qml`（qmldir 注册
  `module settings`，根为 ColumnLayout，与 AppearanceSection /
  NetworkSection 约定一致：标题行在组件内，桥接经上下文
  appBridge 直引，不另设 bridge 属性），行为逐字保留：
  - 标题行改用共享 SettingSectionHeader（字级与上下间距
    16/8 与原页面标题行一致，其余六区块已同此约定）；
  - 字提示方案卡片整体迁入：启用开关（objectName
    `zitiEnabledSwitch` 逐字保留，初值取 zitiEnabled，同步锁
    守卫后调 setZitiEnabled，命名关键节点的注释逐字保留）、
    方案下拉（宽 180、模型 zitiSchemeModel、textRole 为 label，
    同步锁守卫后调 loadZitiScheme）、刷新按钮（调
    loadZitiSchemes）、描述（按 zitiLoadedCount /
    zitiCurrentScheme 拼接，否则为跟打页编码提示文案）；
  - 方案模型、同步锁与同步函数整体迁入：清模型后逐条追加
    （条数大于 0 时缀「 (N 字)」），按 zitiCurrentScheme 定位
    选中索引并经同步锁赋值（防下拉 onCurrentIndexChanged
    回写反馈）；
  - 两路信号处理整体迁入为组件内 Connections（target
    appBridge、enabled 守卫与原页面一致，属 KeyboardDevices /
    WenlaiSection 已确立的布局根直属 Connections 模式）：
    onZitiSchemesLoaded 调同步函数，onZitiStateChanged 以
    同步锁包裹重设开关 checked；
  - 字提示加载由组件 Component.onCompleted 触发（子组件先于
    页面完成，时序等价，均为页面创建时一次性加载，与
    AppearanceSection 的字体加载同理）。
  - 组件不直引页面其他区块的状态与控件（外观 / 网络 /
    晴发文 / AI / 键盘 / 更新区块均不在组件内）。
- 页面改动只做机械替换：删字提示模型、同步锁、同步函数、
  onCompleted、标题行与卡片及页面级 Connections，增
  ZitiSection 实例（`Layout.fillWidth: true`，保持原顺序：
  AiSection 之后、KeyboardDevicesSection 之前）；页头注释同步
  为七区块全部已拆、页面只做编排；页面 API 不变（字提示状态
  本就只在区块内消费，无外部控件引用）。
- 既有测试同步：新增 `tests/test_qml_settings_ziti_section.py`
  （4 测）：组件与 qmldir 注册、卡片与模型同步及 objectName
  保留、两路信号处理、页面只做实例化且无 onCompleted 与
  Connections；`tests/test_qml_pages.py` 的字提示测试改由组件面
  断言桥接引用（页面面由新测试覆盖）；part31–part33 三份区块
  测试的「字提示仍在页面」守卫随本轮过期，改为 ZitiSection
  实例化守卫并注明 part34 迁移。

## 不做

- 不改字提示启用、方案选择、刷新、描述拼接、同步锁语义与
  后端行为；
- 不改 ui_probe 设置场景（开关 objectName 保留，场景寻址不变）；
- 不碰载文中心、跟打页与六个既有区块组件。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，75 个目标（74 → 75，
  随 part34 +1），加载失败 0、绑定环 0、警告 0
  （ZitiSection 与 SettingsPage 均加载成功且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_settings_ziti_section.py 4 测通过；与
  tests/test_qml_settings_update_section.py、
  tests/test_qml_settings_appearance_section.py、
  tests/test_qml_settings_network_section.py 及
  tests/test_qml_pages.py 合跑 25 项均通过；ruff 新测试文件与
  四份同步测试文件 check 与 format check 均通过。
- 全量 pytest：26 failed、1752 passed、4 skipped、3 errors（合计
  1785 测，较 part33 合计 1781 测 +4，即本轮新增 4 测）；
  失败 / 错误节点集 29 个，与 part33 失败集逐项完全一致，
  无新增失败节点；节点口径比对 `fail_after.txt` 基线（34 个）
  后亦无新增节点，另有 5 个基线节点本轮通过（含冒烟警告测试；
  其中 test_every_scenario_passes 与 part33 相同由 ERROR 转为
  FAILED，节点本身基线已有，非新增）。细节见
  hidden_files/full_run_phase4_part34.txt。
- 页面行数 158 → 56 行（删字提示整块 109 行、增组件实例与
  注释 7 行，净 -102）；组件本身 124 行（含文件头约定注释）。
  设置页至此七区块全部组件化，页面只剩七个组件实例与页头注释。

## 后续

- 设置页组件化收尾：页面已无内联区块；下一轮按 ADR-101 的
  后续转入分发瘦身（Phase 4 后段），或按同一模式复核七区块
  之间尚存的重复接线（如各区块 Component.onCompleted 的
  一次性加载是否可收敛为统一编排——改动需以冒烟与场景为准，
  不得为收敛而改行为）。
