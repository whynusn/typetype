# ADR-798: 静态文字无障碍收口（RinUI Text 默认 StaticText）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793/794/795/796/797 无障碍线同类残差
> （图标钮/输入控件/加载转圈/通知/列表行之后，静态文字
> 本身是最大的一块静默面）。

## 背景（实证）

离屏探针（`QAccessible.setActive(True)` 后遍历无障碍树）
实证：

- RinUI `Text`（`RinUI/components/Text/Text.qml`，基于
  QtQuick `Text`）**无无障碍接口**；QQC `Label` 自带
  `StaticText` 角色，`Text` 没有。src 共 399 处 `Text`
  全是它：弹窗正文、设置说明、成绩数字、卡片标题读屏
  全静默。例如删除确认弹窗标题由 Dialog 角色名承载，
  但「确定要删除文章吗？此操作不可撤销。」不在树里——
  不可逆确认的后果读屏听不到。
- 直接给 `Text` 默认 `StaticText` 后探针复核重复面：
  按钮/复选框/开关/菜单项/导航项的内层标签与控件本体
  名字重复，`Icon` 的字体图标字形（私有区字符、`\x00`）
  也会进树，InfoBar 标题/正文与 ADR-796 的
  `AlertMessage` 全名重复，Dialog 标题与 Dialog 角色名
  重复。
- `visible: false` 的 `Text` 给了角色后仍留在无障碍树
  （探针实证），须靠 `Accessible.ignored` 排除；父级
  隐藏则由 Qt 树自动排除。空文本同理须排除。

## 决策

- **RinUI `Text` 默认可读**：`Accessible.role:
  Accessible.StaticText` + `Accessible.name: text`
  （全文名，elide 截断不影响读屏）+
  `Accessible.ignored: text.length === 0 || !visible`。
  一处收口 src 399 处静态文字，不逐处补名（DX：新写
  `Text` 自动可读；AX：与 QQC `Label` 语义对齐）。
- **控件内层标签显式忽略**（37 处，24 个 RinUI 文件）：
  Button/ToolButton/CheckBox/RadioButton/Switch/
  ColorPicker/DropDownColorPicker/ContextMenu/MenuItem/
  NavigationItem/NavigationSubItem/SegmentedItem/
  SelectorBarItem/ListViewDelegate/Calendar 系/
  DatePicker/TimePicker/PickerView 的内层 `Text` 名字已
  由控件本体承载；`Icon` 字形、`Avatar` 首字母装饰、
  InfoBar/Toast 标题正文（`AlertMessage` 已承载全名）、
  Dialog 标题（Dialog 角色名已承载）同款
  `Accessible.ignored: true` 覆盖默认。
- **独立内容保留可读**：SettingCard/SettingItem/
  SettingExpander/Expander 的标题与说明、Flyout 正文、
  ErrorPage、InfoBadge 计数、NavigationBar 标题、
  TableView 单元格文字——这些没有控件本体代言，静态
  文字就是信息本身。
- src 侧行内 `Text`（列表行、历史表格单元格）保留：
  行名是摘要，单元格静态文字是可浏览的明细，不算纯
  重复。既有 3 处 `Accessible.ignored: true`
  （BusyIndicator）不受影响，实例赋值覆盖组件默认。

## 后果

- 读屏浏览任一页面能读到弹窗正文、设置说明、成绩
  数字、卡片标题；按钮/导航/开关只报一次名字，图标
  字形不进树；空文本与自隐藏文字不进树。鼠标路径、
  布局、可见文案零变化。
- 契约测试 `test_adr798_static_text_accessible.py`
  锁死 Text 默认三件套、37 处内层忽略清单、保留清单
  不被误忽略；离屏探针复核删除确认弹窗树（Dialog 名
  + 正文 StaticText + 按钮无重复）、SettingCard 标题/
  说明、InfoBadge 计数、空/隐藏排除。
- RinUI 本地修改记 `LOCAL_MODIFICATIONS.md` 修改 16。
- 无界面变化（仅读屏树），无截图。
