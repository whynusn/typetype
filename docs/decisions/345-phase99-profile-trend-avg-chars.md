# ADR-345: Phase 99-part1——个人中心趋势图平均字数系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–98-part1 下发三十八指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时），
但趋势图仍没有平均字数指标：同总字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同正确字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数的
两天在趋势图上看不出平均字数的差别（例如两天各打 200 字、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为
50.0、峰值正确率同为 50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 100.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0，
一天两场单场字数为 100 与 100 字、一天四场单场字数均为 50 字，字数与平均耗时、峰值耗时、正确率、速度、最高速度、错误字、正确字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、平均键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数
三十柱同高，平均字数
100.0 与 50.0 仍需心算——前者单场平均打 100 字，后者单场平均打 50 字；场次 2 与 4、
总击键数 20 与 40、总修正次数 14 与 28、总退格次数 14 与 28、总标顶次数 14 与 28、平均错误字数 50.0 与 25.0、峰值错误字数 50.0 与 25.0、总耗时 160.0 与 320.0
亦不同，本轮测试将三十柱断言为
相同，只锁定平均字数的辨别）。
平均字数是周期内各场 charNum 原值的均值（字，单场字数，
见 ADR-253；单场 charNum 由历史记录直接落库，与总量 chars 同款落库原值口径，
见 ADR-253；与峰值耗时不同，峰值耗时由各场 time 原值取最大，见 ADR-343；与平均耗时不同，平均耗时由各场 time 原值取均值，见 ADR-341；与平均标顶次数同款均值口径，见 ADR-337）。
本轮：网关趋势四粒度逐周期新增
`avgChars`——周期内各场 charNum 原值的均值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
`chars`——`chars` 是各场 charNum 原值的和（int，见 ADR-253），
平均字数是各场字数的典型水平；与逐周期 `avgTime` 同款均值口径（见 ADR-341），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值——
与总量 `chars` 的守卫相同：总量亦用 `_safe_int` 累加（见 ADR-253），均值 × 场次恒等于总字数；
0.0 计入均值——charNum 记 0 是落库值本身（未产生字数的场），与总量同款
（见 ADR-253）；与平均标顶次数守卫同款（见 ADR-337）；
`_normalize_record` 已用 `_safe_int` 钳制 `charNum`，但 `_load_normalized`
不为趋势读取调用它——趋势循环读到的是原始记录，循环内的 `_safe_int` 守卫才是
真正守卫，本轮口径以循环内守卫为准；
新增各粒度 `char_counts` 收集列表（`daily_char_counts` / `hourly_char_counts` / `weekly_char_counts` / `monthly_char_counts`），
新增四处 `self._safe_int(r.get("charNum"))` 调用点（各粒度收集各一处，网关内该守卫调用由九处增至十三处）；
新增 `_mean_chars` 辅助函数（置于 `_max_time` 之后，与 `_mean_time` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十一项；`ProfileTrendChart` 指标切换补第三十九项“平均字数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 /
平均字数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均字数读逐周期 `avgChars`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 38`）、轴上限（平均字数走自己的
`max(5, ceil(max × 1.15))`，与平均耗时同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均字数刻度为一位小数
`"%.1f"`，`metricIndex === 38` 走 `"%.1f"` 分支，与平均耗时同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（平均字数系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值耗时，漏了
平均字数；本轮补上平均字数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `avgChars`：周期内各场 charNum 原值的
均值（字，单场字数，见 ADR-253；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值，与总量 `chars` 的
守卫相同——总量亦用 `_safe_int` 累加，见 ADR-253；
0 计入均值——charNum 记 0 是落库值本身，与总量同款，见 ADR-253；
均值取整 1 位小数——字数是均值量纲，与平均耗时同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期字数
`chars`——`chars` 是各场 charNum 原值的和（int，见 ADR-253），
平均字数是周期内各场字数的典型水平；
也不是峰值耗时本身——峰值耗时是周期内各场 time 原值的最大值，
平均字数是周期内各场 charNum 原值的均值；
与逐周期 `avgTime` 同款均值口径（见 ADR-341），仅字段不同；
新增各粒度 `char_counts` 列表（`daily_char_counts` / `hourly_char_counts` / `weekly_char_counts` / `monthly_char_counts`），新增四处 `self._safe_int(r.get("charNum"))` 调用点（各粒度收集各一处，网关内该守卫调用由九处增至十三处）；
新增 `_mean_chars` 辅助函数（置于 `_max_time` 之后，与 `_mean_time` 同口径，仅字段不同）；
均值 × 场次恒等于总字数（取整 1 位小数后至多差 0.05 × 场次，本轮测试锁定该界））
→ 趋势项键集恰四十一项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
→ 指标切换补第三十九项平均字数（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 /
平均字数，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均字数轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("平均字数")`，峰值耗时分支 `maxPeakTime` /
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
平均字数绘图值读逐周期 `avgChars` 原值、缺失以 0 兜底（末位 else 分支，不另设 `metricIndex === 38`）→
平均字数柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为四十一项（各补 `avgChars`，紧跟 `peakTime` 之后；10 处字典均为有记录桶，
其记录带 charNum 故均值非零——
`test_hourly_trend_aggregates_recent_24_hours_by_hour` 的两桶 12.5 / 7.0、
`test_daily_trend_keeps_recent_30_days_by_day` 的两桶 20.0 / 7.0、
`test_weekly_trend_aggregates_recent_12_iso_weeks` 的两桶 3.0 / 13.5、
`test_monthly_trend_aggregates_recent_12_months` 的两桶 3.0 / 13.5、
`test_daily_trend_sums_time_seconds_per_day` 的两桶 12.5 / 7.0——
其中前 8 处由演进脚本补的 0.0 手工改为实测均值（演进脚本的 R2 规则只会补 0.0，本轮属 R2 假设失效的手工修正，非演进脚本漏失；
注意这 8 处字典的 `peakTime` / `avgTime` 仍为 0.0：其记录带 charNum 但不带 time，
并非空桶——ADR-343 所称“8 处为空桶”实为 time 为空的桶，见本轮实测）；
sums 两处为补行非改值（该测试的字典断言按实测值 12.5 / 7.0 直接补入新行）；
其余无记录桶的 `avgChars` 0.0 正确，由新 part1 测试 `test_avg_chars_zero_when_no_records` 全粒度锁定，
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
`test_phase97_closure.py`、`test_phase98_closure.py`
的四粒度键集断言随键集演进为四十一项，刻度格式断言随三十九指标演进为
`metricIndex === 38` 走一位小数 `"%.1f"`，柱标签断言随三十九指标演进为
`metricIndex === 37` 峰值耗时、末位平均字数，轴上限链断言随三十九指标演进为
`metricIndex === 37` 峰值耗时显式分支、末位 else 平均字数；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为四十一项，
刻度格式与柱标签断言同款演进为三十九指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随三十九指标演进（`METRIC_LABELS`
末位补平均字数，顺序消息同步为三十九指标；其中 65/66/67/68/70 号
只含中文标签不含 avgChars 标识符，但其 METRIC_LABELS 末位“峰值耗时”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 98 的趋势图三十八指标原样不动”
注释同步为“Phase 99 的趋势图三十九指标原样不动”）；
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
`metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、平均字数为末位 else 分支、不另设 `metricIndex === 38`；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、末位 else 读逐周期 `avgChars` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、末位 else 为平均字数；其中 76 号的轴上限链断言同款演进为峰值耗时是 `metricIndex === 37` 显式分支、末位 else 平均字数，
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
`metricIndex === 34` 显式分支、峰值标顶是 `metricIndex === 35` 显式分支、平均耗时是 `metricIndex === 36` 显式分支、峰值耗时是 `metricIndex === 37` 显式分支、末位 else 为平均字数，
轴上限链断言同款演进为峰值耗时是 `metricIndex === 37` 显式分支、末位 else 平均字数；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他三十八分支断言仍锁 Phase 98 既定范围（平均字数之外三十八分支原样
不动），平均字数分支由本轮新测试覆盖；
`test_phase53_closure.py` 与 `test_phase57_closure.py` 的 `_safe_int` 守卫计数断言本轮不动——
`self._safe_int(r.get("wrongNum"))` 仍为十三处；`test_phase59_closure.py` 的
`self._safe_int(r.get("charNum"))` 守卫计数断言本轮演进遗漏：网关该守卫调用已由九处增至十三处
（各粒度 `char_counts` 收集各新增一处），该断言仍为 `== 9`，实测已红（`assert 13 == 9`），
本轮主流程已补遗修复（断言与注释同步为十三处，见实测验证节），不带红提交；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_forty_items_all_granularities`→
`test_trend_key_set_exactly_forty_one_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_forty_key_set`→
`test_all_four_granularities_carry_forty_one_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为四十一项（R12：diff 实测 75 处 `"avgChars"` 键补入，口径与 ADR-343 的 R12 相同：
演进的既有测试文件，不含网关文件 10 处与新 part1 文件）。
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
`test_metric_selector_has_thirty_eight_items…`→
`test_metric_selector_has_thirty_nine_items…`（19 处 `…_and_defaults_to_chars`、
15 处 `…_in_order`、4 处 `…_in_order_defaults_to_chars`；83 号为
`test_metric_selector_still_has_thirty_eight_items_in_order`→
`test_metric_selector_still_has_thirty_nine_items_in_order`）；绘图值 push 断言
未扩展——峰值耗时 push 与顺序断言仍成立（QML 仍含该分支与顺序），
平均字数 push（含 `else` 末位分支）与顺序由本轮新 part1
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
`test_other_thirty_seven_branches_unchanged`→
`test_other_thirty_eight_branches_unchanged`（收口为 `test_other_thirty_seven_metric_branches_unchanged`→
`test_other_thirty_eight_metric_branches_unchanged`），并补
`maxAvgChars` 轴上限断言（`property real maxAvgChars` /
`Math.max(5, Math.ceil(maxAvgChars * 1.15))`）——仅
88 号 part1、89 号 part1 与 89 号收口、90 号 part1 与 90 号收口、91 号 part1 与 91 号收口、92 号 part1、93 号 part1 与 93 号收口、94 号 part1 与 94 号收口、95 号 part1 与 95 号收口、96 号 part1 与 96 号收口、97 号 part1 与 97 号收口、98 号 part1 与 98 号收口、99 号 part1 的 other 测试含该锚点（其余 20 处 other 测试不设平均字数轴上限断言，
与既定范围一致，本轮未新增；R13：41 处趋势 other 测试中 21 处含锚点、20 处不含，新 part1 文件的 other 测试自带锚点）；
`test_phase98_closure.py` 的收口门禁 docstring 随演进为四十一键 / 三十九指标 /
其余三十八指标原样不动，`test_phase83_closure.py` 的“三十八指标 / 四十键原样不动”
同步为“三十九指标 / 四十一键原样不动”，`test_phase83_closure.py` 的键集测试改名
`test_trend_key_set_still_exactly_forty`→
`test_trend_key_set_still_exactly_forty_one`。
另 `test_phase89_closure.py`、`test_phase90_closure.py`、`test_phase91_closure.py`、`test_phase92_closure.py`、`test_phase93_closure.py`、`test_phase94_closure.py`、`test_phase95_closure.py`、`test_phase96_closure.py`、`test_phase97_closure.py` 与 `test_phase98_closure.py` 的
`test_*_bar_label_and_values` 定向补遗
（主演进脚本未覆盖的 chartValues 链残留，演进脚本的 special 规则已覆盖）：
绘图值否定断言 `"else if (metricIndex === 37)" not in code` 改为存在断言并加
`"else if (metricIndex === 38)" not in code`，补平均字数 push 存在断言与
峰值耗时→平均字数顺序断言；90–98 号收口另同步绘图值 4 行注释与刻度注释两行
（平均字数 else → 峰值耗时 37 为首行，峰值耗时仍为 37）；91–98 号收口另同步轴上限 5 行注释
（平均字数 else → 峰值耗时 37 为首行，峰值耗时仍为 37）。
- 不改单场速度与正确率口径：单场 speed 仍为单场内整场速度
（见 `SessionStat.speed`），单场正确率仍为单场正确字数占比（见 Phase 71）；
`metrics.py` 注册表不动——单场字数的 `history_key` 本就为
`charNum`，本轮只读趋势展示，不给历史记录补字段。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设平均字数列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgChars` 只进趋势图，不进快照与明细载体。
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

- 新文件 `tests/test_phase99_part1_profile_trend_avg_chars.py`：10/10 通过
（含判别例、非法值、键集四十一项、指标切换三十九项与架构提及断言；架构提及断言在
ADR-345 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + 网关 + `test_phase59_closure.py`）：47/47 通过。
- 更广组合（Phase 50–99 测试 + `test_typing_history_gateway.py`）：1711/1711 通过；较 Phase 98-part1 同口径
1678 增加 33，恰为本轮新增的 10 项 part1 测试与 Phase 98-part2 收口的 23 项收口测试。
- `ruff check`：84 个改动 `.py` 文件（83 个演进/网关/新 part1 文件 + 补遗修复的 `test_phase59_closure.py`）全部通过。
- `ruff format --check`：初检 45 个改动文件有偏差，其中 44 处为本轮新增、1 处既有；本轮已全部修复新增部分——
演进脚本追加的轴上限链字符串行丢了 12 空格缩进（`? Math.max(5, Math.ceil(maxPeakTime * 1.15))` 与
`: Math.max(5, Math.ceil(maxAvgChars * 1.15))` 两行贴到 0 列，与 Phase 98 的 R7 同款失误），以补遗脚本
`fixup_phase99_format.py` 按行首 0 列成对锚定修复 43 个文件（每文件断言恰 1 命中）；网关四处 `avgChars`
出项 / 收集调用未并为单行，以 `ruff format` 单独格式化网关文件修复（diff 仅此 8 处）；新 part1 文件一处
多余空行手工删除；复检仅剩 1 处，为 `test_phase88_part1_profile_trend_peak_key_accuracy.py`，与 HEAD 版的偏差逐行一致，属既有。
- 演进遗漏（本轮实测发现，已在本轮内补遗修复，不带红提交）：
`test_phase59_closure.py::TestGatewaySummaryCarriesTotalCorrectChars::test_total_correct_chars_shares_safe_int_guard_with_trend`
实测失败：`assert code.count('self._safe_int(r.get("charNum"))') == 9`，
实际为 13——网关新增四粒度 `char_counts` 收集各新增一处该守卫调用，
演进未同步该断言与注释（注释仍称“charNum 仍为九处”）；`wrongNum` 十三处断言
与 `record.get(...)` 各一处断言均不受影响。已修复为断言与注释同步为十三处，
只改该测试一处断言与一段注释，不碰网关；修复后目标组合 47/47 通过。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 98 一致。
- 全量两轮（`.venv/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4656 通过 / 26 失败 / 3 错误；
失败节点 29 项，两轮计数完全一致，第二轮节点集逐项比对全部落在 34 项基线 `fail_after_ids_norm.txt` 内，
新增失败 0（其中 5 项基线节点本轮通过，属既有环境抖动；第一轮输出只存了尾部 5 行，节点集未留存，
但两轮计数完全一致）；用例总数较 Phase 98-part2 全量 +10，恰为本轮新增的 10 项 part1 测试。

## 后续

- Phase 99-part1 完成；Phase 99 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数系列之外，有逐周期平均字数同口径系列：同总字数同平均耗时同峰值耗时同正确率
同速度同总错误字数同总修正次数同平均修正次数同峰值修正次数同平均错误字数同峰值错误字数同码长同打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同总标顶次数同总退格次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数的两天在趋势图平均字数指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均字数当成总字数或平均耗时或把指标画错位置。
- 至此，个人中心趋势图三十九指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
