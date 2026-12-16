# ADR-347: Phase 100-part1——个人中心趋势图峰值字数系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–99-part1 下发三十九指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数），
但趋势图仍没有峰值字数指标：同总字数同平均字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同正确字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均错误字数同峰值错误字数同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同峰值打词率同键准同峰值键准的
两天在趋势图上看不出峰值字数的差别（例如两天各打 160 字、总耗时同为
160.0、周期正确率同为 37.5、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均错误字数同为 50.0、峰值错误字数同为 50.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均耗时同为 80.0、峰值耗时同为 80.0、平均字数同为 80.0，
一天两场单场字数为 100 与 60 字、一天两场单场字数均为 80 字，字数与总耗时、正确率、速度、最高速度、错误字、正确字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均错误字数、峰值错误字数、平均字数
三十柱同高，峰值字数
100.0 与 80.0 仍需心算——前者单场最多打 100 字，后者单场最多打 80 字；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14
亦相同，本轮测试将三十柱断言为
相同，只锁定峰值字数的辨别；平均正确率、平均有效速度与峰值正确率三柱不同（33.3 与 37.5、33.3 与 37.5、50.0 与 37.5）——
单场正确率由单场 charNum 与 wrongNum 派生，charNum 不同则单场正确率不同，本测试如实断言其实测值，不强求同高）。
峰值字数是周期内各场 charNum 原值的最大值（字，单场字数，
见 ADR-253；单场 charNum 由历史记录直接落库，与总量 chars 同款落库原值口径，
见 ADR-253；与平均字数不同，平均字数由各场 charNum 原值取均值，见 ADR-345；与峰值错误字数同款峰值口径，见 ADR-327；与峰值耗时同款峰值口径，见 ADR-343）。
本轮：网关趋势四粒度逐周期新增
`peakChars`——周期内各场 charNum 原值的最大值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
`chars`——`chars` 是各场 charNum 原值的和（int，见 ADR-253），
峰值字数是周期内各场字数的最高水平；与逐周期 `peakTime` 同款峰值口径（见 ADR-343），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值——
与总量 `chars` 的守卫相同：总量亦用 `_safe_int` 累加（见 ADR-253），0.0 不影响最大值；
复用 Phase 99 已收集的各粒度 `char_counts` 列表
（`daily_char_counts` / `hourly_char_counts` / `weekly_char_counts` / `monthly_char_counts`），
不新增收集、不新增 `_safe_int(r.get("charNum"))` 调用点（网关内该守卫调用仍为十三处）；
新增 `_max_chars` 辅助函数（置于 `_mean_chars` 之后，与 `_max_time` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十二项；`ProfileTrendChart` 指标切换补第四十项“峰值字数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 /
峰值字数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值字数读逐周期 `peakChars`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 39`）、轴上限（峰值字数走自己的
`max(5, ceil(max × 1.15))`，与峰值错字同款轴底 5、计数峰值量纲，无 100 封顶）、刻度格式（峰值字数刻度为一位小数
`"%.1f"`，`metricIndex === 39` 走 `"%.1f"` 分支，与峰值错字同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（峰值字数系列用主色 `primaryColor`——计数峰值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均字数，漏了
峰值字数；本轮补上峰值字数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `peakChars`：周期内各场 charNum 原值的
最大值（字，单场字数，见 ADR-253；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值，与总量 `chars` 的
守卫相同——总量亦用 `_safe_int` 累加，见 ADR-253；
0.0 不影响最大值——charNum 记 0 是落库值本身，与总量同款，见 ADR-253；
最大值取整 1 位小数——字数是计数峰值量纲，与峰值错字同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
`chars`——`chars` 是各场 charNum 原值的和（int，见 ADR-253），
峰值字数是周期内单场字数的最高水平；
也不是平均字数本身——平均字数是周期内各场 charNum 原值的均值，
峰值字数是周期内各场 charNum 原值的最大值；
与逐周期 `peakTime` 同款峰值口径（见 ADR-343），仅字段不同；
复用 Phase 99 已收集的各粒度 `char_counts` 列表，不新增收集、不新增
`_safe_int(r.get("charNum"))` 调用点（仍为十三处）；
新增 `_max_chars` 辅助函数（置于 `_mean_chars` 之后，与 `_max_time` 同口径，仅字段不同）；
峰值字数恒 ≥ 平均字数、恒 ≤ 周期字数总量（本轮测试锁定该界））
→ 趋势项键集恰四十二项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
→ 指标切换补第四十项峰值字数（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 /
峰值字数，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
峰值字数轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("峰值字数")`，平均字数分支 `maxAvgChars` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、峰值耗时分支 `maxPeakTime` /
`max(5, ceil(max × 1.15))` /
`"%.1f"`、平均耗时分支 `maxAvgTime` /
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
峰值字数绘图值读逐周期 `peakChars` 原值、缺失以 0 兜底（末位 else 分支，不另设 `metricIndex === 39`）→
峰值字数柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为四十二项（各补 `peakChars`，紧跟 `avgChars` 之后；10 处字典均为有记录桶，
其记录带 charNum 故峰值非零——
`test_hourly_trend_aggregates_recent_24_hours_by_hour` 的两桶 20.0 / 7.0、
`test_daily_trend_keeps_recent_30_days_by_day` 的两桶 20.0 / 7.0、
`test_weekly_trend_aggregates_recent_12_iso_weeks` 的两桶 3.0 / 20.0、
`test_monthly_trend_aggregates_recent_12_months` 的两桶 3.0 / 20.0、
`test_daily_trend_sums_time_seconds_per_day` 的两桶 20.0 / 7.0——
其中前 8 处由演进脚本补的 0.0 手工改为实测峰值（演进脚本的 R2 规则只会补 0.0，本轮属 R2 假设失效的手工修正，非演进脚本漏失；
注意这 8 处字典的 `peakTime` / `avgTime` 仍为 0.0：其记录带 charNum 但不带 time，
并非空桶——ADR-345 所称“8 处为空桶”实为 time 为空的桶，见本轮实测）；
sums 两处为补行非改值（该测试的字典断言按实测值 20.0 / 7.0 直接补入新行）；
其余无记录桶的 `peakChars` 0.0 正确，由新 part1 测试 `test_peak_chars_zero_when_no_records` 全粒度锁定，
本轮 10 处字典断言只覆盖有记录桶）；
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
`test_phase98_part1_profile_trend_peak_time.py`、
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
`test_phase97_closure.py`、`test_phase98_closure.py`、
`test_phase99_closure.py`
的四粒度键集断言随键集演进为四十二项，刻度格式断言随四十指标演进为
`metricIndex === 39` 走一位小数 `"%.1f"`，柱标签断言随四十指标演进为
`metricIndex === 38` 平均字数、末位峰值字数，轴上限链断言随四十指标演进为
`metricIndex === 38` 平均字数显式分支、末位 else 峰值字数；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为四十二项，
刻度格式与柱标签断言同款演进为四十指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随四十指标演进（`METRIC_LABELS`
末位补峰值字数，顺序消息同步为四十指标；其中 65/66/67/68/70 号
只含中文标签不含 peakChars 标识符，但其 METRIC_LABELS 末位“平均字数”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 99 的趋势图三十九指标原样不动”
注释同步为“Phase 100 的趋势图四十指标原样不动”）；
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
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是
`metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、平均字数是
`metricIndex === 38` 显式分支、峰值字数为末位 else 分支、不另设 `metricIndex === 39`；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是
`metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、平均字数是
`metricIndex === 38` 显式分支、末位 else 读逐周期 `peakChars` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是
`metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、平均字数是
`metricIndex === 38` 显式分支、末位 else 为峰值字数；其中 76 号的轴上限链断言同款演进为平均字数是 `metricIndex === 38` 显式分支、末位 else 峰值字数，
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
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是
`metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、平均字数是
`metricIndex === 38` 显式分支、末位 else 为峰值字数，
轴上限链断言同款演进为平均字数是 `metricIndex === 38` 显式分支、末位 else 峰值字数；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他三十九分支断言仍锁 Phase 99 既定范围（峰值字数之外三十九分支原样
不动），峰值字数分支由本轮新测试覆盖；
`test_phase53_closure.py` 与 `test_phase57_closure.py` 的 `_safe_int` 守卫计数断言本轮不动——
`self._safe_int(r.get("wrongNum"))` 仍为十三处；`test_phase59_closure.py` 的
`self._safe_int(r.get("charNum"))` 守卫计数断言本轮亦不动——
网关该守卫调用仍为十三处（本轮复用收集列表，未新增调用点）；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_forty_one_items_all_granularities`→
`test_trend_key_set_exactly_forty_two_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_forty_one_key_set`→
`test_all_four_granularities_carry_forty_two_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为四十二项（R12：diff 实测 77 处 `"peakChars"` 键补入既有测试文件，口径与 ADR-345 的 R12 相同：
演进的既有测试文件，不含网关文件 10 处与新 part1 文件 38 处）。
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、`test_phase94_closure.py`、
`test_phase95_closure.py`、`test_phase96_closure.py`、
`test_phase97_closure.py`、`test_phase98_closure.py`、
`test_phase99_closure.py`、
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
`test_phase95_part1_profile_trend_avg_biao_dings.py`、
`test_phase96_part1_profile_trend_peak_biao_dings.py`、
`test_phase97_part1_profile_trend_avg_time.py` 与
`test_phase98_part1_profile_trend_peak_time.py` 的指标切换测试改名
`test_metric_selector_has_thirty_nine_items…`→
`test_metric_selector_has_forty_items…`（20 处 `…_and_defaults_to_chars`、
16 处 `…_in_order`、4 处 `…_in_order_defaults_to_chars`；83 号为
`test_metric_selector_still_has_thirty_nine_items_in_order`→
`test_metric_selector_still_has_forty_items_in_order`）；绘图值 push 断言
未扩展——平均字数 push 与顺序断言仍成立（QML 仍含该分支与顺序），
峰值字数 push（含 `else` 末位分支）与顺序由本轮新 part1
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
`test_phase97_closure.py`、`test_phase98_closure.py`、
`test_phase99_closure.py`、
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
`test_phase95_part1_profile_trend_avg_biao_dings.py`、
`test_phase96_part1_profile_trend_avg_biao_dings.py`、
`test_phase97_part1_profile_trend_avg_time.py` 与
`test_phase98_part1_profile_trend_peak_time.py` 的 other 测试改名
`test_other_thirty_eight_branches_unchanged`→
`test_other_thirty_nine_branches_unchanged`（收口为 `test_other_thirty_eight_metric_branches_unchanged`→
`test_other_thirty_nine_metric_branches_unchanged`），并补
`maxPeakChars` 轴上限断言（`property real maxPeakChars` /
`Math.max(5, Math.ceil(maxPeakChars * 1.15))`）——仅
88 号 part1、89 号 part1 与 89 号收口、90 号 part1 与 90 号收口、91 号 part1 与 91 号收口、92 号 part1、93 号 part1 与 93 号收口、94 号 part1 与 94 号收口、95 号 part1 与 95 号收口、96 号 part1 与 96 号收口、97 号 part1 与 97 号收口、98 号 part1 与 98 号收口、99 号 part1 与 99 号收口的 other 测试含该锚点（其余 20 处 other 测试不设峰值字数轴上限断言，
与既定范围一致，本轮未新增；R13：43 处趋势 other 测试中 23 处含锚点、20 处不含，新 part1 文件的 other 测试自带锚点；另 76 号收口、77 号收口与 77 号 part1 的轴上限断言含 `maxPeakChars` 锚点但其 other 测试不以该名命名）；
`test_phase99_closure.py` 的收口门禁 docstring 随演进为四十二键 / 四十指标 /
其余三十九指标原样不动，`test_phase83_closure.py` 的“三十九指标 / 四十一键原样不动”
同步为“四十指标 / 四十二键原样不动”，`test_phase83_closure.py` 的键集测试改名
`test_trend_key_set_still_exactly_forty_one`→
`test_trend_key_set_still_exactly_forty_two`。
另 `test_phase90_closure.py`、`test_phase91_closure.py`、`test_phase92_closure.py`、`test_phase93_closure.py`、`test_phase94_closure.py`、`test_phase95_closure.py`、`test_phase96_closure.py`、`test_phase97_closure.py`、`test_phase98_closure.py` 与 `test_phase99_closure.py` 的
`test_*_bar_label_and_values` 定向补遗
（主演进脚本未覆盖的 chartValues 链残留，演进脚本的 special 规则已覆盖）：
柱标签链断言与轴上限链断言同步为平均字数是 `metricIndex === 38` 显式分支、末位 else 为峰值字数
（轴上限末位 `Math.max(5, Math.ceil(maxPeakChars * 1.15))`）；刻度格式断言的 `"%.1f"` 列表补 `metricIndex === 39`；
绘图值否定断言 `"else if (metricIndex === 38)" not in code` 改为存在断言并加
`"else if (metricIndex === 39)" not in code`；注释同步为轴上限注释（峰值字数走自己的 `max(5, ceil(max × 1.15))`、与峰值错字同款轴底 5、计数峰值量纲、无 100 封顶；平均字数仍为 38 显式分支）、刻度注释（峰值字数 39 一位小数；平均字数仍为 38）与分支枚举长注释（平均字数为 `metricIndex === 38` 显式分支、末位 else 为峰值字数）。
峰值字数 push 存在断言与顺序断言本轮未补入这 10 处测试——峰值字数 push（含 `else` 末位分支）与顺序由本轮新 part1
测试覆盖。
- 不改单场速度与正确率口径：单场 speed 仍为单场内整场速度
（见 `SessionStat.speed`），单场正确率仍为单场正确字数占比（见 Phase 71）；
`metrics.py` 注册表不动——单场字数的 `history_key` 本就为
`charNum`，本轮只读趋势展示，不给历史记录补字段。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设峰值字数列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `peakChars` 只进趋势图，不进快照与明细载体。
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

- 新文件 `tests/test_phase100_part1_profile_trend_peak_chars.py`：10/10 通过
（含判别例、非法值、键集四十二项、指标切换四十项与架构提及断言；架构提及断言在
ADR-347 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + 网关）：22/22 通过。
- 更广组合（Phase 50–100 测试 + `test_typing_history_gateway.py`）：1744/1744 通过；较 Phase 99-part1 同口径
1711 增加 33，恰为本轮新增的 10 项 part1 测试与 Phase 99-part2 收口的 23 项收口测试。
- `ruff check`：85 个改动 `.py` 文件（84 个已跟踪演进/网关文件 + 新 part1 文件）全部通过。
- `ruff format --check`：85 个改动文件仅 1 处偏差，为 `test_phase88_part1_profile_trend_peak_key_accuracy.py`，与 HEAD 版的偏差逐行一致，属既有（Phase 99-part1 已确认），本轮新增部分零偏差。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 99 一致。
- 全量两轮（`.venv/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4689 通过 / 26 失败 / 3 错误；
失败节点 29 项，两轮节点集完全一致，逐项比对全部落在 34 项基线 `fail_after.txt` 内，
新增失败 0（其中 5 项基线节点两轮均通过，属既有环境抖动）；用例总数较 Phase 99-part2 全量 +10，恰为本轮新增的 10 项 part1 测试。

## 后续

- Phase 100-part1 完成；Phase 100 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数系列之外，有逐周期峰值字数同口径系列：同总字数同平均耗时同峰值耗时同正确率
同速度同总错误字数同总修正次数同平均修正次数同峰值修正次数同平均错误字数同峰值错误字数同码长同打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同总标顶次数同总退格次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数的两天在趋势图峰值字数指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值字数当成总字数或平均字数或把指标画错位置。
- 至此，个人中心趋势图四十指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
