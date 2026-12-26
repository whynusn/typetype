# ADR-804: 自定义可聚焦项无障碍收口（静默 Tab 站）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793–803 无障碍线同类残差
> （控件/列表/图表/页面结构已收，自定义 Tab 站未收）。

## 背景（实证）

- 盘点 src 全部 `activeFocusOnTab` 自定义项：6 个列表 +
  历史表 ADR-797 已命名并移行播报，剩下三处获焦静默，
  离屏 + QAccessible 探针逐一实证：
  - **TextInfoCard**（文本信息卡）：Tab 站 + Enter/Space
    翻展开/折叠，读屏接口是无名 `Border`，标题/字数靠
    内层 StaticText 散读，展开态只在 chevron 图标里；
  - **预览 Flickable**：内容溢出时进 Tab 链（ADR-791
    键盘可滚），无读屏接口，获焦不知道自己在哪；
  - **上栏高度拖动柄**（TypingMainLayout 的 MouseArea）：
    Tab 站 + 上/下键调高（ADR-452），无读屏接口，获焦
    静默、当前高度无从得知、调完也没有反馈。
- Dialog 焦点（打开落 Dialog 本体、关闭回 invoker）、
  文本框右键菜单（编辑快捷键可替代）、历史行右键复制
  （键盘 Ctrl+C 共用口径）探针/代码核对均已覆盖，
  不在本轮。

## 决策

- **TextInfoCard**：`Accessible.Button` + 名取标题 +
  description 报「N字，已展开/已折叠」+ checkable/checked
  跟展开态（`Accessible.expanded` 本 Qt 版本不存在，
  ADR-802 实证，checked 是可用状态位）。无内容时翻不动，
  不报 checkable、checked 不残留、description 只报字数，
  不向读屏许诺假动作。内层标题/字数 StaticText 保留
  （散读路径不变）。
- **预览 Flickable**：`Accessible.Pane` +「文本预览」；
  正文仍由内层 Text 的 StaticText 承载，不重复报。
  只在真溢出时进 Tab 链的既有口径不变。
- **上栏拖动柄**：`Accessible.Splitter` +「上栏高度」+
  description 报当前高度——`upperPaneHeightDescription()`
  单一事实源，行高已知报「约 N 行」（与键盘步长同口径），
  未知报像素，高度被毒化（非有限数）报空不报假数。
  上/下键收进 `_adjustByKeyboard` 共用入口，高度真变
  才 `Accessible.announce` Polite 播报新高度（无 value
  接口，description 变化读屏不会自己念）；钳制到界、
  高度没变时不播，免长按刷屏。鼠标拖动不播（视觉反馈
  已足够，与列表鼠标不播同口径）。
- 界面零视觉变化：不新增可见文字（R2），只补读屏面。

## 后果

- 键盘 + 读屏用户 Tab 到三处都能听清「这是什么、当前
  状态如何、调完变成多少」。
- 契约测试 `test_adr804_custom_focusable_accessible.py`
  4 则：src 每个 `activeFocusOnTab` 所在文件必须有
  `Accessible.name`（文件级盘点锁死，新增静默 Tab 站
  即红）+ 三处角色/名/状态/播报口径逐项断言。
- 离屏探针实证改后接口：卡片 Button「示例文本 /
  1234字，已折叠」→ Enter 后 checked +「已展开」，
  无内容 checkable 关；预览 Pane「文本预览」；
  拖动柄 Splitter「上栏高度 / 约 4 行」，描述函数
  行数/像素两口径正确。
