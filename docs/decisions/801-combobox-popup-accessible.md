# ADR-801: ComboBox 下拉选项无障碍收口

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793–800 无障碍线同类残差（输入控件名
> ADR-794 只收了 ComboBox 本体标签，下拉选项与当前值未收）。

## 背景（实证）

- 离屏探针（QApplication + QAccessible 激活）加载 RinUI
  `ComboBox`：本体 `Role.ComboBox` 名为调用方标签（如「排序
  方式」），description 空，QQC ComboBox 无 value 接口——
  读屏只报标签，不知道当前选了什么。src 共 15 个 ComboBox
  全中（主题模式、排序方式、来源筛选等）。
- 打开下拉：`ContextMenu` 的 `ItemDelegate` 本体
  Accessible.name 为空，内层可见 Text 又被 ADR-798 显式
  ignored（当时假设名字由控件本体承载，此处不成立）——
  选项读屏全静默，方向键移项无任何播报。列表本体无名，
  弹窗 `Role.Dialog` 名为空。
- 内层 contentItem `TextField` 是无名 `EditableText` 节点
  留在无障碍树；可编辑时焦点落在这里，同样无名。
- 对照已覆盖面：Dialog 本体 Qt 已给 Role.Dialog + 标题名，
  ProgressBar/SpinBox 有 value 接口，MenuItem 有名——本轮
  只收 ComboBox 这一处真残差。

## 决策

- **本体当前值走 description**：RinUI `ComboBox` 默认
  `Accessible.description: displayText`，一处收口 15 个实例；
  未选时 displayText 为空，不报假值。
- **选项文字单一事实源**：delegate 抽 `optionText` 属性
  （原 `model[contextMenu.parent.textRole]` 表达式原样搬入，
  null/undefined 归空、其余 String 化），可见 Text 与
  `Accessible.name` 同源；`selectable: true`、
  `selected: highlighted` 跟当前项指示器同口径。内层 Text
  保持 ignored，不重复播报。
- **打开与移项播报**（ADR-797 同款）：`onOpened` 播当前项，
  列表 `onCurrentIndexChanged` 在弹窗可见时播新项；鼠标
  悬停不改 currentIndex，不误播；未打开时模型重建改
  currentIndex 不播。播报挂 ListView 的 Accessible。
- **列表名取本体标签**：Popup 不是 Item，Accessible 附加
  属性挂上去刷警告（探针实证），故 `ContextMenu` 新增普通
  属性 `accessibleName`，ComboBox 传 `root.Accessible.name`，
  落到 contentItem 列表名。
- **内层 TextField 去无名节点**：名取本体标签，不可编辑时
  `ignored`（值已由本体 description 承载），可编辑时可读。

## 后果

- 读屏浏览到任一 ComboBox 能听到「标签 + 当前值」，打开
  下拉先听到当前项，方向键逐项播报，选中态可查。鼠标
  路径、布局、可见文案零变化；RinUI 改动记
  LOCAL_MODIFICATIONS 17。
- 契约测试 `test_adr801_combobox_popup_accessible.py` 4 则
  锁死 description 收口、optionText 同源、播报守卫与内层
  输入框口径；离屏探针复核字符串模型 / textRole 模型 /
  可编辑三形态（当前值、选项名、selected、列表名、ignored
  全对，无 Accessible 附加属性警告）。
- 无界面变化（仅读屏树），无截图。
