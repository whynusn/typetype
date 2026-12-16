# ADR-794: 输入控件无障碍名收口（Accessible.name 取可见标签）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-789–793 键盘/无障碍线同类残差
> （CI 三轮推送前的本地修复）。

## 背景（实证）

ADR-793 收口图标按钮后盘点输入控件：src 共 96 个
（TextField 30 / SpinBox 25 / ComboBox 15 / Switch 11 /
TextArea 6 / CheckBox 5 / ProgressBar 4），此前只有
ADR-450 的 6 个开关与 4 个带 text 的 CheckBox 有读屏名。
离屏探针（`QAccessible.setActive(True)` 后查
`QAccessibleInterface.text(Name/Description/Value)`）实证：

- **TextField/TextArea**：Name 为空，placeholder 只进
  Description，Value 是内容本身——标签在相邻 Text /
  SettingCard title 里，读屏够不着。
- **SpinBox**：Name 与 Value 全空，只报「微调框」。
- **ComboBox**：Name 只有当前选项值（如「暗色」），
  没有字段标签，分不清改的是什么。
- **ProgressBar**：Name 为空。
- **RinUI 内部钮**：SpinBox 增减钮、TextField 清除钮
  纯图标无名（ADR-793 同款漏网，在 RinUI 侧）。

## 决策

- **87 处补 `Accessible.name`**，名称取界面上已有的
  可见标签（相邻 Text、SettingCard title、placeholder、
  弹窗标题），不新增可见文字（R2 不破）：
  - 同名重复处带前缀区分：CharStatsSyncSection 多张卡的
    「起止日期 / 榜单字数 / 最低次数」带卡标题前缀，
    起止对按「至」前后分开始/结束。
  - 多实例带所属对象：订阅行开关「启用订阅 %1」、
    薄弱字卡进度「%1 错误率」、搜索框「搜索%1」
    （文章/词库）、键盘设备勾选框取设备名。
  - 两个 text 同为「开启」的 CheckBox（自动推进 /
    分片设置）覆盖为所属功能名，读屏下可区分。
  - 打字区上下栏命名「上栏跟打文本 / 下栏打字输入」。
- **唯一例外**：ScoreTextSection 锁定开启的 disabled
  开关沿 ADR-450 既定决定不命名（Tab 跳过）。
- **RinUI**（LOCAL_MODIFICATIONS 修改 14）：SpinBox
  增减钮「增加 / 减少」、TextField 清除钮「清除」。
- BusyIndicator（31 处，多在按钮旁与文字并列）不在
  本轮：逐个命名会与相邻文字重复播报，留待单独评估。

## 后果

- 读屏 Tab 到任一输入控件即报字段名；鼠标路径、布局、
  文案零变化。
- 契约测试 `test_adr794_input_accessible_name.py` 锁死
  盘点结论（96 个控件、95 个有名、1 个既定例外、动态名
  与 RinUI 内部钮）；探针实证改前 Name 为空、改后同形态
  Name 为标签、增减/清除钮有名。
- 无界面变化（仅读屏名），无截图。
