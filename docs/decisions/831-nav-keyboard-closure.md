# ADR-831: 侧边导航键盘收口（单 Tab 停点 + 方向键移焦 + Enter 激活）

<!-- 状态: accepted | 决策日期: 2026-12-18 | 最后验证: 2026-12-18 -->

> 日期：2026-12-18 ｜ 状态：已接受 ｜ 范围：
> dev/overhaul，ADR-792/829 键盘单停点口径的侧栏补全。

## 盘点结论（实证）

真实 app 离屏探针（1024×780，聚焦「跟打」导航项）：

- 五项导航（跟打/载文/薄弱字/个人中心/设置）各占
  一个 Tab 站，穿过侧栏要连按五次 Tab；Up/Down/
  Home/End/PageDown 全部无人接，焦点纹丝不动。
  Segmented（ADR-792）与六个 ListView（ADR-829）
  已是整组单站 + 组内方向键，侧栏是剩余同类缺口。
- Enter 不激活：QQC Button 原生只有 Space，键盘
  用户走到目标项按 Enter（导航的自然激活键）无
  反应。
- 折叠态标题提示只认 hover，键盘获焦只剩图标+
  焦点环，不知道落在哪一项（折叠钮已有获焦提示，
  导航项没有）。

## 决策

改动只在 RinUI `NavigationBar.qml` /
`NavigationItem.qml`（LOCAL_MODIFICATIONS 修改 38），
应用侧零接线，文字一字不删：

- **整组单 Tab 停点（roving）**：停点是导航栏显式
  状态 `_navStopItem`，项侧直读绑定
  `activeFocusOnTab`；获焦即记为停点，Tab 离开再
  回来落回原地；页面切换或导航定义变化后重解析
  到当前页项（highlighted），无当前页项落首项，
  侧栏永远有一站可达。折叠钮仍是独立一站。
- **停点赋值延到下一 tick**：焦点转移同 tick 内改
  旧焦点项的 `activeFocusOnTab` 会被吞，绑定滞后
  一项、侧栏短暂双停点（探针实证：停点状态已对、
  旧项绑定仍为 true，下一次变更才更新）。赋值
  一律经 `deferNavStop` / `Qt.callLater`。
- **Up/Down/Home/End 组内移焦**：三区（顶/中/底）
  按视觉顺序展平，单步两端钳制不回绕（ListView
  口径）；只移焦不激活——切页是重动作，方向键
  路过不触发，与 Segmented 选中跟随焦点不同；
  Alt/Meta 不接，Ctrl/Shift/无修饰同义
  （ADR-829/830 同口径）；移焦带 TabFocusReason，
  焦点环随行（FocusIndicator 只认 Tab/Backtab
  获焦，ADR-792）。
- **Enter 补激活**：激活本体抽成 `activateItem()`
  单点，鼠标点击与 Enter/Return 共用（原
  onClicked 本体逐字迁入）；Space 原生不变。
- **折叠态获焦出标题提示**：提示可见条件补
  `itemBtn.activeFocus`，与折叠钮同口径；展开态
  标题常显不出提示。
- 子项（subItems，本应用未用）不在本轮口径内，
  其 Tab 行为不变。

## 验证

- 目标测试 tests/test_adr831_nav_keyboard_closure.py
  （单停点/roving/延后赋值/移焦钳制/Enter/折叠
  提示静态锁）+ ruff check/format 过。
- 探针改后：初始停点=跟打（当前页）；Down×4 逐项
  移焦、highlighted 不动、停点始终唯一且跟随；
  两端钳制；Home/End 直达；Tab 离开 Backtab 落回
  roving 项（设置）；Enter 切到设置页、停点随之；
  Alt+Down 不接；鼠标点选薄弱字/跟打切页与停点
  不回归；折叠态 Down 移焦环+「载文」提示在位。
  截图 hidden_files/screenshots/adr831-after/，
  改前对照 adr831-before/。
- 全量分片与空基线比对见提交信息。
