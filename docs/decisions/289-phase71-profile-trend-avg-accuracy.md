# ADR-289: Phase 71-part1——个人中心趋势图平均正确率系列

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

个人中心趋势图已在 Phase 55-part1 下发逐周期正确率
（`accuracy`——周期内正确字数 / 字数），但趋势图仍没有
平均正确率指标：同字数同耗时同正确率的两天在趋势图上看不出
各场正确率的典型水平差别（例如两天各打 200 字、正确率同为
95.0，一天两场正确率 90 与 100、一天两场 0 与 100，正确率两柱
同高，典型正确率 95.0 与 50.0 仍需心算）。
记录本身已有 `charNum` / `wrongNum` 字段（`_normalize_record`
以 `_safe_int` 归一化），`get_summary()` 的 `average_accuracy`
与最近成绩表的单场正确率列均已用同款派生口径（见 ADR-281：
`average_accuracy` 是各场正确率原值的均值；见 ADR-283：
单场正确率由行内 `charNum − wrongNum` 派生、下限钳制为 0）。
本轮：网关趋势四粒度逐周期新增 `avgAccuracy`——周期内各场正确率
原值的均值，取整 1 位小数；无有效正确率的周期为 0.0，不由字数或
总耗时反推，与逐周期 `keyAccuracy` 同款均值口径（见 ADR-273），
仅字段不同，不是逐周期正确率 `accuracy`——`accuracy` 是周期内
正确字数 / 字数，`avgAccuracy` 是各场正确率的均值；趋势项键集
自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy}`
十四项；`ProfileTrendChart` 指标切换补第十二项“平均正确率”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均正确率读逐周期 `avgAccuracy`
原值，缺失以 0 兜底）、轴上限（平均正确率走自己的
`min(100, max(5, ceil(max × 1.15)))`，与正确率、键准同款轴封顶 100、
无 100 以上刻度）、刻度格式（平均正确率刻度为一位小数 `"%.1f"`，
与耗时、正确率、速度、最高速度、键准、峰值速度与平均峰值速度同款）、
柱标签（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率）与柱色（平均
正确率系列用主色 `primaryColor`——比率量纲，不另设专色；错误字仍用
警示色，正确字仍用成功色，字数 / 耗时 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度 / 平均峰值速度仍用主色）。
既有行为不动：范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按
period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState
文案、图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。

## 决策

- 网关趋势四粒度逐周期新增 `avgAccuracy`：周期内各场正确率原值
的均值（float，取整 1 位小数；单场正确率即 `100.0 × max(chars − errors, 0) / chars`，
正确字数即已归一的单场字数减错误字数、下限钳制为 0，与
`get_summary()` 的 `average_accuracy` 同款派生口径，见 ADR-281；
字数为 0 的场不计入均值分母，与速度同款守卫；无有效正确率的周期为
0.0，不由字数或总耗时反推，不是逐周期正确率 `accuracy`——`accuracy`
是周期内正确字数 / 字数（见 ADR-257），`avgAccuracy` 是各场正确率
取均值；与逐周期 `keyAccuracy` 同款均值口径，见 ADR-273，仅字段
不同；`_mean_accuracy` 静态守卫与 `_mean_key_accuracy` 同形，四粒度
复用同一已收集的正确率列表，不新增收集字典）
→ 趋势项键集恰十四项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy}`
→ 指标切换补第十二项平均正确率（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率，缺省字数、纯展示切换，`metricIndex` 只读
`trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均正确率轴上限走自己的
`min(100, max(5, ceil(maxAvgAccuracy * 1.15)))`、刻度 `"%.1f"`、
柱标签 `qsTr("平均正确率")`，字数分支 `maxChars` / `"%d"`、耗时
分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` / `"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"`、场次
分支 `maxSessions` / `"%d"`、最高速度分支 `maxMaxSpeed` / `"%.1f"`、
键准分支 `maxKeyAccuracy` / `"%.1f"`、峰值速度分支 `maxPeakSpeed` /
`"%.1f"` 与平均峰值速度分支 `maxAvgPeakSpeed` / `"%.1f"` 原样不动 →
平均正确率绘图值读逐周期 `avgAccuracy` 原值、缺失以 0 兜底 →
平均正确率柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、
设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为十四项（含 `avgAccuracy`，无错字
记录时为 100.0）；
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
的四粒度键集断言随键集演进为十四项，刻度格式断言随十二指标演进为
`metricIndex === 11` 走一位小数，柱标签断言随十二指标演进为
`metricIndex === 10` 平均峰值速度、末位平均正确率；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py` 与 `test_phase64_closure.py` 的指标顺序
断言随十二指标演进；
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py` 与
`test_phase70_closure.py` 的趋势图十一指标原样不动断言随十二指标
演进；
`test_phase62_part1_profile_trend_max_speed.py` 与
`test_phase63_part1_profile_trend_key_accuracy.py` 的末位 else 注释随
演进修正为平均峰值速度是 `metricIndex === 10` 显式分支、末位 else
为平均正确率；
`test_phase64_part1_profile_trend_peak_speed.py` 的五条链注释随演进
修正为平均峰值速度是 `metricIndex === 10` 显式分支、末位 else 为
平均正确率；
`test_phase69_part1_profile_trend_avg_peak_speed.py` 的指标切换断言
随十二指标演进（十二项、平均正确率末位），五条链注释随演进修正为
平均峰值速度是 `metricIndex === 10` 显式分支、末位 else 为平均正确率；
其他十分支断言仍锁 Phase 69 既定范围（平均峰值速度之外十分支原样
不动），平均正确率分支由本轮新测试覆盖；
`test_phase69_closure.py` 的柱标签与绘图值注释随演进修正，绘图值
测试补 `metricIndex === 10` 显式分支断言；
`test_phase53_closure.py`、`test_phase57_closure.py` 与
`test_phase59_closure.py` 的 `_safe_int` 共用守卫计数断言随演进为
九处（四粒度逐周期平均正确率收集亦用同一守卫，见本 ADR）；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_eleven_items_all_granularities`→
`test_trend_key_set_exactly_fourteen_items_all_granularities`；
`test_phase64_closure.py` 的 docstring 键集随演进为十四项。
- 编号说明：Phase 71 的 ADR 是连续的——289（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`avgAccuracy` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改正确率定义：逐周期平均正确率取落入该周期的各场正确率原值的
均值，不是各场正确率原值的最大值，也不是周期内正确字数 / 字数
（那是 `accuracy`，见 ADR-257）；不由平均速度、字数或总耗时反推。
- 不改统计卡片与最近成绩表：平均正确率卡片、十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（正确率列为单场正确率，不设
平均正确率列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgAccuracy` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：平均耗时 / 击键数 / 错误率等分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
`tests/test_phase71_part1_profile_trend_avg_accuracy.py` 11 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、
Phase 63-part1、Phase 64-part1、Phase 69-part1、Phase 52/53/54/55/56/57/59/61/62/63/64
收口、Phase 65/66/67/68/69/70 收口、趋势图组件 + 整页 + 快照组合计 461 项
全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3764 通过 / 28 失败 / 6 错误；失败与错误节点 34 项与
基线 fail_after.txt 的 34 个节点逐项一致（含 FAILED / ERROR
状态逐项一致），新增失败为 0（通过数较 Phase 70-part2 全量
+11，恰为本轮新增的 11 项 part1 测试；本轮 34 个基线节点无一通过，
无“基线内节点本轮通过”的环境波动，见本轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase71_part1.txt`
与失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase71_part1.txt`）。

## 后续

- Phase 71-part1 完成；Phase 71 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度与平均峰值速度系列之外，有逐周期
平均正确率同口径系列：同字数同耗时同正确率不同各场正确率分布的两天
在趋势图平均正确率指标下不再同高。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均正确率当成逐周期正确率或把指标画错位置。
- 至此，个人中心趋势图十二指标（字数 / 总耗时 / 错误字数 /
正确字数 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策。
