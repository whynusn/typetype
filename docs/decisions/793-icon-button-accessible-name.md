# ADR-793: 图标按钮无障碍名收口（Accessible.name + 获焦提示）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-789–792 键盘线同类残差
> （CI 三轮推送前的本地修复）。

## 背景（实证）

ADR-792 后盘点图标按钮：src 13 个 `ToolButton` 全是纯图标
（发现弹窗清除钮是「✕」字形），无一有 `Accessible.name`。
离屏探针（`QAccessible.setActive(True)` 后查
`QAccessibleInterface.text(Name)`）实证：

- **读屏名为空**：text 为空时 Qt 不给 Accessible 名
  （accName=''）；有文字按钮自动取 text、SegmentedItem
  同理，唯独纯图标按钮只报「按钮」。ADR-450 给无标签
  开关收过 Accessible.name，图标按钮漏网。
- **获焦提示不可见**：13 个里 7 个 ToolTip 只认
  `parent.hovered`（刷新全部源 / 组头刷新 / 源详情 /
  复制预览 / 本地刷新 / 导入文本 / 导航收起），键盘
  Tab 到时没有任何名称可见；ADR-457 只修了载文中心
  3 个（重命名 / 删除 / 复制），其余同款残差未跟上。
- **导航项同款**：RinUI `NavigationItem` /
  `NavigationSubItem` 标题在内层 Text、按钮 text 为空，
  读屏名同样为空（探针 navLike 形态复现）；展开钮、
  导航收起钮、ComboBox 展开/清除钮同为纯图标无名。

## 决策

- **src 13 个 ToolButton**：提示文案收进
  `Accessible.name`（与 ToolTip 同表达式，动态文案
  「复制预览（前 1000 字）」「只刷新这个源…」两处
  同步）；「✕」字形钮名给「清除搜索」。
- **获焦提示补齐**：可聚焦图标按钮 ToolTip 改
  `(parent.hovered || parent.activeFocus) && !parent.pressed`
  （ADR-457 口径 + pressed 守卫 + delay 600：无延迟时
  提示在鼠标按下/松开之间弹出吃掉点击，源详情弹窗
  打不开，场景 app-open-library-dialogs-keyboard 等
  4 个场景实证，单加 !pressed 守卫不够——退出动画期
  overlay 仍吃松开；ADR-457 三处同款一并补）；两个不进 Tab 链的（搜索清除 NoFocus、
  字体行删除 activeFocusOnTab: false，键盘走
  Delete 键）只补 Accessible.name，Tab 链不变。
- **信任/拒绝后果提示**：`RepoConfigDialog` 两按钮的
  后果 ToolTip 同为 hover-only，键盘用户点之前看不到
  后果——同款获焦显示 + `Accessible.description`。
- **RinUI**（LOCAL_MODIFICATIONS 修改 13）：
  NavigationItem / NavigationSubItem 标题收进
  Accessible.name，展开钮「展开/收起」、导航收起钮
  与其 ToolTip 同文案且获焦显示，ComboBox 展开/
  清除钮给名。

## 后果

- 键盘 Tab 到图标按钮即见名称提示，读屏报出名称；
  鼠标路径、布局、文案零变化（不新增可见文字，
  R2 不破）。
- 契约测试 `test_adr793_icon_button_accessible_name.py`
  锁死盘点结论（src ToolButton 个数与 Accessible.name
  一一对应、获焦提示口径、动态名同步、RinUI 导航/
  ComboBox 命名）；探针实证改前 accName 为空、获焦
  提示不可见，改后同形态 accName 非空、获焦提示可见。
- 无布局变化，截图以获焦提示对照为准（见
  hidden_files/screenshots/adr793/）。
