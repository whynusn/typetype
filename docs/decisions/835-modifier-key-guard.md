# ADR-835: 修饰键组合不误触改值/激活控件（基类单点）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-828–834 键盘收口的修饰键补全。

## 盘点结论（实证）

QQC 原生控件处理改值/激活键时无视修饰键，离屏探针
逐项实证（设置页/载文页真实控件）：

- ComboBox：Ctrl+Down、Shift+Down、Alt+Up、Ctrl+Home、
  Alt+End 全部直接改选中（文字大小下拉 Ctrl+Down
  100% 变 125% 并落盘）；Alt+Down 不开弹窗、静默改
  选中一项。
- SpinBox：Alt/Ctrl/Shift/Meta+Up 全部步进改值。
- Switch（AbstractButton 族）：Ctrl+Space、Alt+Space
  照样翻转——组合键本应留给输入法/系统/上层快捷键。
- Segmented：Ctrl+Right、Alt+Right 直接切页；
  ADR-792 的 Home/End 处理器也不查修饰，Ctrl+Home
  直达首项。
- ContextMenu 弹窗列表：Ctrl+Down 照样移高亮，与
  ADR-833 翻页键只认无修饰不一致。

与 ADR-832（Enter 只认无修饰）、ADR-833（翻页键只认
无修饰）同族缺口：此前补的键查了修饰，原生键没查。

## 决策

改值/激活键只认无修饰（小键盘 KeypadModifier 除外），
带修饰吞键不改状态，全部收口 RinUI 基类单点，文字
一字不删：

- **按钮族**（Button/Switch/CheckBox/RadioButton，
  LOCAL_MODIFICATIONS 42）：通用 `Keys.onPressed` 守卫
  Space——带修饰 `accepted = true` 吞键，无修饰不设
  accepted，原生按压/释放激活不变（ToolButton/
  PillButton/ToggleButton/RoundButton 根为 Button 自动
  继承）。
- **ComboBox**：`_pageKey` 前置守卫——Up/Down/Home/
  End 带修饰吞键；例外 Alt+Down 开弹窗（ARIA
  combobox 惯例，与 Enter/Space 开弹窗同路
  `menu.open()`，长按不连发）。可编辑时内层输入框
  先接受的 Ctrl+Home/End 等文本导航不冒泡到本体，
  不受影响。
- **SpinBox**：`_pageStep` 前置守卫 Up/Down 带修饰
  吞键；内层输入框 Ctrl+Left/Right/Home/End 文本
  导航不碰。
- **SegmentedItem**：Left/Right/Home/End/Space 带
  修饰吞键，Home/End 原处理补修饰检查。
- **ContextMenu delegate**：Up/Down 特定键处理器补
  修饰检查，带修饰 return（特定键处理器默认吞键，
  吞而不移高亮）。

纯导航键不在本收口：列表/滚动面 Ctrl/Shift 与无修饰
同义是 ADR-829/830 既定口径（只移焦点/滚动、不改
持久状态），侧边导航同理（ADR-831 只排除 Alt/Meta）。
应用内无 Ctrl+方向键/Space 的 Shortcut 占用，吞键
不挡既有快捷键。

## 验证

- 目标测试 tests/test_adr835_modifier_key_guard.py
  （五处基类守卫静态锁）+ ruff check/format 过。
- 探针改前：上述组合逐项改值/切页/翻转（见盘点）。
  改后 27 项全过：各组合不改状态、Alt+Down 开弹窗
  且选中不变、弹窗 Ctrl+Down 高亮不动而 plain Down
  下移（高亮看弹窗 ListView.currentIndex，ComboBox
  highlightedIndex 与自定义弹窗不同步，探针指标
  已修正）、无修饰 Space/方向键/Home/End 全部不
  回归。截图 hidden_files/screenshots/adr835-after/，
  改前对照 adr835-before/。探针须带
  QML_DISABLE_DISK_CACHE=1（ADR-834 同款）。
- 全量分片与空基线比对见提交信息。
