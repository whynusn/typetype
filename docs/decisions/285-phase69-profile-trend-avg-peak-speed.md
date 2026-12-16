# ADR-285: Phase 69-part1——个人中心趋势图平均峰值速度系列

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

个人中心趋势图已在 Phase 64-part1 下发逐周期场内峰值速度
（`peakSpeed`——周期内各场 `peakSpeed` 原值的最大值），但趋势图仍没有
平均峰值速度指标：同字数同平均速度同最高速度同场内峰值速度的两天在
趋势图上看不出各场峰值的典型爆发水平差别（例如两天各打 100 字、平均速度
与最高速度同为 60、场内峰值速度同为 150，一天两场 `peakSpeed` 120 与
150、一天一场 150，峰值速度两柱同高，典型爆发 135.0 与 150.0 仍需心算）。
记录本身已有 `peakSpeed` 字段（单场内的峰值速度 `ctx.peaks.speed`，
`metrics.py` 以 `history_key="peakSpeed"` 落库，`_normalize_record`
以 `_safe_float` 归一化），`get_summary()` 的 `max_peak_speed` 与趋势
的 `peakSpeed` 均明确不是它（见 ADR-279：`max_peak_speed` 是各场
`peakSpeed` 原值的最大值；见 ADR-275：趋势 `peakSpeed` 是周期内各场
`peakSpeed` 原值的最大值）。
本轮：网关趋势四粒度逐周期新增 `avgPeakSpeed`——周期内各场 `peakSpeed`
原值的均值，取整 1 位小数；无有效峰值的周期为 0.0，不由字数或总耗时
反推，与逐周期 `speed` 同款均值口径（见 ADR-259），不是场内峰值速度
`peakSpeed`——`peakSpeed` 是周期内各场 `peakSpeed` 原值的最大值，
`avgPeakSpeed` 是各场峰值的均值；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed}`
十三项；`ProfileTrendChart` 指标切换补第十一项“平均峰值速度”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度，缺省字数，纯展示切换、不调桥接）→ 同一柱状图
按指标切换：绘图值（平均峰值速度读逐周期 `avgPeakSpeed` 原值，缺失以
0 兜底）、轴上限（平均峰值速度走自己的 `max(10, ceil(max × 1.15))`，
与速度、最高速度、峰值速度同款轴底 10、无 100 上限）、刻度格式（平均
峰值速度刻度为一位小数 `"%.1f"`，与耗时、正确率、速度、最高速度、键准
与峰值速度同款）、柱标签（字数 / 耗时 / 错误字 / 正确字 / 正确率 /
速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度）与柱色（平均
峰值速度系列用主色 `primaryColor`——速率量纲，不另设专色；错误字仍用
警示色，正确字仍用成功色，字数 / 耗时 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度仍用主色）。
既有行为不动：范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按
period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState
文案、图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。

## 决策

- 网关趋势四粒度逐周期新增 `avgPeakSpeed`：周期内各场 `peakSpeed` 原值
的均值（float，取整 1 位小数；缺失 / 非法 / 负值不计入均值分母，与平均
速度同款守卫；无有效峰值的周期为 0.0，不由字数或总耗时反推，不是场内
峰值速度 `peakSpeed`——`peakSpeed` 是周期内各场 `peakSpeed` 原值的
最大值，`avgPeakSpeed` 是各场峰值的均值；与逐周期 `speed` 同款均值口径，
见 ADR-259；`_mean_peak_speed` 静态守卫与 `_mean_speed` 同形，四粒度
复用同一已收集的峰值列表，不新增收集字典）
→ 趋势项键集恰十三项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed}`
→ 指标切换补第十一项平均峰值速度（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度，
缺省字数、纯展示切换，`metricIndex` 只读
`trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均峰值速度轴上限走自己的
`max(10, ceil(maxAvgPeakSpeed * 1.15))`、刻度 `"%.1f"`、
柱标签 `qsTr("平均峰值速度")`，字数分支 `maxChars` / `"%d"`、耗时
分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` / `"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"`、场次
分支 `maxSessions` / `"%d"`、最高速度分支 `maxMaxSpeed` / `"%.1f"`、
键准分支 `maxKeyAccuracy` / `"%.1f"` 与峰值速度分支 `maxPeakSpeed` /
`"%.1f"` 原样不动 →
平均峰值速度绘图值读逐周期 `avgPeakSpeed` 原值、缺失以 0 兜底 →
平均峰值速度柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十一卡与最近成绩表十列、
设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为十三项（含 `avgPeakSpeed`，无峰值记录
时为 0.0）；
`test_phase52_part1_profile_trend_time.py`、
`test_phase53_part1_profile_trend_error_chars.py`、
`test_phase54_part1_profile_trend_correct_chars.py`、
`test_phase55_part1_profile_trend_accuracy.py`、
`test_phase56_part1_profile_trend_speed.py`、
`test_phase61_part1_profile_trend_sessions.py`、
`test_phase62_part1_profile_trend_max_speed.py`、
`test_phase63_part1_profile_trend_key_accuracy.py`、
`test_phase64_part1_profile_trend_peak_speed.py` 与
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`、
`test_phase64_closure.py`
的四粒度键集断言随键集演进为十三项，刻度格式断言随十一指标演进为
`metricIndex === 10` 走一位小数，柱标签断言随十一指标演进为
`metricIndex === 9` 峰值速度、末位平均峰值速度；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py` 与 `test_phase64_closure.py` 的指标顺序
断言随十一指标演进；
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py` 与 `test_phase68_closure.py` 的趋势图
十指标原样不动断言随十一指标演进；
`test_phase62_part1_profile_trend_max_speed.py` 与
`test_phase63_part1_profile_trend_key_accuracy.py` 的末位 else 注释随
演进修正为峰值速度是 `metricIndex === 9` 显式分支、末位 else 为
平均峰值速度；
`test_phase64_part1_profile_trend_peak_speed.py` 的指标切换断言随
十一指标演进（十一项、平均峰值速度末位），其他九分支断言随演进为
十分支（补峰值速度分支）。
- 编号说明：Phase 69 的 ADR 是连续的——285（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`avgPeakSpeed` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改峰值定义：逐周期平均峰值速度取落入该周期的各场 `peakSpeed`
原值的均值，不是各场 `peakSpeed` 原值的最大值（那是 `peakSpeed`，
见 ADR-275），不是各场 `speed` 原值的均值（那是 `speed`，见
ADR-259）；不由平均速度、字数或总耗时反推。
- 不改统计卡片与最近成绩表：最高峰值速度卡片、平均正确率卡片、十一卡
顺序、取值与列数判定不动；最近成绩表十列不动（峰值速度列为单场峰值，
不设平均峰值速度列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgPeakSpeed` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：平均耗时 / 击键数 / 错误率等分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
`tests/test_phase69_part1_profile_trend_avg_peak_speed.py` 11 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、
Phase 63-part1、Phase 64-part1、Phase 52/53/54/55/56/61/62/63/64
收口、Phase 65/66/67/68 收口、趋势图组件 + 整页 + 快照组合计 355 项
全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3703 通过 / 26 失败 / 3 错误；失败与错误节点 29 项，
28 项与基线 fail_after.txt 34 个节点逐项一致，另 1 项为同一节点的状态
翻转（`test_every_scenario_passes`：基线为 ERROR、本轮为 FAILED，同一
环境性原因——13 个 app 场景装配失败 `InvalidURL: Invalid port: ':1]'`，
`git stash` 前后单独跑该测试均失败，与本轮改动无关）；另 6 项基线内
ui_probe 节点本轮通过，属已知环境波动。新增失败为 0
（通过数较 Phase 68-part2 全量 +11，恰为本轮新增的 11 项 part1
测试；失败节点仍为既有环境性失败，见本轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase69_part1.txt`）。

## 后续

- Phase 69-part1 完成；Phase 69 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准与场内峰值速度系列之外，有逐周期平均峰值速度同口径
系列：同字数同平均速度同最高速度同场内峰值速度不同典型爆发的两天在
趋势图平均峰值速度指标下不再同高。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均峰值速度当成场内峰值速度或把指标画错位置。
- 至此，个人中心趋势图十一指标（字数 / 总耗时 / 错误字数 /
正确字数 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策。
