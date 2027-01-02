# ADR-158: Phase 10-part1——按日趋势折线图

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 9 收口（ADR-157）后，按日字符统计链路已完整：日粒度
记录 → 按日趋势查看 → 按日单字榜单查看 → 两路设置页导出。
但趋势查看仍是逐日文本行（`_formatDailyTrend`），看不出走势；
Phase 9 各轮 ADR 一直把“趋势折线图”列为未立项候选。本轮立项
Phase 10-part1，把同一份已下发的趋势 payload 画成折线图，
不新增任何统计口径与后端入口。

## 决策

- 新增 `src/qml/settings/DailyTrendChart.qml`（注册进
  `src/qml/settings/qmldir`，254.0），在
  `CharStatsSyncSection` 趋势展示区内实例化，位于逐日文本
  明细之前，与文本明细共享 `dailyTrendLoaded` 门控。
- 图表只消费 `charStatsDailyTrendLoaded` 的 `days` 列表原样
  （Section 新增 `dailyTrendDays` 属性承接，Loaded 时赋值、
  Failed 时清空）；领域 / Service / Adapter / Bridge / CLI
  一行未动，SettingsPage 零改动（仍只实例化区块）。
- 双线共享计数轴：击键数（`primaryColor`）与错误数
  （`systemCriticalColor`，明暗主题均有定义）；Y 轴上限
  `max(10, ceil(max * 1.15))`，与 ProfileTrendChart 同款
  1.15 裕度；单日只有一点时 `pointsVisible` 保证该点可见。
- 不补 0（ADR-154 的口径是本轮的硬约束）：X 轴只含 days
  里有日行的天，无记录的天不进图、不画 0 点；横轴标签按
  `MM-DD` 显示，步长与 ProfileTrendChart 同款（>30 天隔 6、
  >14 天隔 3，否则逐天），末天恒显示。
- 折线点横坐标按下标落点：点 i 在 plot 区的
  `i / (n - 1)` 处、单点居中；不得照搬 ProfileTrendChart
  柱状图的 `(i + 0.5) / n` 居中公式，否则标签与点错位。
- 图例不走 ChartView 自带 legend（居底会与自定义横轴标签
  抢 28px 底边），改放图上色块 + 文案；已加载但区间无日
  记录时显示与文本区同款“该区间内暂无日记录”占位，不画空轴。
- 导出失败隔离沿用 Phase 9-part4：导出失败处理器只改状态行，
  不碰 `dailyTrendLoaded`、`dailyTrendDays` 与展示区。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase10_daily_trend_chart.py`
  （领域多日口径、Adapter payload 字段、QML 静态契约、ADR 立项）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做错误率 / 平均耗时折线：错误率是百分比、平均耗时是毫秒，
  与计数共轴会失真；如需多指标图，须另立项双轴或分图。
- 不做趋势区间外的日期补齐、不做 QML 指定日入口：指定日仍走
  CLI daily（ADR-155 同款理由）。
- 不改 Phase 6/7/8/9 的纯领域、服务、仓库协议、CLI 与 Adapter /
  Bridge 一行；不改 SettingsPage；不碰榜单卡与导出链路；
  不碰 fork 试算分支与 main 分支；不动三仓中的另外两仓
  （open-typing-texts / ott-source-hub）。

## 后续

- Phase 10-part1 完成；远端传输与求和式合并仍未立项，属下一阶段候选。
- 趋势口径变更时，CLI、Adapter 查看与导出、QML 文本明细与
  折线图四路必须同口径，本轮测试即为该一致性的回归锁。
