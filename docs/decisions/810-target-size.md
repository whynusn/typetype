# ADR-810: 点按目标尺寸收口（WCAG 2.5.8 下限 24×24）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-809 对比度之后的无障碍残差
> （点按目标尺寸未逐个验过）。

## 背景（实证）

离屏探针实测 RinUI 控件 implicit/实际尺寸：Button、
CheckBox、RadioButton、PillButton、Slider、ComboBox、
TextField、SegmentedItem、ToolButton 全部 ≥32 高，
唯独四处低于 WCAG 2.5.8（AA）24×24 下限：

- **Switch 高 20**：`implicitHeight: 20`，设置页 12 处
  开关点按高只有轨道高；其余控件均 ≥32，它是唯一异类。
- **TextField 内置清除钮 26×22**。
- **SpinBox 增减钮实际 32×22**：`implicitHeight: 24`
  写着达标，但上下锚定 + margins 4/bottomMargin 6 把
  实际高压到 32−4−6=22——假达标，只看 implicit 会漏。
- **RepoEntriesPanel 搜索清除钮 22×22**（发现页同名钮
  是 ToolButton 默认 42×32，已达标）。

## 决策

只扩命中区、不改视觉（R2 不新增文字，布局层级不变）：

- Switch 命中高 20→32（与 Button/ComboBox 对齐），
  轨道仍 40×20 垂直居中，标签行居中；焦点环随之覆盖
  32 高，键盘焦点更易见。
- TextField 清除钮 26×22→26×26（框高 31 内）。
- SpinBox 增减钮边距 4/6→2/4，实际高 22→26。
- 搜索清除钮 22×22→28×28（搜索框高 32 内，图标不变）。

例外（不改，理由留档）：

- ScrollBar 箭头 15×15、滑块宽 6：滚动有滚轮/键盘/
  轨道点击等价路径（2.5.8 等价例外）；箭头扩到 24 会
  伸进内容区抢点击（透明时也占命中），得不偿失。
- ColorPicker 滑柄 18、Calendar 日期格：src 未使用，
  属 vendored 未用面；将来启用时按本 ADR 口径先扩。
- Hyperlink 行内链接：WCAG 行内例外，且其 Button 本体
  高 33。

RinUI 改动记 LOCAL_MODIFICATIONS 修改 23。

## 后果

- src 实际使用的交互目标全部 ≥24×24（等价/行内例外
  除外）；手抖/触控板用户点开关与清除钮不再差 2–4px。
- 契约测试 `test_adr810_target_size.py` 5 则：四处尺寸
  断言（SpinBox 按锚定实际高算）+ src 显式小尺寸盘点
  （装饰图例/BusyIndicator 除外，新写小交互钮会被抓）。
- 截图前后对照 `hidden_files/screenshots/adr810/`
  （before.png / after.png：轨道与标签位置不变）。
