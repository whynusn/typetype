# ADR-832: 按钮族 Enter 激活收口（基类单点）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-831 导航 Enter 的全应用补全。

## 盘点结论（实证）

真实 app 离屏探针（设置页）：

- 聚焦 Switch 按 Enter：checked 不变；按 Space 才切换。
  聚焦 Button（「刷新」）按 Enter：down/pressed 均不置；
  Space 正常。QQC AbstractButton 原生只有 Space 激活，
  Enter——键盘用户最自然的激活键——全应用无反应。
- ADR-831 只给侧边导航单独补了 Enter，其余按钮/开关/
  复选框/单选钮仍是同款缺口；应用侧没有任何按钮实例
  自接 Return（自接的都是 ListView/卡片行）。
- 继承链实证：ToolButton/PillButton/ToggleButton/
  RoundButton 的根 `Button` 解析为 RinUI Button（同目录
  类型优先于 QtQuick.Controls.Basic），PillButton 经
  RoundButton 两层继承仍落 RinUI Button。收口点因此
  只有四个基类文件，派生按钮自动继承、不得各自再接
  （一次按键双触发）。

## 决策

改动只在 RinUI `Button.qml` / `Switch.qml` /
`CheckBox.qml` / `RadioButton.qml`（LOCAL_MODIFICATIONS
修改 39），应用侧零接线，文字一字不删：

- **Enter/Return 激活**：四基类各接
  `Keys.onReturnPressed` / `onEnterPressed` ->
  `_enterActivate(event)` -> `click()`，与鼠标点击同路
  （clicked/toggled/checkState 全发，checkable 与
  autoExclusive 语义不变）。
- **只认无修饰**：小键盘 Enter 带 KeypadModifier 一并
  认；Ctrl/Alt/Meta/Shift+Enter 不接、不吞，留给上层
  快捷键（与 ADR-829/830/831 修饰键口径同族，此处更
  严：激活是重动作，带修饰的 Enter 不是激活意图）。
- **长按不连发**：`isAutoRepeat` 且非 autoRepeat 时吞
  键不激活，与 Space 按住只触发一次同口径；autoRepeat
  按钮长按连发保留。
- **禁用态不激活**（吞键不漏到上层，避免弹窗默认按钮
  误触发）；Space 原生不变。
- **导航项重复分支退役**：ADR-831 在 NavigationItem
  自接的 Enter 分支删除，基类 click() 落到
  onClicked -> activateItem() 单点；方向键移焦分支
  保留。ADR-831 静态锁同步改断言新机制。

## 验证

- 目标测试 tests/test_adr832_enter_activation.py
  （四基类接线/修饰键/重复/派生不重复接/导航分支退役
  静态锁）+ ruff check/format 过。
- 探针改后：导航 Enter 切设置页（单次）；Switch Enter
  切换、小键盘 Enter 切回、Ctrl+Enter 不接、Space 不
  回归、状态还原；Button Enter clicked 恰 1 次、
  Alt+Enter 不接、Space 正常；CheckBox/RadioButton/
  ToggleButton 实例 Enter 均切换；导航 Down/Up 移焦
  不回归。截图 hidden_files/screenshots/adr832-after/，
  改前对照 adr832-before/。
- 全量分片与空基线比对见提交信息。
