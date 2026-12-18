# ADR-833: 下拉与数字框键盘收口（Enter 开弹窗/选定 + 翻页键）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-828–832 键盘收口的控件族补全。

## 盘点结论（实证）

真实 app 离屏探针（设置页）：

- 聚焦主题下拉（ComboBox）按 Enter：弹窗不开，只有
  Space 开；关闭态 PageDown/PageUp 选中纹丝不动
  （上下/Home/End 原生可用）。与 ADR-832 按钮族
  Enter 同族：最自然的激活键在下拉上无反应。
- 弹窗列表（ContextMenu）只有上下单步，PageUp/
  PageDown/Home/End 无人接；且选项 delegate 是
  Basic ItemDelegate、不在 ADR-832 按钮族基类内，
  Enter 选不中当前项（只有 Space）——Enter 开
  弹窗若不补选定，就是断头路。
- 聚焦打字历史上限（SpinBox，100..100000、步长
  1000）按 PageUp/PageDown：值纹丝不动，只有
  上下单步；大范围数字框键盘只能逐格按或打字。

## 决策

改动只在 RinUI `ComboBox.qml` / `ContextMenu.qml` /
`SpinBox.qml`（LOCAL_MODIFICATIONS 修改 40），应用侧
零接线，文字一字不删：

- **ComboBox Enter 开弹窗**：Return/Enter ->
  `menu.open()`，与下拉钮 onClicked 同路。只认无
  修饰（小键盘 Enter 除外），Ctrl/Alt+Enter 不吞
  留上层；可编辑时 Enter 是提交编辑文本的原生
  语义，不接管；弹窗已开时 Enter 是选定，不接管；
  长按不连发；禁用态吞键不开。
- **ComboBox 关闭态翻页**：PageDown/PageUp 跳十项、
  两端钳制不回绕（ADR-829 列表翻页同口径）；未选
  （currentIndex -1）时 PageDown 落首项、PageUp 不动。
- **弹窗列表翻页/首末**：delegate 接 PageUp/
  PageDown（按一屏项数跳）/Home/End，钳制不回绕，
  `positionViewAtIndex(Contain)` 立即滚入视口，
  播报走既有 onCurrentIndexChanged；Enter 发
  `clicked()` 走与鼠标同一点选定。
- **SpinBox 翻页十步**：PageUp/PageDown = ±10×
  stepSize（Qt Widgets SpinBox 同口径），两端钳制，
  值变才发 valueModified，与滚轮/增减钮同路；只认
  无修饰；长按连发与上下键同口径；焦点在内层
  TextInput 时未接受的翻页键冒泡到本体。

## 验证

- 目标测试 tests/test_adr833_combo_spin_page_keys.py
  （三基类接线/修饰键/钳制/不接管语义静态锁）+
  ruff check/format 过。
- 探针改后：主题下拉 Enter 开弹窗、弹窗内
  Home/End/PageUp/PageDown 移项（列表 currentIndex
  2→0→2→0→2）、Enter 选定落值；关闭态 Home→0、
  PageDown→2（钳制）、PageUp→0、Ctrl+Enter 不开；
  SpinBox PageUp 2000→12000→22000、PageDown→12000、
  Alt+PageDown 不接、上下单步不回归、状态还原。
  截图 hidden_files/screenshots/adr833-after/，改前
  对照 adr833-before/。
- 全量分片与空基线比对见提交信息。
