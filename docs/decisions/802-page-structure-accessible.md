# ADR-802: 页面结构无障碍收口（标题层级 + 当前页 + 装饰图）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793–801 无障碍线同类残差（控件名/状态已收，
> 页面结构层——标题、当前页、装饰图——未收）。

## 背景（实证）

- 离屏探针（QApplication + QAccessible 激活）：`Subtitle` /
  `Title` 字级标题全是 `Role.StaticText`——设置页 11 处区块
  标题（SettingSectionHeader）、5 个 FluentPage 页面大标题
  在读屏下与正文无区别，不能按标题跳转定位。
- 导航当前页只有视觉高亮（底色 + 指示条）：`NavigationItem`
  按钮与 `NavigationSubItem` 无 selectable/selected，读屏
  Tab 到导航不知道自己在哪一页。
- 两处 logo `Image`（ToolLine、本地打字统计头）是无名
  `Role.Client` 节点，读屏浏览白停一站。
- 对照已覆盖面：Switch/CheckBox/PillButton 的 checked 状态
  Qt 已给（探针实证），不在本轮；`Accessible.expanded` 在
  本 Qt 版本 QML 不存在（探针报 non-existent property），
  导航展开态继续靠展开/收起按钮名，不硬凑。

## 决策

- **Subtitle 字级默认 Heading**：RinUI `Text` 的 role 按
  typography 分流——`Subtitle` 给 `Accessible.Heading`，
  其余 `StaticText`。依据是盘点：Subtitle 在 src 只作标题
  用（SettingSectionHeader、InstantSourcePanel 标题、本地
  打字统计）+ RinUI ErrorPage；Dialog 标题同字级但已
  ignored 覆盖，不进树。`Title`/`Display` 不自动升——
  统计数字与薄弱字卡大字也是这两级，升了报假标题。
- **页面大标题显式 Heading**：FluentPage 头部 Text 显式
  `Accessible.role: Accessible.Heading`，5 个页面
  （载文/导入文本/薄弱字/个人中心/设置）名即页面名。
- **当前页选中态**：NavigationItem 按钮与
  NavigationSubItem 给 `selectable: true` +
  `selected: highlighted`，与视觉高亮同口径（子页命中时
  父项 highlighted，读屏与视觉一致）。
- **logo 装饰忽略**：两处 logo `Accessible.ignored: true`，
  无相邻品牌文字承载信息，不留无名节点。

## 后果

- 读屏可按标题逐区块跳转、先听到页面名再进内容；导航能
  报「已选中」当前页；浏览不再停在无名 logo 上。鼠标路径、
  布局、可见文案零变化；RinUI 改动记 LOCAL_MODIFICATIONS 18。
- 契约测试 `test_adr802_page_structure_accessible.py` 4 则
  锁死字级分流（Subtitle 用法盘点、Title 不自动升）、
  FluentPage Heading、导航 selected 同口径、logo 忽略与
  src Image 盘点；离屏探针复核 Heading/StaticText 分流、
  Dialog 标题 ignored 不受影响、页面标题 Heading。
- 无界面变化（仅读屏树），无截图。
