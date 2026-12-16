# ADR-160: Phase 10-part3——按日单字榜单柱状图

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 10-part1（ADR-158）与 part2（ADR-159）把按日趋势画成
折线图与质量分图，但按日单字榜单（Phase 9-part3，ADR-155）
仍只有逐字文本行（`_formatDailyRankingEntries`），看不出三榜
内部的量级落差。本轮立项 Phase 10-part3，把同一份已下发的
榜单 payload 画成柱状图，不新增任何统计口径与后端入口。

## 决策

- 新增 `src/qml/settings/DailyRankingBarChart.qml`（注册进
  `src/qml/settings/qmldir`，254.0），通用单榜单组件：一次只画
  一个榜单，取值字段由调用方 `metricField` 指定
  （`e[metricField]` 动态取值，最弱榜传 `errorRate`、最慢榜传
  `avgMs`、练得最多榜传 `charCount`），不硬编码其余两榜。
- `CharStatsSyncSection` 榜单展示区内按榜单各实例化一份，
  顺序为最弱图 → 最慢图 → 练得最多图 → 文本明细，三图共享
  `dailyRankingLoaded` 门控与同一 Loaded payload（Section 新增
  `dailyRankingWeakestEntries` / `dailyRankingSlowestEntries` /
  `dailyRankingMostEntries` 三属性承接，Loaded 时赋值、Failed
  时清空；导出失败隔离沿用 Phase 9-part4，不碰展示区）。
- 分图不合图、不双轴：三榜量纲不同（错误率 %、平均耗时 ms、
  练习次数 次），各自一图一轴；错误率图用系统警示色、平均耗时
  图用主色、练习次数图用系统成功色；轴底分量纲（错误率 5%、
  平均耗时 10ms、练习次数 10 次），各自上限
  `max(轴底, ceil(max * 1.15))`（与 part1/part2 同款 1.15 裕度）；
  Y 轴标签格式分量纲（次数 `%d`、率与耗时 `%.1f`），图例带单位
  （% / ms / 次），不画无单位的裸数字。
- 柱横坐标照搬 ProfileTrendChart 的 `(i + 0.5) / n` 居中公式：
  柱是等宽条带，标签与柱中心对齐；折线图的 `i / (n - 1)` 落点
  公式不适用于柱状图，不得照搬 DailyTrendChart。
- 空榜（已加载但该日无达标字）显示与文本区同款“暂无达标字”
  占位，不画空轴；榜单顺序与文本明细一致（榜单原样，不重排）。
- 领域 / Service / Adapter / Bridge / CLI 一行未动，
  SettingsPage 零改动（仍只实例化区块）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase10_daily_ranking_bar_chart.py`
  （领域三榜口径、Adapter payload 字段、QML 静态契约、ADR 立项）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做三榜合图：量纲不同合图即失真，属 ADR-158/159 已否定的形状。
- 不做榜单横向对比图：三榜是同一批字的不同排序，跨榜比值无意义。
- 不做指定日榜单图入口：QML 只给今日入口（ADR-155 同款理由），
  指定某日仍走 CLI daily-ranking。
- 不改 Phase 6/7/8/9/10-part1/part2 的纯领域、服务、仓库协议、
  CLI 与 Adapter / Bridge 一行；不改 SettingsPage；不碰趋势图与
  导出链路；不碰 fork 试算分支与 main 分支；不动三仓中的另外两仓
  （open-typing-texts / ott-source-hub）。

## 后续

- Phase 10-part3 完成；远端传输与求和式合并仍未立项，属下一阶段候选。
- 榜单口径变更时，CLI、Adapter 查看与导出、QML 文本明细与
  三张榜单图五路必须同口径，本轮测试即为该一致性的回归锁。
