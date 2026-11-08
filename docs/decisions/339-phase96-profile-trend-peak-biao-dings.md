# ADR-339: Phase 96-part1——个人中心趋势图峰值标顶次数系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–93-part1 下发三十五指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶），
但趋势图仍没有峰值标顶次数指标：同字数同耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同总修正次数同平均修正次数同峰值修正次数同总退格次数同平均退格次数同峰值退格次数同总标顶次数同平均标顶次数同平均错误字数同峰值错误字数的
两天在趋势图上看不出峰值标顶次数的差别（例如两天各打 200 字、周期正确率同为
50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为
50.0、峰值正确率同为 50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 100.0、总修正次数同为 14、平均修正次数同为 7.0、峰值修正次数同为 7.0、总退格次数同为 14、平均退格次数同为 7.0、峰值退格次数同为 7.0、总标顶次数同为 14、平均标顶次数同为 7.0、平均错误字数同为 50.0、峰值错误字数同为 50.0，
一天两场单场标顶次数均为 7、一天两场单场标顶次数分别为 14 与 0，字数与错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、平均键准、峰值键准、总修正次数、平均修正次数、峰值修正次数、总退格次数、平均退格次数、峰值退格次数、总标顶次数、平均标顶次数、平均错误字数、峰值错误字数
三十一柱同高，峰值标顶次数
7.0 与 14.0 仍需心算——后者单场最多按 14.0 次标顶键，前者单场最多按 7.0 次标顶键）。
峰值标顶次数是周期内各场 biaoDingCount 原值的最大值（次，单场标顶次数，
见 `metrics.py` 注册表“标顶”，`history_key` 为 `biaoDingCount`；
单场 biaoDingCount 由历史记录直接落库，与总标顶次数同款落库原值口径，见 ADR-295；与平均标顶次数不同，平均标顶次数由各场
biaoDingCount 原值取均值，见 ADR-337；与峰值退格次数不同，峰值退格次数由各场 backspaceCount
原值取最大，见 ADR-335）。本轮：网关趋势四粒度逐周期新增
`peakBiaoDings`——周期内各场 biaoDingCount 原值的最大值，取整 1 位小数；
无有效场的周期为 0.0，不由字数、总击键数、总修正次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
`biaoDings`——`biaoDings` 是各场 biaoDingCount 原值的和（见 ADR-295），
峰值标顶次数是各场标顶次数的最坏水平；与逐周期 `peakBackspaces`
同款峰值口径（见 ADR-335），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0，不影响最大值——
与总量 `biaoDings` 的守卫不同：总量用 `isinstance ≥ 0` 守卫跳过非法场（见 ADR-295），峰值计入钳制后的 0；
0.0 不影响最大值——biaoDingCount 记 0 是落库值本身（未按标顶键的场），与峰值退格同款
（见 ADR-335）；与平均标顶次数守卫同款（见 ADR-337）；
`_normalize_record` 已用 `_safe_int` 钳制 `biaoDingCount`，但 `_load_normalized`
不为趋势读取调用它——趋势循环读到的是原始记录，循环内的 `_safe_int` 守卫才是
真正守卫，本轮口径以循环内守卫为准；
复用 Phase 95 已收集的各粒度 `biao_ding_counts` 列表，不新增收集；
新增 `_max_biao_dings` 辅助函数（置于 `_mean_biao_dings` 之后，与 `_max_corrections` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
三十八项；`ProfileTrendChart` 指标切换补第三十六项“峰值标顶”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均标顶 / 峰值标顶，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值标顶读逐周期 `peakBiaoDings`
原值，缺失以 0 兜底）、轴上限（峰值标顶走自己的
`max(5, ceil(max × 1.15))`，与峰值修正同款轴底 5、计数峰值量纲，无 100 封顶）、刻度格式（峰值标顶刻度为一位小数
`"%.1f"`，与峰值修正同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（峰值标顶系列用主色 `primaryColor`——计数峰值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均标顶次数，漏了
峰值标顶次数；本轮补上峰值标顶次数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `peakBiaoDings`：周期内各场 biaoDingCount 原值的
最大值（次，单场标顶次数，见 `metrics.py` 注册表“标顶”，`history_key`
为 `biaoDingCount`；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0，不影响最大值，与总量 `biaoDings` 的
`isinstance ≥ 0` 守卫不同——总量跳过非法场，峰值计入钳制后的 0，见 ADR-295；
0 计入收集但不影响最大值——biaoDingCount 记 0 是落库值本身，与峰值退格同款，见 ADR-335；
最大值取整 1 位小数——标顶次数是计数峰值量纲，与峰值修正同款 1 位小数；
无有效场的周期为 0.0，不由字数、总击键数、总修正次数、总标顶次数或平均标顶次数反推，不是逐周期总标顶次数
`biaoDings`——`biaoDings` 是各场 biaoDingCount 原值的和（见 ADR-295），
峰值标顶次数是周期内单场标顶次数的最坏水平；
也不是平均标顶次数本身——平均标顶次数是周期内各场 biaoDingCount 原值的均值，
峰值标顶次数是周期内各场 biaoDingCount 原值的最大值；
与逐周期 `peakBackspaces` 同款峰值口径（见 ADR-335），仅字段不同；
复用 Phase 95 已收集的各粒度 `biao_ding_counts` 列表，不新增收集；
0 场不拉低峰值——与平均标顶次数不同，见 ADR-337；
峰值 ≥ 均值、峰值 ≤ 总量（单场全为 0 的周期除外，峰值 0.0 ≤ 总量 0，本轮测试锁定该界））
→ 趋势项键集恰三十八项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
→ 指标切换补第三十六项峰值标顶（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 /
峰值标顶，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
峰值标顶轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("峰值标顶")`，平均标顶分支 `maxAvgBiaoDings` /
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
峰值标顶绘图值读逐周期 `peakBiaoDings` 原值、缺失以 0 兜底 →
峰值标顶柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为三十八项（各补 `peakBiaoDings: 0.0`，紧跟
`"avgBiaoDings": 0.0,` 之后；本轮 10 处 `_record` 均不带 biaoDingCount 字段，
故新键值均为 0.0——演进脚本的 R2 规则只匹配 `"avgBiaoDings": 0.0,` 行，
本轮 10 处全为 0.0 形态，无需手工补值）；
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
`test_phase95_closure.py`
的四粒度键集断言随键集演进为三十八项，刻度格式断言随三十六指标演进为
`metricIndex === 35` 走一位小数 `"%.1f"`，柱标签断言随三十六指标演进为
`metricIndex === 34` 平均标顶、末位峰值标顶，轴上限链断言随三十六指标演进为
`metricIndex === 34` 平均标顶显式分支、末位峰值标顶；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为三十八项，
刻度格式与柱标签断言同款演进为三十六指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随三十六指标演进（`METRIC_LABELS`
末位补峰值标顶，顺序消息同步为三十六指标；其中 65/66/67/68/70 号
只含中文标签不含 peakBiaoDings 标识符，但其 METRIC_LABELS 末位“平均标顶”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 95 的趋势图三十五指标原样不动”
注释同步为“Phase 96 的趋势图三十六指标原样不动”）；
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
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是 `metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、末位 else 为峰值标顶；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是 `metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、末位 else 读逐周期 `peakBiaoDings` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是 `metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、末位 else 为峰值标顶；其中 76 号的轴上限链断言同款演进为末位 else 峰值标顶，
73/74/75 号不设轴上限链断言（与 Phase 82 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是 `metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、平均标顶是
`metricIndex === 34` 显式分支、末位 else 为峰值标顶，
轴上限链断言同款演进为末位 else 峰值标顶；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他三十五分支断言仍锁 Phase 95 既定范围（峰值标顶之外三十五分支原样
不动），峰值标顶分支由本轮新测试覆盖；
`test_phase53_closure.py`、`test_phase57_closure.py` 与
`test_phase59_closure.py` 的 `_safe_int` 守卫计数断言本轮不动——峰值标顶次数
复用 biaoDingCount 收集，不新增 wrongNum 收集，
`self._safe_int(r.get("wrongNum"))` 仍为十三处（`charNum` 仍为九处）；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_thirty_seven_items_all_granularities`→
`test_trend_key_set_exactly_thirty_eight_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_thirty_seven_key_set`→
`test_all_four_granularities_carry_thirty_eight_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为三十八项（R12：61 处，其中 11 处为换行形
`...avgBiaoDings}` 换行 `三十七项；`——Phase 95 的 R12 第二对用
字面反斜杠-n 匹配真实换行致 0 处匹配而静默漏失，本轮用真实换行
匹配，一并补 peakBiaoDings 并升为三十八项，
属迟到的 Phase 95 演进修复，非本轮新增范围）。
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、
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
`test_phase94_part1_profile_trend_peak_backspaces.py` 与
`test_phase95_part1_profile_trend_avg_biao_dings.py` 的指标切换测试改名
`test_metric_selector_has_thirty_five_items…`→
`test_metric_selector_has_thirty_six_items…`（83 号为
`test_metric_selector_still_has_thirty_five_items_in_order`→
`test_metric_selector_still_has_thirty_six_items_in_order`）；绘图值 push 断言
未扩展——平均标顶 push 与顺序断言仍成立（QML 仍含该分支与顺序），
峰值标顶 push（含 `else` 末位分支）与顺序由本轮新 part1
测试覆盖；
`test_phase78_closure.py`、`test_phase79_closure.py`、
`test_phase80_closure.py`、`test_phase81_closure.py`、
`test_phase82_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、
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
`test_phase94_part1_profile_trend_peak_backspaces.py` 与
`test_phase95_part1_profile_trend_avg_biao_dings.py` 的 other 测试改名
`test_other_thirty_four_branches_unchanged`→
`test_other_thirty_five_branches_unchanged`（收口为 `test_other_thirty_four_metric_branches_unchanged`→
`test_other_thirty_five_metric_branches_unchanged`），并补
`maxPeakBiaoDings` 轴上限断言（`property real maxPeakBiaoDings` /
`Math.max(5, Math.ceil(maxPeakBiaoDings * 1.15))`）——仅
88 号 part1、89 号 part1 与 89 号收口、90 号 part1 与 90 号收口、91 号 part1 与 91 号收口、92 号 part1、93 号 part1 与 93 号收口、94 号 part1 与 94 号收口、95 号 part1 与 95 号收口的 other 测试含该锚点（其余 20 处 other 测试不设峰值标顶轴上限断言，
与既定范围一致，本轮未新增）；
`test_phase95_closure.py` 的收口门禁 docstring 随演进为三十八键 / 三十六指标 /
其余三十五指标原样不动，`test_phase83_closure.py` 的“三十五指标 / 三十七键原样不动”
同步为“三十六指标 / 三十八键原样不动”，`test_phase83_closure.py` 的键集测试改名
`test_trend_key_set_still_exactly_thirty_seven`→
`test_trend_key_set_still_exactly_thirty_eight`。
另 `test_phase89_closure.py`、`test_phase90_closure.py`、`test_phase91_closure.py`、`test_phase92_closure.py`、`test_phase93_closure.py`、`test_phase94_closure.py` 与 `test_phase95_closure.py` 的
`test_*_bar_label_and_values` 定向补遗
（主演进脚本未覆盖的 chartValues 链残留，演进脚本的 special 规则已覆盖）：
绘图值否定断言 `"else if (metricIndex === 34)" not in code` 改为存在断言并加
`"else if (metricIndex === 35)" not in code`，补峰值标顶 push 存在断言与
平均标顶→峰值标顶顺序断言；90–95 号收口另同步绘图值 4 行注释与刻度注释两行
（峰值标顶 35 → 平均标顶 34 为首行，平均标顶仍为 34）；91–95 号收口另同步轴上限 5 行注释
（峰值标顶 35 → 平均标顶 34 为首行，平均标顶仍为 34）。
- 不改单场速度与正确率口径：单场 speed 仍为单场内整场速度
（见 `SessionStat.speed`），单场正确率仍为单场正确字数占比（见 Phase 71）；
`metrics.py` 注册表不动——单场标顶次数的 `history_key` 本就为
`biaoDingCount`，本轮只读趋势展示，不给历史记录补字段。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设峰值标顶列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `peakBiaoDings` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：平均耗时 / 击键数分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；多设备水位同步真正的卡点是口径未定：现有水位是每行最后一次
导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义；
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase96_part1_profile_trend_peak_biao_dings.py`：10/10 通过
（含判别例、非法值、键集三十八项、指标切换三十六项与架构提及断言；架构提及断言在
ADR-339 与 ARCHITECTURE.md 落地后转绿）。
- 目标组合（Phase 90–96 part1 + 各收口 + `test_typing_history_gateway.py`）：220/220 通过。
- 更广组合（Phase 50–96 测试）：1600/1600 通过；较 Phase 95-part1 的 1567 增加 33，
恰为 Phase 95 收口 23 项与本轮 part1 10 项。
- `ruff check`：1 处错误，为 `test_phase83_closure.py` 的 I001（import 排序），
在 HEAD 上同样存在，本轮未动其 import 块，属既有；
`ruff format --check`：1 处偏差，为 `test_phase88_part1_profile_trend_peak_key_accuracy.py`，
在 HEAD 上同样存在，属既有；其余 76 个改动文件均已格式化。
演进脚本两处漏失均已修复：R7 轴上限链后两行缩进丢失（0 列，与 Phase 95 同款失误），
已以补遗脚本 `evolve_phase96_fixup.py` 修复 37 个文件（断言各 37 命中）；
补遗脚本的旧串未锚定行首，子串匹配误将本轮新文件已正确的 12 空格行叠为 24 空格，
已手工改回 12 空格（教训见 `~/AGENTS.md`：行首模式须以前导换行锚定）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 95 一致。
- 全量两轮（`hidden_files/venv-typetype/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4552 通过 / 28 失败 / 6 错误；
失败节点 34 项，两轮完全一致，全部落在 34 项基线 `fail_after_ids_norm.txt` 内，
新增失败 0；用例总数较 Phase 95-part2 全量 +10，恰为本轮新增的 10 项 part1 测试；
本轮 34 项基线节点两轮全红（Phase 95-part2 时为 29 项红，5 项 `ui_probe` 抖动节点
当时通过），属既有环境抖动，非本轮回归。

## 后续

- Phase 96-part1 完成；Phase 96 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数系列之外，有逐周期峰值标顶次数同口径系列：同字数同耗时同正确率
同速度同总错误字数同总修正次数同平均修正次数同峰值修正次数同平均错误字数同峰值错误字数同码长同打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同总标顶次数同总退格次数同平均退格次数同峰值退格次数同平均标顶次数的两天在趋势图峰值标顶指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值标顶次数当成总标顶次数或平均标顶次数或把指标画错位置。
- 至此，个人中心趋势图三十六指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
