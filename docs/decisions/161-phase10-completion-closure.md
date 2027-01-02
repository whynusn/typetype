# ADR-161: Phase 10 完成宣告——按日字符统计图表收口（Phase 10-part4）

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 10 自 part1（ADR-158）起，把 Phase 9 的按日数据从
“文本行”做成“图”：part1 落按日趋势折线图（击键 / 错误
双线共享计数轴），part2 补按日质量趋势分图（错误率 /
平均耗时各一线一轴），part3 补按日单字榜单柱状图（最弱 /
最慢 / 练得最多各一图一轴）。part3 之后，设置页按日链路
已完整：趋势查看 → 三张趋势图 → 榜单查看 → 三张榜单图
→ 两路导出，文本明细仍保留在图后作精确值对照。本轮
不再新增组件与统计口径：实地审计 Phase 10 的既定范围
是否全部落地，把收口不变量固化为自动化门禁，并宣告
Phase 10 完成；未完成或有意不做的项如实列在“不做 /
后续”中，不以宣告掩盖。

编号说明：Phase 10 的 ADR 是连续的——158（part1）、
159（part2）、160（part3），本收口为 161。

## 审计证据（本轮逐项实测，非推断）

### 1. 子系统闭环：part1–part3 每轮一篇 ADR

| 轮次 | 落地内容 | ADR |
|:---|:---|:---:|
| part1 | 新增 settings/DailyTrendChart.qml（击键 / 错误双线共享计数轴、Y 轴上限 max(10, ceil(max * 1.15))、单点 pointsVisible、X 轴只含 days 里有日行的天、不补 0、横轴标签 MM-DD 步长同 ProfileTrendChart、图例放图上、空区间占位）+ 趋势展示区实例化（折线图在前、逐日文本明细在后，共享 dailyTrendLoaded 门控，Loaded 赋值 / Failed 清空 dailyTrendDays） | 158 |
| part2 | 新增 settings/DailyTrendMetricChart.qml 通用单指标组件（一次一线、按 metricField 取 error_rate / avg_ms，不碰计数项）+ 趋势展示区按指标各实例化一份（计数图 → 错误率图 → 平均耗时图 → 文本明细，共享 dailyTrendLoaded 门控与同一 dailyTrendDays 列表）；错误率轴底 5%、平均耗时轴底 10ms，各自 1.15 裕度，分图不共轴、不双轴 | 159 |
| part3 | 新增 settings/DailyRankingBarChart.qml 通用单榜单柱状组件（一次一榜、按 metricField 取 errorRate / avgMs / charCount，柱用 (i + 0.5) / n 居中）+ 榜单展示区按榜单各实例化一份（最弱图 → 最慢图 → 练得最多图 → 文本明细，共享 dailyRankingLoaded 门控与同一 Loaded payload，Loaded 赋值 / Failed 清空三榜属性）；轴底分量纲（错误率 5%、平均耗时 10ms、练习次数 10 次），各自 1.15 裕度，分图不合图、不双轴 | 160 |

### 2. 图表所画数据与导出文件同源同口径

收口门禁 `tests/test_phase10_closure.py` 用真实 SQLite 库、
经 CharStatsAdapter 信号跑通整条界面链路，而非只断言文件
存在：趋势查看结果与同参数 `daily_totals()` 一致，计数项
与两质量项同日同值（分图不得画错数据），导出文件与查看
payload 逐项一致；榜单查看结果与同参数
`daily_char_ranking()` 一致（三榜首字与关键字段逐项锁死，
每项同时带三榜字段、柱状图按 metricField 取其中一项），
导出文件与查看结果逐项一致；空日榜单查看为成功空榜而非
失败，对应三张柱状图的“暂无达标字”占位。

### 3. 界面表面与失败隔离不变量

- 三组件均注册进 `src/qml/settings/qmldir`（254.0），
  SettingsPage 只实例化 CharStatsSyncSection，不直引三组件。
- 趋势展示区顺序：计数图 → 错误率图 → 平均耗时图 →
  文本明细，共享 dailyTrendLoaded 门控与同一
  dailyTrendDays 列表；榜单展示区顺序：最弱图 → 最慢图
  → 练得最多图 → 文本明细，共享 dailyRankingLoaded
  门控与同一 Loaded payload。
- 失败时整区隐藏、不残留旧图：趋势 Failed 清空
  dailyTrendDays，榜单 Failed 清空三榜属性；导出失败只改
  状态行，不碰 Loaded 与展示区（Phase 9-part4 同款隔离）。
- 轴规则互不串用：折线图落点用 i / (n - 1)，柱状图居中
  用 (i + 0.5) / n；计数轴底 10、错误率轴底 5%、平均耗时
  轴底 10ms、练习次数轴底 10 次，各自 1.15 裕度；次数用
  整数刻度，率与耗时用一位小数刻度。

## 决策

- 宣告 Phase 10 完成：按日趋势折线图、按日质量趋势分图、
  按日单字榜单柱状图三组图全部落地且收口门禁通过。
- 本轮不改纯领域 / Service / Adapter / Bridge / CLI 一行，
  不改 SettingsPage，不改三张图组件本身；只新增收口门禁
  测试、收口 ADR 与 ARCHITECTURE.md 同步。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase10_closure.py`
  （四轮 ADR 存在、趋势与榜单查看 → 导出往返与同源性、
  空日非错误、三组件注册与轴规则、展示区顺序与门控、
  失败清空与导出失败隔离）。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对，新增失败为 0（见提交信息）。
- QML 真实加载由 tests/ui_probe 冒烟覆盖（与既往 QML 入口轮次同款）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做三榜合图与趋势合图：量纲不同合图即失真，属
  ADR-158/159/160 已否定的形状。
- 不做榜单横向对比图：三榜是同一批字的不同排序，跨榜
  比值无意义（ADR-160 同款理由）。
- 不做指定日榜单图入口：QML 只给今日入口（ADR-155 同款理由），
  指定某日仍走 CLI daily-ranking。
- 不改 Phase 6/7/8/9/10-part1/part2/part3 的纯领域、服务、
  仓库协议、CLI 与 Adapter / Bridge 一行；不改 SettingsPage；
  不碰 fork 试算分支与 main 分支；不动三仓中的另外两仓
  （open-typing-texts / ott-source-hub）。

## 后续

- Phase 10 完成；远端传输与求和式合并仍未立项，属下一阶段候选。
- 榜单或趋势口径变更时，CLI、Adapter 查看与导出、QML 文本明细
  与六张图（计数图 + 两张质量分图 + 三张榜单图）必须同口径，
  本轮测试即为该一致性的回归锁。
