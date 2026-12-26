# ADR-805: 纯展示控件无障碍收口（不许诺假动作、裸数字补语义）

<!-- 状态: accepted | 决策日期: 2026-12-17 | 最后验证: 2026-12-17 -->

> 日期：2026-12-17 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-793–804 无障碍线同类残差
> （控件/列表/图表/页面结构/自定义 Tab 站已收，
> 纯展示控件与鼠标专属徽章入口未收）。

## 背景（实证）

离屏 + QAccessible 真实无障碍树（`childCount/child` 遍历，
直接 query 会绕过 ignored）盘点纯展示面，三处残差：

- **ScoreArea 成绩 pill**（速度/击键/码长/键准/字数/用时）：
  ADR-449 已退出 Tab 链、不可勾选，但高亮借 `checked: true`
  表达，读屏报「已勾选的按钮」——许诺一个可勾选动作，点了
  什么都不发生。只改角色 StaticText 不够，checked 状态位仍在
  （探针实证），必须连高亮来源一起换。
- **InfoBadge**（RinUI）：本体无无障碍接口，计数靠内层 Text
  散读成裸数字。唯一调用点 WeakCharsCharCard 的徽章是该字
  错的次数，相邻文字只有已打次数/平均耗时/错误率，读屏只听
  「5」不知道是什么；图标形态（severity 图标）内层 Icon 已
  ignored，读屏全静默；dot 形态是纯装饰。
- **SubscriptionsDialog 已下架徽章**：点按直达管理弹窗已下架
  一节（HCI H10），但 MouseArea 是鼠标专属入口；键盘 Enter
  只进普通管理（pending 行直达信任已有先例），还要自己找
  那一节。src 全部 MouseArea 盘点：其余都有键盘等价
  （列表行方向键、历史行 Ctrl+C、拖动柄上下键），只此一处。

ProgressBar/SpinBox/Switch/CheckBox/Slider 的 value/checked
接口 Qt 已给（探针实证 valueInterface），不在本轮重复做。

## 决策

- **成绩 pill**：高亮改 `highlighted: true` 直给（PillButton
  的 `highlighted: checked` 绑定被覆盖，外观不变），角色
  StaticText、名取可见文字，`focusPolicy: Qt.NoFocus` 鼠标
  点也不抢焦点。纯展示就只报数值。
- **InfoBadge**（RinUI 本体，记 LOCAL_MODIFICATIONS 20）：
  StaticText + 名——有计数报计数（调用方应覆盖
  `Accessible.name` 补语义），无计数报 severity 词
  （成功/警告/错误/提示），dot 不进树，内层计数 Text
  ignored 防裸数字重复播报。薄弱字卡覆盖为「X 错 N 次」。
- **订阅行 Enter**：非 pending 且有已下架源时直达已下架
  一节（`focusTakenDown=true`），pending 直达信任优先；
  行点按仍是普通管理、徽章点按不变——与 pending 先例同
  口径（Enter 落最相关一节）。
- 界面零视觉变化：不新增可见文字（R2），只补读屏面与
  键盘等价。

## 后果

- 读屏浏览成绩区听数值本身，不再听假按钮；薄弱字卡听
  「的 错 5 次」；键盘用户在有已下架源的订阅行 Enter
  直达已下架清单。
- 契约测试 `test_adr805_display_only_accessible.py` 4 则：
  6 pill 高亮/角色/名/焦点口径、InfoBadge 单节点与
  severity 词/dot 排除、薄弱字语义名、Enter 直达口径。
- 离屏探针实证改后真实树：6 pill StaticText checked=0；
  薄弱字卡「的 / 的 错 5 次 / 已打 120 次 / …」；徽章
  警告/成功/99+ 各一节点，dot 不在树里。
