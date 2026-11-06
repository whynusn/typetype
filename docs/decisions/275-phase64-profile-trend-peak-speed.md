# ADR-275: Phase 64-part1——个人中心趋势图场内峰值速度系列

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

个人中心趋势图已在 Phase 62-part1 下发逐周期最高速度
（`maxSpeed`——周期内各场 `speed` 原值的最大值），最近成绩表亦有单场
速度列，但趋势图仍没有场内峰值速度指标：同字数同平均速度同最高速度
的两天在趋势图上看不出单场内瞬时峰值的差别（例如两天各打 100 字、
平均速度与最高速度同为 60，一天两场 `peakSpeed` 120 与 150、一天一场
90，最高速度两柱同高，峰值仍需心算）。记录本身已有 `peakSpeed` 字段
（单场内的峰值速度 `ctx.peaks.speed`，`metrics.py` 以
`history_key="peakSpeed"` 落库，`_normalize_record` 以 `_safe_float`
归一化），`get_summary()` 的 `max_speed` 与趋势的 `maxSpeed` 均明确
不是它（见 ADR-271：`maxSpeed` 是各场 `speed` 原值的最大值，不是记录
`peakSpeed` 场内峰值的最大值）。
本轮：网关趋势四粒度逐周期新增 `peakSpeed`——周期内各场 `peakSpeed`
原值的最大值，取整 1 位小数；无有效峰值的周期为 0.0，不由字数或总耗时
反推，与 `get_summary()` 的 `max_speed` 不同口径（摘要最高速度即
全部记录 `speed` 的最大值；趋势峰值速度即逐周期 `peakSpeed` 的最大值；
不是最高速度 `maxSpeed`——`maxSpeed` 是各场 `speed` 原值的最大值，
`peakSpeed` 是单场内的峰值速度）；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed}`
十二项；`ProfileTrendChart` 指标切换补第十项“峰值速度”（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度，
缺省字数，纯展示切换、不调桥接）→ 同一柱状图按指标切换：绘图值
（峰值速度读逐周期 `peakSpeed` 原值，缺失以 0 兜底）、轴上限（峰值速度
走自己的 `max(10, ceil(max × 1.15))`，与速度、最高速度同款轴底 10、
无 100 上限）、刻度格式（峰值速度刻度为一位小数 `"%.1f"`，与耗时、
正确率、速度、最高速度与键准同款）、柱标签（字数 / 耗时 / 错误字 /
正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度）与柱色
（峰值速度系列用主色 `primaryColor`——速率量纲，不另设专色；错误字仍用
警示色，正确字仍用成功色，字数 / 耗时 / 正确率 / 速度 / 场次 /
最高速度 / 键准仍用主色）。
既有行为不动：范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按
period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState
文案、图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。

## 决策

- 网关趋势四粒度逐周期新增 `peakSpeed`：周期内各场 `peakSpeed` 原值
的最大值（float，取整 1 位小数；缺失 / 非法 / 负值不计入，与最高速度
同款守卫；无有效峰值的周期为 0.0，不由字数或总耗时反推，不是最高速度
`maxSpeed`——`maxSpeed` 是各场 `speed` 原值的最大值，`peakSpeed` 是
单场内的峰值速度 `ctx.peaks.speed`，见 `metrics.py`）
→ 趋势项键集恰十二项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed}`
→ 指标切换补第十项峰值速度（字数 / 耗时 / 错误字 / 正确字 / 正确率 /
速度 / 场次 / 最高速度 / 键准 / 峰值速度，缺省字数、纯展示切换，
`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
峰值速度轴上限走自己的
`max(10, ceil(maxPeakSpeed * 1.15))`、刻度 `"%.1f"`、
柱标签 `qsTr("峰值速度")`，字数分支 `maxChars` / `"%d"`、耗时
分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` / `"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"`、场次
分支 `maxSessions` / `"%d"`、最高速度分支 `maxMaxSpeed` / `"%.1f"`
与键准分支 `maxKeyAccuracy` / `"%.1f"` 原样不动 →
峰值速度绘图值读逐周期 `peakSpeed` 原值、缺失以 0 兜底 →
峰值速度柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用成功色，
字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片九卡与最近成绩表八列、
设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为十二项（含 `peakSpeed`，无峰值记录
时为 0.0）；
`test_phase52_part1_profile_trend_time.py`、
`test_phase53_part1_profile_trend_error_chars.py`、
`test_phase54_part1_profile_trend_correct_chars.py`、
`test_phase55_part1_profile_trend_accuracy.py`、
`test_phase56_part1_profile_trend_speed.py`、
`test_phase61_part1_profile_trend_sessions.py`、
`test_phase62_part1_profile_trend_max_speed.py`、
`test_phase63_part1_profile_trend_key_accuracy.py` 与
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`
的四粒度键集断言随键集演进为十二项，刻度格式断言随十指标演进为
`metricIndex === 9` 走一位小数，柱标签断言随十指标演进为
`metricIndex === 8` 键准、末位峰值速度；
`test_phase61_closure.py`、`test_phase62_closure.py` 与
`test_phase63_closure.py` 的指标顺序断言随十指标演进；
`test_phase62_part1_profile_trend_max_speed.py` 与
`test_phase63_part1_profile_trend_key_accuracy.py` 的末位 else 注释随
演进修正为键准是 `metricIndex === 8` 显式分支、末位 else 为峰值速度。
- 附带修复（既有问题，本轮改动文件内顺手修掉，非放宽）：
`typing_history_gateway.py` 的 `Callable` 导入自 `typing` 触发 ruff
UP035（`pristine` 基线同错，与本轮改动无关，`git stash` 验证），
已按 ruff 自动修复改为 `collections.abc` 导入并整理导入顺序；
改动后该文件 ruff check / format 全过。
- 编号说明：Phase 64 的 ADR 是连续的——275（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`peakSpeed` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改峰值定义：逐周期场内峰值速度取落入该周期的各场 `peakSpeed`
原值的最大值，不是各场 `speed` 原值的最大值（那是 `maxSpeed`，
见 ADR-271）；不由平均速度、字数或总耗时反推。
- 不改统计卡片与最近成绩表：最高速度卡片、九卡顺序、
取值与列数判定不动；最近成绩表八列不动（速度列为单场速度，
不设峰值速度列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `peakSpeed` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：平均耗时 / 击键数 / 错误率等分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
`tests/test_phase64_part1_profile_trend_peak_speed.py` 11 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、
Phase 63-part1、Phase 52/53/54/55/56/61/62/63
收口、趋势图组件 + 整页 + 快照组合计 248 项全过；改动文件 ruff check /
format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3536 通过 / 28 失败 / 6 错误；失败与错误节点 34 项
与基线 fail_after.txt 34 个节点逐项一致，新增失败为 0
（通过数较 Phase 63-part2 全量 +11，恰为本轮新增的 11 项 part1
测试；失败节点仍为既有环境性失败，见本轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase64_part1.txt`）。

## 后续

- Phase 64-part1 完成；Phase 64 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度与平均键准系列之外，有逐周期场内峰值速度同口径系列：同字数
同平均速度同最高速度不同峰值的两天在趋势图峰值速度指标下不再同高。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值速度当成最高速度或把指标画错位置。
- 至此，个人中心趋势图十指标（字数 / 总耗时 / 错误字数 /
正确字数 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度）均已
下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
