# ADR-799: 图表 / 分段组 / 打字进度无障碍收口

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793–798 无障碍线同类残差（图标钮/输入
> 控件/加载转圈/通知/列表行/静态文字之后，纯视觉指示面
> 还剩三块：趋势图、分段选择组、打字进度条）。

## 背景（实证）

离屏探针（`QAccessible.setActive(True)` 后查接口）实证：

- **趋势图柱值静默**：裸 `ChartView` 无无障碍接口。
  个人中心趋势图的横轴日期标签已由 ADR-798 变成可读
  静态文字，但 49 个指标的柱值本身读屏够不着——切了
  指标也听不到图变成了什么。
- **分段组无组名**：RinUI `Segmented` 是 `PageTabList`、
  子项 `PageTab` 带名与选中态（探针实证 checked 位
  正常），但组名为空。src 共 8 组（趋势图五组指标条 +
  趋势范围 + 指标分组、载文中心文本来源），读屏只听见
  一串无上下文的 tab，分不清哪组在选什么。
- **打字进度静默**：`TypingProgressBar` 是自绘
  `Rectangle`，无无障碍接口。RinUI `ProgressBar` 的
  4 处实例（更新下载/分段恢复/薄弱字错误率/上传）已在
  ADR-795 命名，唯独打字页这条自绘的漏了。
- 同轮盘点确认已覆盖、不动：Switch/CheckBox/
  RadioButton/Hyperlink/ComboBox/ToggleButton/
  PillButton/DropDownButton 的角色、名、选中态由 QQC
  基类承载；Slider/SpinBox/ProgressRing/Expander/
  SettingExpander/SelectorBar 在 src 无实例（SpinBox
  实例已由 ADR-794 命名），不为未用组件预埋。

## 决策

- **趋势图给 Graphic 角色 + 名 + 数据摘要**：
  `Accessible.name: "打字趋势图"`，description 是
  `accessibleSummary`——「%1，共 %2 个周期，最高 %3，
  最近 %4」，指标名取当前组条选中项的文字（与可见
  选中态同源，不另维护一份 49 项名表），数值取
  `chartValues`（与柱子同源），精度与纵轴刻度同款
  （`axisLabelFormat` 的 %d/%.1f/%.2f）。无数据时
  摘要就是空态占位的「暂无趋势数据」，不报假数。
  不逐柱建节点：49 指标 × 周期数全量进树只会淹没
  浏览，摘要给的是图的一句话结论。
- **8 组 Segmented 补组名**：总量指标 / 速率指标 /
  平均指标 / 峰值指标 / 平均峰值指标 / 趋势范围 /
  指标分组 / 文本来源。组名说明这组在选什么，子项
  名与选中态不变，不重复播报。
- **打字进度条给 ProgressBar 角色 + 名**：百分比走
  description（QML 侧无 value 接口可设，探针确认
  角色+名+description 三件套成立），钳制 [0,1]、
  NaN 兜底 0%。不 `announce`：逐字变化主动播报
  会刷屏（ADR-795 同款判断），浏览到此处读当前值。

## 后果

- 读屏浏览个人中心能听到趋势图当前指标与最高/最近
  值，切指标、切范围后摘要随绑定更新；分段选择先报
  组名再报 tab；打字页进度可读当前百分比。鼠标路径、
  布局、可见文案零变化。
- 契约测试
  `test_adr799_chart_segmented_progress_accessible.py`
  锁死三件套、8 组组名与 Segmented 个数对齐、摘要
  同源口径；离屏探针复核真实组件（字数摘要「字数，
  共 3 个周期，最高 300，最近 200」、切速度后
  「速度，…最高 80.5，最近 65.3」、空数据、进度
  43%/钳制 100%/NaN 0%）。
- 无界面变化（仅读屏树），无截图。
