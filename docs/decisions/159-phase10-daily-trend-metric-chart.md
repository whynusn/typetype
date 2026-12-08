# ADR-159: Phase 10-part2——按日质量趋势分图

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 10-part1（ADR-158）把按日趋势的击键 / 错误计数画成
折线图，但当时有意不做错误率 / 平均耗时折线：错误率是百分比、
平均耗时是毫秒，与计数共轴会失真；ADR-158 留的口子是“如需
多指标图，须另立项双轴或分图”。本轮立项 Phase 10-part2，走
分图路线，把同一份已下发的趋势 payload 中的两个质量指标各画
一张图，不新增任何统计口径与后端入口。

## 决策

- 新增 `src/qml/settings/DailyTrendMetricChart.qml`（注册进
  `src/qml/settings/qmldir`，254.0），通用单指标组件：一次只画
  一条 `LineSeries`，取值字段由调用方 `metricField` 指定
  （`d[metricField]` 动态取值，错误率图传 `error_rate`、平均耗时
  图传 `avg_ms`），不硬编码计数项。
- `CharStatsSyncSection` 趋势展示区内按指标各实例化一份，
  顺序为计数图 → 错误率图 → 平均耗时图 → 逐日文本明细，
  三图共享 `dailyTrendLoaded` 门控与同一 `dailyTrendDays` 列表
  （Loaded 时赋值、Failed 时清空，导出失败隔离沿用
  Phase 9-part4，不碰展示区）。
- 分图不共轴、不双轴：错误率图 Y 轴为百分比（轴底 5%，
  系统警示色，与 part1 的错误线同色）、平均耗时图 Y 轴为毫秒
  （轴底 10ms，主色），各自上限 `max(轴底, ceil(max * 1.15))`
  （与 part1 同款 1.15 裕度）；Y 轴标签格式 `%.1f`，图例带单位
  （错误率（%）/ 平均耗时（ms）），不画无单位的裸数字。
- 不补 0（ADR-154 的口径是本轮的硬约束）：X 轴只含 days
  里有日行的天，无记录的天不进图、不画 0 点；横轴标签按
  `MM-DD` 显示，步长与 DailyTrendChart 同款（>30 天隔 6、
  >14 天隔 3，否则逐天），末天恒显示；折线点横坐标按下标落点
  `i / (n - 1)`、单点居中，单日只有一点时 `pointsVisible`
  保证该点可见；已加载但区间无日记录时显示与文本区同款
  “该区间内暂无日记录”占位，不画空轴。
- 领域 / Service / Adapter / Bridge / CLI 一行未动，
  SettingsPage 零改动（仍只实例化区块）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase10_daily_trend_metric_chart.py`
  （领域多日口径、Adapter payload 字段、QML 静态契约、ADR 立项）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做双轴图：双轴左右刻度易被误读为同一量纲，分图已满足
  复盘需求，双轴如需仍须另立项论证。
- 不做计数与质量的四线合图：量纲不同合图即失真，属 ADR-158
  已否定的形状。
- 不做趋势区间外的日期补齐、不做 QML 指定日入口：指定日仍走
  CLI daily（ADR-155 同款理由）。
- 不改 Phase 6/7/8/9/10-part1 的纯领域、服务、仓库协议、CLI 与
  Adapter / Bridge 一行；不改 SettingsPage；不碰榜单卡与导出链路；
  不碰 fork 试算分支与 main 分支；不动三仓中的另外两仓
  （open-typing-texts / ott-source-hub）。

## 后续

- Phase 10-part2 完成；远端传输与求和式合并仍未立项，属下一阶段候选。
- 趋势口径变更时，CLI、Adapter 查看与导出、QML 文本明细与
  三张趋势图五路必须同口径，本轮测试即为该一致性的回归锁。
