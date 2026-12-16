# ADR-343: Phase 98-part1——个人中心趋势图峰值耗时系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–97-part1 下发三十七指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时），
但趋势图仍没有峰值耗时指标：同字数同总耗时同正确率同速度同最高速度同总错误字数同正确字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均耗时的
两天在趋势图上看不出峰值耗时的差别（例如两天各打 200 字、总耗时同为
160.0、周期正确率同为 50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为
50.0、峰值正确率同为 50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 100.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均耗时同为 80.0，
一天两场单场耗时为 100.0 与 60.0 秒、一天两场单场耗时均为 80.0 秒，字数与总耗时、正确率、速度、最高速度、错误字、正确字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、平均键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时
三十柱同高，峰值耗时
100.0 与 80.0 仍需心算——前者单场最长打 100.0 秒，后者单场最长打 80.0 秒；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、平均错误字数 50.0 与 50.0、峰值错误字数 50.0 与 50.0
亦相同）。
峰值耗时是周期内各场 time 原值的最大值（秒，单场耗时，
见 ADR-251 总耗时口径；与平均耗时不同，平均耗时由各场 time 原值取均值，见 ADR-341；与峰值标顶次数不同，峰值标顶次数由各场 biaoDingCount
原值取最大，见 ADR-339；与峰值退格次数同款峰值口径，见 ADR-335）。
本轮：网关趋势四粒度逐周期新增
`peakTime`——周期内各场 time 原值的最大值，取整 1 位小数；
无有效场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
峰值耗时是各场耗时的最坏水平；与逐周期 `peakBiaoDings`
同款峰值口径（见 ADR-339），仅字段不同；缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入峰值——
与总量 `timeSeconds` 的守卫相同：总量亦用 `_safe_time_seconds` 累加（见 ADR-251），0.0 不影响最大值；
峰值 ≥ 均值且峰值 ≤ 总量（最大值不小于均值、不大于总量，峰值 × 场次 ≥ 总耗时）；
0.0 计入峰值——time 记 0 是落库值本身（未产生耗时的场），与总耗时同款
（见 ADR-251）；与峰值标顶次数守卫同款（见 ADR-339）；
`_normalize_record` 已用 `_safe_time_seconds` 钳制 `time`，但 `_load_normalized`
不为趋势读取调用它——趋势循环读到的是原始记录，循环内的 `_safe_time_seconds` 守卫才是
真正守卫，本轮口径以循环内守卫为准；
复用 Phase 97 已收集的各粒度 `times` 收集列表（`daily_times` / `hourly_times` / `weekly_times` / `monthly_times`），
不新增收集、不新增 `_safe_time_seconds(r.get("time"))` 调用点；
新增 `_max_time` 辅助函数（置于 `_mean_time` 之后，与 `_max_biao_dings` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十项；`ProfileTrendChart` 指标切换补第三十八项“峰值耗时”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 /
峰值耗时，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值耗时读逐周期 `peakTime`
原值，缺失以 0 兜底）、轴上限（峰值耗时走自己的
`max(5, ceil(max × 1.15))`，与峰值标顶同款轴底 5、计数峰值量纲，无 100 封顶）、刻度格式（峰值耗时刻度为一位小数
`"%.1f"`，与峰值标顶同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（峰值耗时系列用主色 `primaryColor`——计数峰值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均耗时，漏了
峰值耗时；本轮补上峰值耗时一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `peakTime`：周期内各场 time 原值的
最大值（秒，单场耗时，见 ADR-251；缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入峰值，与总量 `timeSeconds` 的
守卫相同——总量亦用 `_safe_time_seconds` 累加，见 ADR-251；
0 计入收集——time 记 0 是落库值本身，与总耗时同款，见 ADR-251；
最大值取整 1 位小数——耗时是计数峰值量纲，与峰值标顶同款 1 位小数；
无有效场的周期为 0.0，不由字数、总击键数、总修正次数、总标顶次数或平均标顶次数反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
峰值耗时是周期内各场耗时的最坏水平；
也不是平均耗时本身——平均耗时是周期内各场 time 原值的均值，
峰值耗时是周期内各场 time 原值的最大值；
与逐周期 `peakBiaoDings` 同款峰值口径（见 ADR-339），仅字段不同；
复用 Phase 97 已收集的各粒度 `times` 列表（`daily_times` / `hourly_times` / `weekly_times` / `monthly_times`），不新增收集、不新增 `_safe_time_seconds(r.get("time"))` 调用点；
新增 `_max_time` 辅助函数（置于 `_mean_time` 之后，与 `_max_biao_dings` 同口径，仅字段不同）；
峰值 ≥ 均值且峰值 ≤ 总量（最大值不小于均值、不大于总量，峰值 × 场次 ≥ 总耗时，本轮测试锁定该界））
→ 趋势项键集恰四十项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
→ 指标切换补第三十八项峰值耗时（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 /
峰值耗时，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
峰值耗时轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("峰值耗时")`，平均耗时分支 `maxAvgTime` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、峰值标顶分支 `maxPeakBiaoDings` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、平均标顶分支 `maxAvgBiaoDings` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、峰值退格分支 `maxPeakBackspaces` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、平均退格分支 `maxAvgBackspaces` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、峰值修正分支 `maxPeakCorrections` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、平均修正分支 `maxAvgCorrections` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、峰值错字分支 `maxPeakErrorChars` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、平均错字分支 `maxAvgErrorChars` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、峰值键准分支 `maxPeakKeyAccuracy` /
`min(100, max(5, ceil(max × 1.15)))` /
`"%.1f"`、峰值打词率分支 `maxPeakWordTypingRate` /
`min(100, max(5, ceil(max × 1.15)))` /
`"%.1f"`、峰值正确率分支 `maxPeakAccuracy` /
`min(100, max(5, ceil(max × 1.15)))` /
`"%.1f"`、峰值有效速度分支 `maxPeakEffectiveSpeed` /
`max(10, ceil(max × 1.15))` /
`"%.1f"`、平均有效速度分支 `maxAvgEffectiveSpeed` /
`max(10, ceil(max × 1.15))` /
`"%.1f"`、平均击键分支 `maxAvgKeyStroke` /
`max(10, ceil(max × 1.15))` /
`"%.1f"`、平均峰值击键分支 `maxAvgPeakKeyStroke` /
`max(10, ceil(max × 1.15))` /
`"%.1f"`、峰值击键分支 `maxPeakKeyStroke` /
`max(10, ceil(max × 1.15))` /
`"%.1f"`、平均峰值码长分支 `maxAvgPeakCodeLength` /
`max(5, ceil(max × 1.15))` /
`"%.2f"`、峰值码长分支 `maxPeakCodeLength` /
`max(5, ceil(max × 1.15))` /
`"%.2f"`、平均打词率分支 `maxAvgWordTypingRate` /
`min(100, max(5, ceil(max × 1.15)))` /
`"%.1f"`、平均码长分支 `maxAvgCodeLength` /
`max(5, ceil(max × 1.15))` /
`"%.2f"`、
总标顶次数分支 `maxBiaoDings` /
`"%d"`、总退格次数分支 `maxBackspaces` / `"%d"`、
总修正次数分支 `maxCorrections` / `"%d"`、
总击键数分支 `maxKeyStrokes` / `"%d"`、
字数分支 `maxChars` / `"%d"`、耗时分支 `maxTimeSeconds` /
`"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` /
`"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"`、场次
分支 `maxSessions` / `"%d"`、最高速度分支 `maxMaxSpeed` /
`"%.1f"`、键准分支 `maxKeyAccuracy` / `"%.1f"`、峰值速度分支 `maxPeakSpeed` / `"%.1f"`、平均峰值速度分支 `maxAvgPeakSpeed` / `"%.1f"` 与平均正确率
分支 `maxAvgAccuracy` / `"%.1f"` 原样不动 →
峰值耗时绘图值读逐周期 `peakTime` 原值、缺失以 0 兜底 →
峰值耗时柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为四十项（各补 `peakTime`，紧跟 `avgTime` 之后；其中 8 处为空桶，值为 0.0；
`test_daily_trend_sums_time_seconds_per_day` 的两只有记录日期桶需手工补实测峰值——
2026-07-08 两场 300.0 / 125.55 秒峰值 300.0，2026-07-09 单场 1800.0 秒峰值 1800.0——
演进脚本的 R2 规则只会补 0.0，本轮属 R2 假设失效的手工修正，非演进脚本漏失）；
`test_phase52_part1_profile_trend_time.py`、
`test_phase53_part1_profile_trend_error_chars.py`、
`test_phase54_part1_profile_trend_correct_chars.py`、
`test_phase55_part1_profile_trend_accuracy.py`、
`test_phase56_part1_profile_trend_speed.py`、
`test_phase61_part1_profile_trend_sessions.py`、
`test_phase62_part1_profile_trend_max_speed.py`、
`test_phase63_part1_profile_trend_key_accuracy.py`、
`test_phase64_part1_profile_trend_peak_speed.py`、
`test_phase69_part1_profile_trend_avg_peak_speed.py` 与
`test_phase71_part1_profile_trend_avg_accuracy.py`、
`test_phase72_part1_profile_trend_key_strokes.py`、
`test_phase73_part1_profile_trend_corrections.py`、
`test_phase74_part1_profile_trend_backspaces.py`、
`test_phase75_part1_profile_trend_biao_dings.py`、
`test_phase76_part1_profile_trend_avg_code_length.py`、
`test_phase77_part1_profile_trend_avg_word_typing_rate.py`、
`test_phase78_part1_profile_trend_peak_code_length.py`、
`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py`、
`test_phase85_part1_profile_trend_peak_effective_speed.py`、
`test_phase86_part1_profile_trend_peak_accuracy.py` 与
`test_phase87_part1_profile_trend_peak_word_typing_rate.py`、
`test_phase88_part1_profile_trend_peak_key_accuracy.py`、
`test_phase89_part1_profile_trend_avg_error_chars.py`、
`test_phase90_part1_profile_trend_peak_error_chars.py`、
`test_phase91_part1_profile_trend_avg_corrections.py`、
`test_phase92_part1_profile_trend_peak_corrections.py`、
`test_phase93_part1_profile_trend_avg_backspaces.py`、
`test_phase94_part1_profile_trend_peak_backspaces.py`、
`test_phase95_part1_profile_trend_avg_biao_dings.py`、
`test_phase96_part1_profile_trend_peak_biao_dings.py`、
`test_phase97_part1_profile_trend_avg_time.py`、
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`、
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py`、`test_phase78_closure.py`、
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py` 与
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、
`test_phase94_closure.py`、
`test_phase95_closure.py`、`test_phase96_closure.py`、
`test_phase97_closure.py`
的四粒度键集断言随键集演进为四十项，刻度格式断言随三十八指标演进为
`metricIndex === 37` 走一位小数 `"%.1f"`，柱标签断言随三十八指标演进为
`metricIndex === 35` 峰值标顶、末位峰值耗时，轴上限链断言随三十八指标演进为
`metricIndex === 35` 峰值标顶显式分支、末位峰值耗时；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为四十项，
刻度格式与柱标签断言同款演进为三十八指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随三十八指标演进（`METRIC_LABELS`
末位补峰值耗时，顺序消息同步为三十八指标；其中 65/66/67/68/70 号
只含中文标签不含 peakTime 标识符，但其 METRIC_LABELS 末位“峰值标顶”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 97 的趋势图三十七指标原样不动”
注释同步为“Phase 98 的趋势图三十八指标原样不动”）；
`test_phase64_part1_profile_trend_peak_speed.py`、
`test_phase69_part1_profile_trend_avg_peak_speed.py`、
`test_phase69_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase74_part1_profile_trend_backspaces.py`、
`test_phase75_closure.py`、`test_phase75_part1_profile_trend_biao_dings.py`、
`test_phase76_closure.py`、`test_phase76_part1_profile_trend_avg_code_length.py`、
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的分支枚举注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、末位 else 为峰值耗时；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、末位 else 读逐周期 `peakTime` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、末位 else 为峰值耗时；其中 76 号的轴上限链断言同款演进为平均耗时是 `metricIndex === 36` 显式分支、末位 else 峰值耗时，
73/74/75 号不设轴上限链断言（与 Phase 82 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、末位 else 为峰值耗时，
轴上限链断言同款演进为平均耗时是 `metricIndex === 36` 显式分支、末位 else 峰值耗时；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他三十七分支断言仍锁 Phase 97 既定范围（峰值耗时之外三十七分支原样
不动），峰值耗时分支由本轮新测试覆盖；
`test_phase53_closure.py`、`test_phase57_closure.py` 与
`test_phase59_closure.py` 的 `_safe_int` 守卫计数断言本轮不动——峰值耗时复用 Phase 97 已收集的 times 列表，不新增 wrongNum 收集，
`self._safe_int(r.get("wrongNum"))` 仍为十三处（`charNum` 仍为九处）；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_thirty_nine_items_all_granularities`→
`test_trend_key_set_exactly_forty_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_thirty_nine_key_set`→
`test_all_four_granularities_carry_forty_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为四十项（R12：diff 实测 73 处 `"peakTime"` 键补入）。
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、`test_phase94_closure.py`、
`test_phase95_closure.py`、`test_phase96_closure.py`、
`test_phase97_closure.py`、
`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py`、
`test_phase85_part1_profile_trend_peak_effective_speed.py`、
`test_phase86_part1_profile_trend_peak_accuracy.py`、
`test_phase87_part1_profile_trend_peak_word_typing_rate.py` 与
`test_phase88_part1_profile_trend_peak_key_accuracy.py`、
`test_phase89_part1_profile_trend_avg_error_chars.py`、
`test_phase90_part1_profile_trend_peak_error_chars.py`、
`test_phase91_part1_profile_trend_avg_corrections.py`、
`test_phase92_part1_profile_trend_peak_corrections.py`、
`test_phase93_part1_profile_trend_avg_backspaces.py`、
`test_phase94_part1_profile_trend_peak_backspaces.py`、
`test_phase95_part1_profile_trend_avg_biao_dings.py` 与
`test_phase96_part1_profile_trend_peak_biao_dings.py` 的指标切换测试改名
`test_metric_selector_has_thirty_seven_items…`→
`test_metric_selector_has_thirty_eight_items…`（83 号为
`test_metric_selector_still_has_thirty_seven_items_in_order`→
`test_metric_selector_still_has_thirty_eight_items_in_order`）；绘图值 push 断言
未扩展——峰值标顶 push 与顺序断言仍成立（QML 仍含该分支与顺序），
峰值耗时 push（含 `else` 末位分支）与顺序由本轮新 part1
测试覆盖；
`test_phase78_closure.py`、`test_phase79_closure.py`、
`test_phase80_closure.py`、`test_phase81_closure.py`、
`test_phase82_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、`test_phase94_closure.py`、
`test_phase95_closure.py`、`test_phase96_closure.py`、
`test_phase78_part1_profile_trend_peak_code_length.py`、
`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py`、
`test_phase85_part1_profile_trend_peak_effective_speed.py`、
`test_phase86_part1_profile_trend_peak_accuracy.py`、
`test_phase87_part1_profile_trend_peak_word_typing_rate.py` 与
`test_phase88_part1_profile_trend_peak_key_accuracy.py`、
`test_phase89_part1_profile_trend_avg_error_chars.py`、
`test_phase90_part1_profile_trend_peak_error_chars.py`、
`test_phase91_part1_profile_trend_avg_corrections.py`、
`test_phase92_part1_profile_trend_peak_corrections.py`、
`test_phase93_part1_profile_trend_avg_backspaces.py`、
`test_phase94_part1_profile_trend_peak_backspaces.py`、
`test_phase95_part1_profile_trend_avg_biao_dings.py` 与
`test_phase96_part1_profile_trend_peak_biao_dings.py` 的 other 测试改名
`test_other_thirty_five_branches_unchanged`→
`test_other_thirty_seven_branches_unchanged`（收口为 `test_other_thirty_five_metric_branches_unchanged`→
`test_other_thirty_seven_metric_branches_unchanged`），并补
`maxPeakTime` 轴上限断言（`property real maxPeakTime` /
`Math.max(5, Math.ceil(maxPeakTime * 1.15))`）——仅
88 号 part1、89 号 part1 与 89 号收口、90 号 part1 与 90 号收口、91 号 part1 与 91 号收口、92 号 part1、93 号 part1 与 93 号收口、94 号 part1 与 94 号收口、95 号 part1 与 95 号收口、96 号 part1 与 96 号收口、97 号 part1 与 97 号收口的 other 测试含该锚点（其余 21 处 other 测试不设峰值耗时轴上限断言，
与既定范围一致，本轮未新增）；
`test_phase97_closure.py` 的收口门禁 docstring 随演进为四十键 / 三十八指标 /
其余三十七指标原样不动，`test_phase83_closure.py` 的“三十七指标 / 三十八键原样不动”
同步为“三十八指标 / 四十键原样不动”，`test_phase83_closure.py` 的键集测试改名
`test_trend_key_set_still_exactly_thirty_nine`→
`test_trend_key_set_still_exactly_forty`。
另 `test_phase90_closure.py`、`test_phase91_closure.py`、`test_phase92_closure.py`、`test_phase93_closure.py`、`test_phase94_closure.py`、`test_phase95_closure.py`、`test_phase96_closure.py` 与 `test_phase97_closure.py` 的
`test_*_bar_label_and_values` 定向补遗
（主演进脚本未覆盖的 chartValues 链残留，演进脚本的 special 规则已覆盖）：
绘图值否定断言 `"else if (metricIndex === 36)" not in code` 改为存在断言并加
`"else if (metricIndex === 37)" not in code`，补峰值耗时 push 存在断言与
平均耗时→峰值耗时顺序断言；90–97 号收口另同步绘图值 4 行注释与刻度注释两行
（峰值耗时 37 → 平均耗时 36 为首行，平均耗时仍为 36）；91–97 号收口另同步轴上限 5 行注释
（峰值耗时 37 → 平均耗时 36 为首行，平均耗时仍为 36）。
- 不改单场速度与正确率口径：单场 speed 仍为单场内整场速度
（见 `SessionStat.speed`），单场正确率仍为单场正确字数占比（见 Phase 71）；
`metrics.py` 注册表不动——单场耗时的 `history_key` 本就为
`time`，本轮只读趋势展示，不给历史记录补字段。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设峰值耗时列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `peakTime` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：峰值耗时 / 击键数分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；多设备水位同步真正的卡点是口径未定：现有水位是每行最后一次
导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义；
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase98_part1_profile_trend_peak_time.py`：10/10 通过
（含判别例、非法值、键集四十项、指标切换三十八项与架构提及断言；架构提及断言在
ADR-343 与 ARCHITECTURE.md 落地后转绿）。
- 目标组合（Phase 90–98 part1 + 各收口 + `test_typing_history_gateway.py`）：286/286 通过。
- 更广组合（Phase 50–98 测试 + `test_typing_history_gateway.py`）：1678/1678 通过；较 HEAD 同口径
1668（临时 worktree 实测 e666423）增加 10，恰为本轮新增的 10 项 part1 测试（Phase 97-part2 小结所记
1656 为不含网关文件的口径，网关文件恰 12 项）。
- `ruff check`：81 个改动 `.py` 文件全部通过；
`ruff format --check`：1 处偏差，为 `test_phase88_part1_profile_trend_peak_key_accuracy.py`，
与 HEAD 版的偏差逐行一致，属既有；其余 80 个改动文件均已格式化。
演进脚本两处问题均已修复：R14 三条旧串仍为 Phase 96 旧文致 0 命中，
已以补遗脚本 `evolve_phase98_fixup.py` 按 Phase 97 形状尾形替换修复 94 处
（分支枚举 20、绘图值 23、轴上限 50，另 96 号 part1 遗留轴注释 1 处）；
R7 轴上限链后两行缩进丢失（0 列，与 Phase 95/96/97 同款失误），
已以补遗脚本 `evolve_phase98_fixup2.py` 修复 41 个文件（断言各 41 命中，旧串以实换行锚定行首，
本轮新文件已正确的 12 空格行未被重复缩进为 24 空格）；
R2 的 0.0 假设在 `test_daily_trend_sums_time_seconds_per_day` 失效
（该测试的记录带非零 time），已手工补实测峰值 300.0 / 1800.0。
另 ADR-343 生成复核抓出变换漏失 5 处（背景节被全局替换误伤、决策节键集缺 avgTime、
R2 段“紧跟 avgTime”被误改、T1 新文“均值”未受哨兵保护、决策节“典型水平”应为“最坏水平”），
均已在生成脚本中修正并重新生成、逐项复核通过。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 97 一致。
- 全量两轮（`.venv/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4623 通过 / 26 失败 / 3 错误；
失败节点 29 项，两轮完全一致，全部落在 34 项基线 `fail_after_ids_norm.txt` 内，
新增失败 0；用例总数较 Phase 97-part2 全量 +10，恰为本轮新增的 10 项 part1 测试；
本轮 29 项基线节点两轮全红（Phase 97-part2 时亦为 29 项红，5 项 `ui_probe` 抖动节点
当时通过），属既有环境抖动，非本轮回归。

## 后续

- Phase 98-part1 完成；Phase 98 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时系列之外，有逐周期峰值耗时同口径系列：同字数同总耗时同正确率
同速度同总错误字数同总修正次数同平均修正次数同峰值修正次数同平均错误字数同峰值错误字数同码长同打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同总标顶次数同总退格次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均耗时的两天在趋势图峰值耗时指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值耗时当成总耗时或平均耗时或把指标画错位置。
- 至此，个人中心趋势图三十八指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
