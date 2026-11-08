# ADR-337: Phase 95-part1——个人中心趋势图平均标顶次数系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–94-part1 下发三十四指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格），
但趋势图仍没有平均标顶次数指标：同字数同耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数的
两天在趋势图上看不出平均标顶次数的差别（例如两天各打 200 字、周期正确率同为
50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为
50.0、峰值正确率同为 50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 100.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0，
一天两场单场标顶次数均为 7、一天四场单场标顶次数均为 14，字数与错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、平均键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数
二十七柱同高，平均标顶次数
7.0 与 14.0 仍需心算——前者单场平均按 7.0 次标顶键，后者单场平均按 14.0 次标顶键；场次 2 与 4、
总标顶次数 14 与 56、总修正次数 14 与 28、总退格次数 14 与 28、平均错误字数 50.0 与 25.0、峰值错误字数 50.0 与 25.0
亦不同，本轮测试不将六者断言为
相同，只锁定平均标顶次数的辨别）。
平均标顶次数是周期内各场 biaoDingCount 原值的均值（次，单场标顶次数，
见 `metrics.py` 注册表“标顶”，`history_key` 为 `biaoDingCount`；
单场 biaoDingCount 由历史记录直接落库，与总标顶次数同款落库原值口径，
见 ADR-295；与总标顶次数不同，总标顶次数由各场
biaoDingCount 原值求和，见 ADR-295；与平均修正次数不同，平均修正次数由各场
correctionCount 原值取均值，见 ADR-329；与平均退格次数不同，平均退格次数由各场
backspaceCount 原值取均值，见 ADR-333）。本轮：网关趋势四粒度逐周期新增
`avgBiaoDings`——周期内各场 biaoDingCount 原值的均值，取整 1 位小数；
无有效场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数
`biaoDings`——`biaoDings` 是各场 biaoDingCount 原值的和（见 ADR-295），
平均标顶次数是各场标顶次数的典型水平；与逐周期 `avgCorrections`
同款均值口径（见 ADR-329），仅字段不同；与逐周期 `avgErrorChars`
同款均值口径（见 ADR-325），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入分母——
与总量 `biaoDings` 的守卫不同：总量用 `isinstance ≥ 0` 守卫跳过非法场（见 ADR-295），均值用 `_safe_int` 钳制为 0 计入分母；
0.0 计入均值——biaoDingCount 记 0 是落库值本身（未标顶的场），与平均错字同款
（见 ADR-325）；与平均修正次数守卫同款（见 ADR-329）；
`_normalize_record` 已用 `_safe_int` 钳制 `biaoDingCount`，但 `_load_normalized`
不为趋势读取调用它——趋势循环读到的是原始记录，循环内的 `_safe_int` 守卫才是
真正守卫，本轮口径以循环内守卫为准；
新增各粒度 `*_biao_ding_counts` 收集列表（四粒度各一处 `_safe_int(r.get("biaoDingCount"))`，
此前趋势循环内为 0 处；`_safe_int(r.get("backspaceCount"))` 仍为四处，与 ADR-335 一致；
`_safe_int(r.get("correctionCount"))` 仍为四处；`_safe_int(r.get("wrongNum"))` 仍为十三处）；
新增 `_mean_biao_dings` 辅助函数（置于 `_max_backspaces` 之后，与 `_mean_backspaces` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
三十七项；`ProfileTrendChart` 指标切换补第三十五项“平均标顶”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 /
平均标顶，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均标顶读逐周期 `avgBiaoDings`
原值，缺失以 0 兜底）、轴上限（平均标顶走自己的
`max(5, ceil(max × 1.15))`，与平均退格同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均标顶刻度为一位小数
`"%.1f"`，与平均退格同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（平均标顶系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值退格次数，漏了
平均标顶次数；本轮补上平均标顶次数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `avgBiaoDings`：周期内各场 biaoDingCount 原值的
均值（次，单场标顶次数，见 `metrics.py` 注册表“标顶”，`history_key`
为 `biaoDingCount`；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入分母，与总量 `biaoDings` 的
`isinstance ≥ 0` 守卫不同——总量跳过非法场，均值计入钳制后的 0，见 ADR-295；
0 计入均值——biaoDingCount 记 0 是落库值本身，与平均错字同款，见 ADR-325；
均值取整 1 位小数——标顶次数是计数均值量纲，与平均退格同款 1 位小数；
无有效场的周期为 0.0，不由字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数
`biaoDings`——`biaoDings` 是各场 biaoDingCount 原值的和（见 ADR-295），平均标顶次数是
周期内各场 biaoDingCount 原值的均值；
也不是平均修正次数本身——平均修正次数是周期内各场 correctionCount 原值的均值，
平均标顶次数是周期内各场 biaoDingCount 原值的均值；
与逐周期 `avgCorrections` 同款均值口径（见 ADR-329），仅字段不同；
新增各粒度 `*_biao_ding_counts` 收集列表（四粒度各一处 `_safe_int(r.get("biaoDingCount"))`）；
0 场拉低均值——与峰值退格次数不同，见 ADR-335；
均值 × 场次恒等于总量（取整 1 位小数后至多差 0.05 × 场次，本轮测试锁定该界））
→ 趋势项键集恰三十七项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
→ 指标切换补第三十五项平均标顶（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 /
平均标顶，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均标顶轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("平均标顶")`，峰值退格分支 `maxPeakBackspaces` /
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
平均标顶绘图值读逐周期 `avgBiaoDings` 原值、缺失以 0 兜底 →
平均标顶柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为三十七项（各补 `avgBiaoDings: 0.0`，紧跟
`"biaoDings": 0,` 之后；本轮 10 处 `_record` 均不带 biaoDingCount 字段，
故新键值均为 0.0——演进脚本的 R2 规则只匹配 `"biaoDings": 0,` 行，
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
`test_phase93_closure.py`、`test_phase94_closure.py`
的四粒度键集断言随键集演进为三十七项（R1：67 处键集成员行补
`avgBiaoDings`，紧跟 `"biaoDings",` 之后；R4：41 处演进注释补
Phase 95 两行），刻度格式断言随三十五指标演进为
`metricIndex === 34` 走一位小数 `"%.1f"`（R5：67 处），柱标签断言随三十五指标演进为
`metricIndex === 33` 峰值退格、末位平均标顶（R6：66 处），轴上限链断言随三十五指标演进为
`metricIndex === 33` 峰值退格显式分支、末位平均标顶（R7：35 处）；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为三十七项，
刻度格式与柱标签断言同款演进为三十五指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随三十五指标演进（`METRIC_LABELS`
末位补平均标顶，R3：34 处；顺序消息同步为三十五指标，R8：34 处；
其中 65/66/67/68/70 号
只含中文标签不含 avgBiaoDings 标识符，但其 METRIC_LABELS 末位“峰值退格”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 94 的趋势图三十四指标原样不动”
注释同步为“Phase 95 的趋势图三十五指标原样不动”，R10：5 处）；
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
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、末位 else 为平均标顶（R14：83 处）；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、末位 else 读逐周期 `avgBiaoDings` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、末位 else 为平均标顶；其中 76 号的轴上限链断言同款演进为末位 else 平均标顶，
73/74/75 号不设轴上限链断言（与 Phase 82 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、平均错字是
`metricIndex === 28` 显式分支、峰值错字是 `metricIndex === 29` 显式分支、平均修正是
`metricIndex === 30` 显式分支、峰值修正是 `metricIndex === 31` 显式分支、平均退格是
`metricIndex === 32` 显式分支、峰值退格是 `metricIndex === 33` 显式分支、末位 else 为平均标顶，
轴上限链断言同款演进为末位 else 平均标顶；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他三十四分支断言仍锁 Phase 94 既定范围（平均标顶之外三十四分支原样
不动），平均标顶分支由本轮新测试覆盖；
`test_phase53_closure.py`、`test_phase57_closure.py` 与
`test_phase59_closure.py` 的 `_safe_int` 守卫计数断言本轮不动——平均标顶次数
新增 biaoDingCount 收集，不新增 wrongNum 收集，
`self._safe_int(r.get("wrongNum"))` 仍为十三处（`charNum` 仍为九处）；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_thirty_six_items_all_granularities`→
`test_trend_key_set_exactly_thirty_seven_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_thirty_six_key_set`→
`test_all_four_granularities_carry_thirty_seven_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为三十七项（R12：57 处，其中 11 处为换行形
`...avgBackspaces}` 换行 `三十五项；`——Phase 94 的 R12 第二对用
字面反斜杠-n 匹配真实换行致 0 处匹配而静默漏失，本轮用真实换行
匹配，一并补 peakBackspaces 与 avgBiaoDings 并升为三十七项，
属迟到的 Phase 94 演进修复，非本轮新增范围）；
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、`test_phase94_closure.py`、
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
`test_phase94_part1_profile_trend_peak_backspaces.py` 的指标切换测试改名
`test_metric_selector_has_thirty_four_items…`→
`test_metric_selector_has_thirty_five_items…`（83 号为
`test_metric_selector_still_has_thirty_four_items_in_order`→
`test_metric_selector_still_has_thirty_five_items_in_order`）；绘图值 push 断言
未扩展——峰值退格 push 与顺序断言仍成立（QML 仍含该分支与顺序），
平均标顶 push（含 `else` 末位分支）与顺序由本轮新 part1
测试覆盖；
`test_phase78_closure.py`、`test_phase79_closure.py`、
`test_phase80_closure.py`、`test_phase81_closure.py`、
`test_phase82_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py`、`test_phase94_closure.py`、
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
`test_phase94_part1_profile_trend_peak_backspaces.py` 的 other 测试改名
`test_other_thirty_three_branches_unchanged`→
`test_other_thirty_four_branches_unchanged`，其中 11 个文件的 other 测试
含 maxPeakBackspaces 对、由 R13 补 maxAvgBiaoDings 对；其余 20 个文件的
other 测试止于更早指标（各文件创建时的 era 快照，78–88 号止于峰值打词率
及之前、92 号止于平均修正），按既定模式不动；`test_phase94_closure.py`
的 other 测试止于 maxAvgBackspaces 对（Phase 94 演进脚本跳过全部
test_phase94* 文件致其漏补 maxPeakBackspaces 对），由补遗脚本
evolve_phase95_fixup.py 补 maxPeakBackspaces 对与 maxAvgBiaoDings 对；
`test_phase94_part1_profile_trend_peak_backspaces.py` 的 else-if 断言由
通用 marker 规则演进为 `else if (metricIndex === 33)` 在 code、
`else if (metricIndex === 34)` 不在 code；
`test_phase89_closure.py`、`test_phase90_closure.py`、
`test_phase91_closure.py`、`test_phase92_closure.py`、
`test_phase93_closure.py` 与 `test_phase94_closure.py` 六收口文件的
bar_label_and_values 测试：`else if (metricIndex === 33)` 由不在 code
改为在 code、补 `else if (metricIndex === 34)` 不在 code，push 断言补
avgBiaoDings、顺序断言补 peakBackspaces < avgBiaoDings；其中 90–94 号
绘图值与刻度注释、91–94 号轴上限注释同款演进为末位 else 平均标顶。

## 验证

- 新文件 `tests/test_phase95_part1_profile_trend_avg_biao_dings.py`：10/10 通过
  （`QT_QPA_PLATFORM=offscreen`，`LD_LIBRARY_PATH=…/qtlibs`，项目 `.venv`）。
- 目标组合（Phase 90–95 part1 + 各收口 + `test_typing_history_gateway.py`）：187/187 通过。
- 更广组合（Phase 50–95 测试）：1567/1567 通过。
- `ruff check`：自有改动文件全部通过；`ruff format --check`：仅
  `tests/test_phase88_part1_profile_trend_peak_key_accuracy.py` 一处为 HEAD 既有偏差，
  其余 73 个改动文件全部通过。演进中另发现并修复一处本轮引入的格式问题：
  R7 轴上限链后两行缩进丢失（0 列，见 ADR-337 演进节补遗 2），已以
  `evolve_phase95_fixup2.py` 修复 35 个文件（断言各 35 命中）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与既有基线一致）。
- 全量套件两轮（2026-11-09）：均为 **4524 通过 / 26 失败 / 3 错误**，
  较 Phase 94-part2 基线（4514 通过 / 26 失败 / 3 错误）恰增 10 通过；
  两轮失败节点 ID 完全一致，29 个失败节点全部落在
  `hidden_files/fail_after.txt` 34 项基线内，**新增失败 0**；
  同样 5 个基线 ui_probe 节点本轮通过（环境抖动，与往轮一致）。
  失败集逐项比对方法：`grep ^(FAILED|ERROR)` 去前缀后与
  `fail_after_ids_norm.txt` 做 `comm`。

## 后果

- 个人中心趋势图指标增至三十五项，键集增至三十七项；其余三十四指标与
十二卡 / 十列 / 设置页按日趋势 / 成绩文本原样不动。
- 平均标顶次数与总标顶次数、平均修正次数、平均退格次数的口径区分已由
鉴别例锁定；均值 × 场次恒等于总量（取整 1 位小数后至多差 0.05 × 场次）。
- 本轮演进修复一处 Phase 94 遗留静默漏失：11 个文件的 docstring 键集
 listing 仍停留在三十五项（未补 peakBackspaces），已一并补齐并升为
三十七项；演进脚本的静默 0 匹配教训见 `~/AGENTS.md`（替换须断言
匹配数，0 匹配即失败）。
- 收口属下轮候选。
