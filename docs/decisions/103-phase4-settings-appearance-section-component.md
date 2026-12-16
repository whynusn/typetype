# ADR-103: Phase 4 设置页外观子系统组件化——抽成 AppearanceSection，页面只留实例（Phase 4-part32）

<!-- 状态: accepted | 决策日期: 2026-10-30 | 最后验证: 2026-10-30 -->

## 背景

Phase 4-part31（ADR-102）收尾时设置页已齐整四个区块组件
（WenlaiSection / AiSection / KeyboardDevicesSection /
UpdateSection），但页面仍内联三组卡片：外观（主题/字体）、
网络、字提示。ADR-102 的「后续」点名收尾其中可独立成区块的
一组。本轮抽外观：它是三组中状态最自洽的一组——主题卡片
只依赖 Theme 单例，阅读字体卡片只依赖字体模型、选中索引与
字体三路信号及字体管理对话框，且此前全仓 grep 已证实
readerFontModel / _selectedFontIndex / fontManagerDialog /
themeComboBox 除 SettingsPage 本身与 part31 测试的组件隔离
断言外无任何外部引用（页面 API 不变的前提成立）。

该子系统没有 UpdateSection 式的 ambient 属性陷阱：原页面
两卡片均不依赖 FluentPage 附加属性，字体 Connections 本就
挂在 SettingCard 内（Item 作用域），整体平移后解析不变。
唯一时序点是字体加载：原页面 Component.onCompleted 同时
调 loadZitiSchemes() 与 loadFonts()；抽取后页面 onCompleted
只剩 loadZitiSchemes()，loadFonts() 改由组件自身
Component.onCompleted 触发（settings 目录内
KeyboardDevicesSection / WenlaiSection 已有同款前例）。
QML 完成通知自下而上，组件完成先于页面完成，两路加载
均为页面创建时一次性触发，时序等价、无用户可感知的
顺序依赖（字体信号落地只写组件自有模型）。

## 决策

- 新增 `src/qml/settings/AppearanceSection.qml`（qmldir 注册
  `module settings`，根为 ColumnLayout，与 UpdateSection
  约定一致：标题行在组件内，桥接经上下文 appBridge 直引，
  不另设 bridge 属性），行为逐字保留：
  - 外观标题行 + 主题模式卡片（亮色 / 暗色 / 跟随系统三档，
    currentIndex 按 Theme.getTheme() 映射，切换时等值守卫
    后调 Theme.setTheme()）整体迁入；
  - 阅读字体卡片整体迁入：当前字体标签按选中索引取模型
    label（否则「未选择」）、「管理」按钮打开对话框、
    卡片内 Connections 三路字体信号（onFontsLoaded：清模型
    后逐条追加、内置字体缀「 (内置)」、按 readerFontPath
    定位选中索引、无当前路径且模型非空时默认选中首项并
    回写 setReaderFontPath；onFontAdded / onFontRemoved
    空实现注释逐字保留：FontAdapter 成功时已触发
    loadFonts()）；
  - 字体模型 readerFontModel、选中索引 _selectedFontIndex
    与 FontManagerDialog 实例及 onFontSelected 接线
    （回写索引并调 setReaderFontPath）整体迁入组件；
  - 组件不直引页面其他区块的状态与控件（字提示模型、
    网络卡片、晴发文 / AI / 键盘 / 更新区块均不在组件内）。
- 页面改动只做机械替换：删字体模型、选中索引、外观标题行
  与两卡片及对话框实例，增 AppearanceSection 实例
  （`Layout.fillWidth: true`）；页头注释同步为五区块已拆；
  字提示模型、字提示 Connections 与网络卡片不动；页面
  API 不变（外观状态本就只在区块内消费，无外部引用）。
- FontManagerDialog 文件头注释同步一词：字体模型持有方
  由 SettingsPage 改为外观区块组件（单一事实源不变，
  选中仍经 fontSelected 信号回写）。
- 既有测试同步：新增 `tests/test_qml_settings_appearance_section.py`
  （4 测）：组件与 qmldir 注册、外观状态与两卡片及字体
  加载动作、字体信号三路处理与组件无页面其他区块直引、
  页面只做实例化且无外观状态与字体信号残留、页面
  onCompleted 只剩字提示加载、字提示接线与网络 / 字提示
  卡片仍在页面（误删防护）。

## 不做

- 不动网络（打字历史 / 开源文库开关）与字提示（方案卡片
  与字提示 Connections）两组内联卡片；
- 不改主题切换、字体加载 / 选择 / 增删的后端行为与文案、
  守卫、可见性条件；
- 不碰载文中心、跟打页与 WenlaiSection / AiSection /
  KeyboardDevicesSection / UpdateSection 四个既有区块组件。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，73 个目标（72 → 73，
  随 part32 +1），加载失败 0、绑定环 0、警告 0
  （AppearanceSection 与 SettingsPage 均加载成功且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_settings_appearance_section.py 4 测通过；与
  tests/test_qml_settings_update_section.py 及 tests/test_qml_pages.py
  合跑 18 项均通过；ruff 新测试文件 check 与 format check
  均通过。
- 全量 pytest：26 failed、1745 passed、4 skipped、3 errors（合计
  1778 测，较 part31 合计 1774 测 +4，即本轮新增 4 测）；
  失败 / 错误节点集 29 个，逐项比对 `fail_after.txt` 基线（34 个）后：
  无新增失败节点——29 个全部为基线已有节点（更新检查 httpx、
  内置源容器装配、规则解释器、ui_probe 真机 / 场景既有环境性
  失败；其中 test_every_scenario_passes 本轮由 ERROR 转为
  FAILED，节点本身基线已有，非新增）；另有 5 个基线节点本轮
  通过（含冒烟警告测试）。细节见
  hidden_files/full_run_phase4_part32.txt。
- 页面行数 346 → 239 行（删外观整块约 114 行、增组件实例与
  注释约 7 行，净 -107）；组件本身 136 行（含文件头约定注释）。

## 后续

- 设置页五区块组件模式齐整；页面剩余内联只有网络与字提示
  两组卡片，下一轮按同一模式评估网络区块（打字历史 +
  开源文库开关）或字提示区块的独立成组，或按 ADR-101 的
  后续转入分发瘦身（Phase 4 后段）。
