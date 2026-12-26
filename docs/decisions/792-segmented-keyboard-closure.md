# ADR-792: Segmented 键盘收口（单 Tab 停点 + 焦点环 + Home/End）

<!-- 状态: accepted | 决策日期: 2026-12-16 | 最后验证: 2026-12-16 -->

> 日期：2026-12-16 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-789–791 键盘线同类残差
> （CI 三轮推送前的本地修复）。

## 背景（实证）

ADR-791 后盘点 RinUI 可聚焦控件的焦点指示：Button /
PillButton / ToolButton / RoundButton / Hyperlink 经
RinUI Button 继承 `FocusIndicator`，CheckBox / ComboBox /
RadioButton / Slider / Switch / NavigationItem 自带，
唯独 `SegmentedItem`（TabButton）没有。离屏探针实证
三项残差：

- **焦点不可见**：Tab 落在未选中项时背景只有
  checked/hovered 两态，无任何指示（探针 Tab 逐项停、
  每项 indicators 为空）；选中填充只说明选中项，
  不说明焦点在哪。受影响：载文中心六来源切换、
  个人中心趋势图三组指标/范围/分组切换。
- **每项一个 Tab 停点**：六来源组要 Tab 六次才穿过，
  趋势图指标条八项同理；与 ARIA tabs「整组一站、
  组内方向键」惯例相悖，也与本仓 ListView 单站
  口径（ADR-789–791）不一致。
- **无 Home/End**：TabBar 原生只处理 Left/Right，
  六项组首末互达要按五次方向键。

同轮排除：弹窗关闭后焦点归还由 Qt Popup 自行完成
（退出动画后回到触发控件，探针实证），不另做。

## 决策

改动只在 RinUI `SegmentedItem.qml` 单点
（LOCAL_MODIFICATIONS 修改 12），两处使用方零接线：

- **单 Tab 停点**：`activeFocusOnTab: checked`。
  Tab/Backtab 落在当前选中项，组内 Left/Right
  原生移焦并选中（探针实证），鼠标点选不变；
  趋势图分组项的 `KeyNavigation.tab` 短路
  （ADR-469）只在选中项上生效、行为更干净。
- **焦点环**：同款 `FocusIndicator`（仅 Tab/Backtab
  获焦显示；方向键获焦时选中态随焦点走，选中填充
  即锚点），半径用 smallRadius 与背景一致。
- **Home/End**：直达首/末项并移焦（经
  `TabBar.tabBar` 附加属性取组），非 Home/End
  不吞键。

`HubSourceSwitcher` 旧注释「SegmentedItem 无焦点环
绘制」同步更正。

## 后果

- 键盘穿过来源切换从六站变一站，焦点始终可见；
  鼠标路径（点选/悬停）与选中态绘制逐字不变。
- 契约测试 `test_adr792_segmented_keyboard_closure.py`
  静态锁死单停点/焦点环/Home-End 与「常用控件无一
  缺焦点环」盘点结论；探针实证 Tab 一站、Backtab
  落选中项、End/Home 直达、点选后 Tab/Backtab
  仍以选中项为站。截图 hidden_files/screenshots/adr792/。
- 无文案增删，布局零变化。
