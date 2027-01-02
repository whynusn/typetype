# ADR-811: 非文字对比度收口（WCAG 1.4.11 下限 3:1）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-809 文字对比度、ADR-810 点按目标
> 之后的无障碍残差（非文字信息未逐项验过）。

## 背景（实证）

按 WCAG 相对亮度公式逐项算必需非文字信息（浅底
#f3f3f3 / 深底 #202020 为最差底，下限 3:1）：

- **ComboBox 底边 1.45 / 1.01**：走
  `controlBottomBorderColor`（浅 alpha 0.16、深
  alpha 0.03），边界几乎不可见；src 15 处 ComboBox
  全受影响，聚焦时底边也无状态变化。同族
  TextField/TextArea/SpinBox 早已走
  `textControlBorderColor`（浅 3.30 / 深 5.68）——
  ComboBox 是输入族里唯一的异类。
- 其余必需项已达标：CheckBox/RadioButton/Switch
  未选边框 `controlBorderStrongColor`（5.70 / 6.76）、
  Slider 轨道与 ScrollBar 滑块 `controlStrongColor`
  （3.25 / 5.13）、焦点环 `focusBorderOuter` 2px
  （浅 alpha 0.8956 / 深纯白）、选中指示条与图表
  系列 primary/systemCritical（ADR-809 后 ≥3）、
  图标 `textSecondaryColor`（5.70 / 6.76）、条目行
  选中左指示条与焦点描边 primary。

## 决策

- ComboBox 底边与输入族对齐
  `textControlBorderColor`；聚焦时同族走 primary +
  高 2（不可编辑时 root 获焦走新指示；可编辑时
  内层 frameless TextField 的聚焦指示同为 primary
  高 2，两条路径都覆盖）。不新增文字，布局层级
  不变（R2）。

例外（不改，理由留档）：

- Button 边框/底边（1.14 / 1.45）：Fluent 深度
  装饰，按钮由文字/图标标签标识，边界非必需
  信息；强行提到 3:1 会让每个按钮多一条深色
  描边、破坏既有层级（R3 三重收益不成立）。
- 卡片边框、分隔线、图表网格线：纯装饰，信息由
  内容与轴标签承载。
- 禁用态：WCAG 1.4.11 非活动组件例外。

RinUI 改动记 LOCAL_MODIFICATIONS 修改 24。

## 后果

- 输入族四件套边界口径统一，ComboBox 在浅/深
  主题下都一眼可辨为可交互输入控件，聚焦态与
  TextField 一致。
- 契约测试 `test_adr811_non_text_contrast.py`
  5 则：输入族/强边框/轨道/焦点环/primary 指示
  逐对算对比度 + ComboBox 接线断言（旧令牌回归
  会被抓）。
- 截图 `hidden_files/screenshots/adr811/`：离屏
  渲染的 OpacityMask 层不画控件背景（与对话框
  透明同类已知现象），底边在截图里不可见，
  改前改后图一致；验收以对比度计算 + 契约
  测试为准，不以截图为准。
