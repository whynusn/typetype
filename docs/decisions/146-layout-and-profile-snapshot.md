# ADR-146: 跟打区布局优化 + 个人中心快照（立项，进行中）

<!-- 状态: accepted（立项）| 决策日期: 2026-11-01 | 子部分 1 已落地，见下 -->

## 背景

fork wllwwa 3679751（跟打区/长文滚动）与 29a8274（个人中心隐藏
刷新）在 dev 的组件化架构下不能直接贴：TypingPage 已拆为
TypingMainLayout，ProfilePage 仅 56 行编排、四组件直绑桥接历史信号。

## 决策（总）

- 跟打区：TypingMainLayout 加可拖动分隔线（min/max 约束、拖动光标
  统一）；UpperPane 滚动改「当前行第 3 行 + 180ms OutCubic 动画 +
  末行可见 + 回退 2 字缓冲」。
- 个人中心：四组件改活动期快照 + active 门控，页面被缓存时不再
  随历史信号重算，进来时主动同步一次。
- 两项分开落地：先滚动（本分支），再拖动分隔线，再个人中心快照；
  每子部分独立测试、全量对基线无新增才合并，不跳碎片。

## 子部分 1（已落地）：UpperPane 滚动

- typingLineOffset=2、backwardScrollThreshold=2、previousCursorPos/
  backwardScrollPending/previousTargetY；目标行 = 行顶 - 行高*2，
  边界用 Flickable 实际 contentHeight/height 钳制；回退时同行内
  未满 2 字不滚动，跨到上一行时缓冲清零；滚动走 180ms OutCubic
  动画，不再直接设 contentY；面板高度变化时钳制滚动位置。
- 测试：tests/test_qml_upper_pane_scroll.py（QML 文本断言，同款
  fork 验收口径，另加动画时长与缓动断言）。

## 子部分 2（已落地）：拖动分隔线

- TypingMainLayout：upperPaneHeight（默认 4 倍行高，拖动赋值后断开
  初始绑定，与 fork 一致）、upperPaneMinHeight（2 倍行高/80）、
  upperPaneMaxHeight=600、resizingUpperPane、setUpperPaneHeight
  钳制；UpperPane preferred/min 改走该属性；分隔线为 1px 灰条 +
  10px 命中区 MouseArea（SizeVerCursor、preventStealing），拖动按
  root 坐标差值改高度；拖动期间全布局覆盖 MouseArea（NoButton、
  SizeVerCursor）防子项改写光标；本文件未引 RinUI，分隔线用回退灰。
- 既有布局测试的「4 倍行高」断言按新口径更新（属行为变更的正当
  测试更新，不是放宽），默认值断言移入拖动测试。
- 测试：tests/test_qml_typing_main_layout_drag.py。

## 子部分 3（已落地）：个人中心快照 + active 门控

- 快照本体在 profile/ProfileSnapshot.qml（非页面，故不在页面根级
  具名函数清零的禁区内，沿用 WeakCharsReloader 模式）：属性名与
  桥接一致（typingHistoryCount / todayTypedChars / totalTypedChars /
  typingHistoryAverageSpeed / typingHistoryMaxSpeed /
  typingHistoryAverageKeyAccuracy / typingHistoryRecords /
  typingHistoryDailyTrend），refreshHistoryRecords /
  refreshHistorySummary 均以 active 门控；进入时直接读快照，不再
  只发 loadTypingHistory 信号等组件各自重读；Connections 以
  root.active 门控，离开后不再响应 totals/history/summary 信号；
  范围切换仍调 setTrendRange（动作类调用，活动期摘要信号会刷新快照）。
- ProfilePage 只做实例化、active 供给与快照下发（52 行，未超 60 行
  预算，根级具名函数仍为零）；四组件改为快照输入属性并下发：
  LocalStatsHeader（场次）、StatsCards（六卡片）、TrendChart（趋势）、
  RecentResults（记录）；复制成绩文本仍走 appBridge.copyToClipboard
  （动作类调用）。qmldir 新增 ProfileSnapshot 注册。
- 既有测试按新口径更新（属行为变更的正当测试更新，不是放宽）：
  场次/记录/趋势不再直绑桥接，页面测试不再要求 loadTypingHistory，
  快照下发属页面编排而非 UI 本体。
- 测试：tests/test_qml_profile_snapshot.py。
