# ADR-271: Phase 62-part1——个人中心趋势图最高速度系列

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

统计卡片已在 Phase 50-part1 下发平均速度，统计卡片亦有最高速度
（`get_summary()` 的 `max_speed`——各场 `speed` 原值的最大值），
个人中心趋势图已在 Phase 52-part1 下发逐周期总耗时、在
Phase 53-part1 下发逐周期错误字数、在 Phase 54-part1 下发逐周期
正确字数、在 Phase 55-part1 下发逐周期正确率、在 Phase 56-part1
下发逐周期速度、在 Phase 61-part1 下发逐周期场次，但趋势图仍没有
最高速度指标：同字数同平均速度不同峰值的两天在趋势图上看不出差别
（例如两天各打 100 字、平均速度同为 90 字/分，一天两场 60 与 120、
一天一场 90，平均速度两柱同高，峰值仍需心算）。本轮：网关趋势四粒度
逐周期新增 `maxSpeed`——周期内各场 `speed` 原值的最大值，取整 1 位
小数；无有效速度的周期为 0.0，不由字数或总耗时反推，与
`get_summary()` 的 `max_speed` 同口径（摘要最高速度即全部记录
`speed` 的最大值）；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions}`
十项；`ProfileTrendChart` 指标切换补第八项“最高速度”（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度，缺省字数，纯展示
切换、不调桥接）→ 同一柱状图按指标切换：绘图值（最高速度读逐周期
`maxSpeed` 原值，缺失以 0 兜底）、轴上限（最高速度走自己的
`max(10, ceil(max × 1.15))`，与速度同款轴底 10、刻度一位小数，无 100
上限，不共轴、不双轴）、刻度格式（最高速度刻度为一位小数 `"%.1f"`，
与耗时、正确率与速度同款）、柱标签（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度）与柱色（最高速度系列用主色
`primaryColor`——速率量纲，不另设专色；错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次仍用主色）。既有行为不动：
范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按 period 分支、柱宽按
条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表
高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；Bridge /
快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认个人中心趋势图是最后一个只有平均速度、没有最高速度维度的
趋势展示面（统计卡片最高速度卡片已下发，最近成绩表速度列为单场速度、
每行即一场、不设最高速度列，设置页按日趋势无速度分图、单字轨迹各分图
均为均值量纲，均不在本轮范围）。

## 决策

- 网关趋势四粒度逐周期新增 `maxSpeed`：周期内各场 `speed` 原值的
最大值（float，取整 1 位小数；缺失 / 非法 / 负值不计入，与平均速度
同款守卫；无有效速度的周期为 0.0，不由字数或总耗时反推，与
`get_summary()` 的 `max_speed` 同口径——摘要最高速度即全部记录
`speed` 的最大值，趋势最高速度即逐周期 `speed` 的最大值；不是记录
`peakSpeed`（场内峰值）的最大值）
→ 趋势项键集恰十项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions}`
→ 指标切换补第八项最高速度（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度，缺省字数、纯展示切换，`metricIndex` 只读
`trendMetricSelector.currentIndex`，不调桥接、不改范围）→
最高速度轴上限走自己的
`max(10, ceil(max × 1.15))`、刻度 `"%.1f"`、
柱标签 `qsTr("最高速度")`，字数分支 `maxChars` / `"%d"`、耗时
分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` / `"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"` 与场次
分支 `maxSessions` / `"%d"`
原样不动 → 最高速度绘图值读逐周期 `maxSpeed` 原值、缺失以 0 兜底 →
最高速度柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用成功色，
字数 / 耗时 / 正确率 / 速度 / 场次仍用主色 → 范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片最高速度卡片
与最近成绩表八列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为十项（含 `maxSpeed`，无速度记录
时为 0.0）；
`test_phase52_part1_profile_trend_time.py`、
`test_phase53_part1_profile_trend_error_chars.py`、
`test_phase54_part1_profile_trend_correct_chars.py`、
`test_phase55_part1_profile_trend_accuracy.py`、
`test_phase56_part1_profile_trend_speed.py`、
`test_phase61_part1_profile_trend_sessions.py` 与
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`
的四粒度键集断言随键集演进为十项，刻度格式断言随八指标演进为
`metricIndex === 7` 走一位小数，柱标签断言随八指标演进为
`metricIndex === 6` 场次、末位最高速度；
`test_phase61_closure.py` 的指标顺序断言随八指标演进。
- 编号说明：Phase 62 的 ADR 是连续的——271（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`maxSpeed` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改最高速度定义：逐周期最高速度取落入该周期的各场 `speed`
原值的最大值，不是记录 `peakSpeed`（场内峰值）的最大值；摘要的
`max_speed` 与趋势的 `maxSpeed` 口径一致——前者是全库 `speed`
的最大值，后者是逐周期 `speed` 的最大值。
- 不改统计卡片与最近成绩表：最高速度卡片、九卡顺序、
取值与列数判定不动；最近成绩表八列不动（速度列为单场速度，
不设最高速度列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `maxSpeed` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：平均耗时 / 击键数 / 错误率等分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
`tests/test_phase62_part1_profile_trend_max_speed.py` 11 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 52/53/54/55/56/61
收口、趋势图组件 + 整页 + 快照组合计 192 项全过；改动文件 ruff check /
format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3485 通过 / 26 失败 / 3 错误，失败与错误节点 29 项
均为基线子集，新增失败 0（5 个基线节点本轮通过，环境性波动）。
唯一类别变化的节点是
`tests/ui_probe/test_scenario.py::test_every_scenario_passes`
（基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性
问题：13 个 app 场景装配失败均为
`httpx.InvalidURL: Invalid port: ':1]'`，与本轮改动无关（属既有
环境性失败，见本轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase62_part1.txt`）。

## 后续

- Phase 62-part1 完成；Phase 62 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度与场次
系列之外，有逐周期最高速度同口径系列：同字数同平均速度不同峰值的
两天在趋势图最高速度指标下不再同高。下一次键集、守卫口径或指标
切换语义漂移时，报红的是本轮测试，而不是悄悄把最高速度当成平均
速度或场内峰值反推或把指标画错位置。
- 至此，个人中心趋势图八指标（字数 / 总耗时 / 错误字数 /
正确字数 / 正确率 / 速度 / 场次 / 最高速度）均已下发并逐 Phase 落地；多设备水位同步
与 52dazi 官方格式仍为后续候选，仍待用户决策。
