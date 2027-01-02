# ADR-837: ComboBox 弹窗键盘收口二（Tab 移焦、Alt+Up、首字母跳转）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-833/835 弹窗键盘的补全。

## 盘点结论（实证）

离屏探针驱动真实 RinUI ComboBox（字符串数组与 ListModel
两种模型）逐键核查弹窗键盘：

- **Tab/Shift+Tab 在弹窗内被困**：弹窗不关、焦点不动，
  键盘用户只能 Esc/Enter/Space 先关弹窗再 Tab，多一步且
  与 ARIA combobox 惯例（Tab 关弹窗并移焦）不符。
- **Alt+Down 能开、Alt+Up 不能关**：ADR-835 补了开的
  一半，关的一半缺席，不对称。
- **首字母跳转弹窗内缺席**：关闭态按 C 原生跳到 Cherry，
  弹窗打开后按 C 高亮纹丝不动——同一控件两种行为，
  长列表（如字体/来源筛选）只能逐项走。
- 同期核查正常、不动：Esc 不选定关弹窗且焦点回
  ComboBox（原生）、Enter/Space 选定、方向/Home/End/
  翻页（ADR-833）、带修饰方向键不移高亮（ADR-835）、
  方向键两端不回绕（与原生 select 一致，不改）。

## 决策

只改 RinUI `ContextMenu` 基类单点（LOCAL_MODIFICATIONS
44），文字一字不删：

- **Tab/Shift+Tab**：选定当前高亮、关弹窗、焦点移到
  ComboBox 的下/上一个 Tab 站；ComboBox 上的
  `KeyNavigation.tab/backtab` 覆盖优先（
  `nextItemInFocusChain` 不尊重覆盖，探针实证）。移焦
  挂 `onClosed`——close() 的焦点恢复在退出动画后落地，
  同步/callLater 移焦都会被覆盖。
- **Alt+Up**：选定并关弹窗、焦点回 ComboBox（写在
  `onUpPressed` 特定处理器内；通用 `onPressed` 永远等
  不到，特定处理器先行且默认吞键）。
- **首字母/前缀跳转**：800ms 内连输拼前缀、同字连按
  轮换同首字选项、从当前项下一项起环绕、大小写不敏
  感、中文按字面；只移高亮不选定，焦点跟到新当前项
  （否则随后 Enter 点中旧 delegate），播报走既有
  `onCurrentIndexChanged`。选项文字按模型形态取（字符
  串数组直取、ListModel 经 `get(i)[textRole]`、对象数
  组取 `[textRole]`），与 delegate `optionText` 同源。
  空格仍是选定不进缓冲；Ctrl/Alt/Meta 组合不接管
  （ADR-835 口径），Shift 只为大写/符号放行。

## 验证

- 离屏探针 24 项全过（须 `QML_DISABLE_DISK_CACHE=1`）：
  Tab 选定+关弹窗+焦点落 KeyNavigation 目标、Shift+Tab
  选定+关弹窗+焦点移上一站、Alt+Up 选定+关+焦点回
  ComboBox、Esc 不选定不回归、首字母跳转后 Enter 选定
  跳转项、ListModel 前缀 al 跳 Alpine、同字连按轮换、
  Ctrl+C/Alt+Down 弹窗内不误触、Home/End/Up/Space
  不回归。
- `tests/test_adr837_combo_popup_keyboard.py` 静态契约。
- 截图：hidden_files/screenshots/adr837-before/ 与
  adr837-after/（界面无视觉变化，链序为证）。
