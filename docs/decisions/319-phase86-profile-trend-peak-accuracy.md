# ADR-319: Phase 86-part1——个人中心趋势图峰值正确率系列

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

个人中心趋势图已在 Phase 52–85-part1 下发二十五指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度），
但趋势图仍没有峰值正确率指标：同字数同耗时同正确率同速度同总击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度的
两天在趋势图上看不出峰值正确率的差别（例如两天各打 200 字、周期正确率同为
50.0、周期速度同为 100.0、总击键同为 20、总修正同为 14、总退格同为 10、总标顶同为 24、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为
50.0，
一天两场单场正确率为 100.0、0.0、一天两场单场正确率均为 50.0，字数与击键、修正、退格、标顶、码长、打词率、峰值码长、平均峰值码长、峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度
十五柱同高，峰值正确率
100.0 与 50.0 仍需心算——后者单场最佳正确率低 50.0 个百分点）。
峰值正确率是周期内各场正确率派生值的最大值（%，单场正确字数 / 单场字数
× 100，正确字数即已归一的单场字数减错误字数、下限钳制为 0，同 Phase 71
派生口径，见 ADR-289）。历史记录不落库单场正确率（注册表 `history_key`
为 None 的“字准”指标，见 `metrics.py`），故网关内由 `charNum` /
`wrongNum` 派生，不由逐周期 `accuracy` 或 `avgAccuracy` 反推——周期内
各场正确率的最大值不等于周期正确率（周期汇总比值）也不等于平均正确率
（各场正确率的均值：鉴别例两天平均正确率同为 50.0，峰值正确率分别为
100.0 与 50.0）。
ADR-257 已言明正确率是周期内正确字数 / 字数，ADR-289 已言明平均正确率是各场
正确率派生值的均值，峰值正确率是各场正确率派生值的最大值对应物（不是正确率，
不是平均正确率，也不是周期正确率与周期速度的乘积），本轮下发。
本轮：网关趋势四粒度逐周期新增 `peakAccuracy`——周期内各场正确率派生值的
最大值，取整 1 位小数；无有效场的周期为 0.0，不由字数、总耗时或平均速度反推，不是逐周期正确率
`accuracy`——`accuracy` 是周期内正确字数 / 字数（周期汇总比值，见 ADR-257），峰值正确率是各场正确率的最大值；也不是逐周期平均正确率
`avgAccuracy`——`avgAccuracy` 是各场正确率派生值的均值（见 ADR-289），峰值正确率是
各场正确率的最大值；与逐周期 `peakSpeed` 同款峰值口径（见 ADR-275），
仅字段不同；
字数为 0 的场不计入——无字场正确率无定义，与平均正确率同款守卫，见 ADR-289；
0.0 计入最大值——wrongNum 大于 charNum 的场正确率钳制为 0.0 是派生值本身，与平均正确率同款
（含 0.0 的场取均值，见 ADR-289）；
复用 Phase 71 已收集的各粒度 `accuracies` 列表，不新增收集列表；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy}`
二十八项；`ProfileTrendChart` 指标切换补第二十六项“峰值正确率”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值正确率读逐周期 `peakAccuracy`
原值，缺失以 0 兜底）、轴上限（峰值正确率走自己的
`min(100, max(5, ceil(max × 1.15)))`，与正确率同款轴封顶 100、比率量纲）、刻度格式（峰值正确率刻度为一位小数
`"%.1f"`，与正确率同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("峰值正确率")`）
与柱色（峰值正确率系列用主色 `primaryColor`——比率量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值有效速度，漏了
峰值正确率；本轮补上峰值正确率一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `peakAccuracy`：周期内各场正确率派生值的
最大值（%，单场正确字数 / 单场字数 × 100，正确字数即已归一的单场字数减错误字数、下限钳制为
0，同 Phase 71 派生口径，见 ADR-289；历史记录不落库单场正确率，故网关内由
`charNum` / `wrongNum` 派生；字数为 0 的场不计入，与平均正确率同款守卫，见 ADR-289；
0.0 计入最大值——wrongNum 大于 charNum 的场正确率钳制为 0.0 是派生值本身，与平均正确率同款，见 ADR-289；
最大值取整 1 位小数——正确率是比率量纲，与正确率同款 1 位小数；
无有效场的周期为 0.0，不由字数、总耗时或平均速度反推，不是逐周期正确率
`accuracy`——`accuracy` 是周期内正确字数 / 字数（周期汇总比值，见 ADR-257），峰值正确率是各场正确率的最大值；也不是逐周期平均正确率
`avgAccuracy`——`avgAccuracy` 是各场正确率派生值的均值（见 ADR-289），峰值正确率是
各场正确率的最大值；也不是周期正确率与周期速度的乘积——那是另一量纲，不是各场正确率的最大值；
与逐周期 `peakSpeed` 同款峰值口径（见 ADR-275），仅字段不同；
复用 Phase 71 已收集的各粒度 `accuracies` 列表，不新增收集列表）
→ 趋势项键集恰二十八项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy}`
→ 指标切换补第二十六项峰值正确率（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
峰值正确率轴上限走自己的
`min(100, max(5, ceil(max × 1.15)))`、刻度 `"%.1f"`、柱标签 `qsTr("峰值正确率")`，峰值有效速度分支 `maxPeakEffectiveSpeed` /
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
峰值正确率绘图值读逐周期 `peakAccuracy` 原值、缺失以 0 兜底 →
峰值正确率柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为二十八项（含 `peakAccuracy`，无有效场的
周期为 0.0）；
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
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`、
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的四粒度键集断言随键集演进为二十八项，刻度格式断言随二十六指标演进为
`metricIndex === 25` 走一位小数 `"%.1f"`，柱标签断言随二十六指标演进为
`metricIndex === 24` 峰值有效速度、末位峰值正确率；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为二十八项，
刻度格式与柱标签断言同款演进为二十六指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随二十六指标演进（`METRIC_LABELS`
末位补峰值正确率，顺序消息同步为二十六指标；其中 65/66/67/68/70 号
只含中文标签不含 avgKeyStroke 标识符，但其 METRIC_LABELS 末位“峰值有效速度”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 85 的趋势图二十五指标原样不动”
注释同步为“Phase 86 的趋势图二十六指标原样不动”）；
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
`metricIndex === 24` 显式分支、末位 else 为峰值正确率；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、末位 else 读逐周期 `peakAccuracy` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、末位 else 为峰值正确率；其中 76 号的轴上限链断言同款演进为末位 else 峰值正确率，
73/74/75 号不设轴上限链断言（与 Phase 82 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、末位 else 为峰值正确率，
轴上限链断言同款演进为末位 else 峰值正确率；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他二十五分支断言仍锁 Phase 85 既定范围（峰值正确率之外二十五分支原样
不动），峰值正确率分支由本轮新测试覆盖；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_twenty_seven_items_all_granularities`→
`test_trend_key_set_exactly_twenty_eight_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_twenty_seven_key_set`→
`test_all_four_granularities_carry_twenty_eight_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为二十八项。
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py` 与
`test_phase85_part1_profile_trend_peak_effective_speed.py` 的指标切换测试改名
`test_metric_selector_has_twenty_five_items…`→
`test_metric_selector_has_twenty_six_items…`（83 号为
`test_metric_selector_still_has_twenty_five_items_in_order`→
`test_metric_selector_still_has_twenty_six_items_in_order`）；绘图值 push 断言
未扩展——峰值有效速度 push 与顺序断言仍成立（QML 仍含该分支与顺序），
峰值正确率 push（含 `else if (metricIndex === 24)`）与顺序由本轮新 part1
测试覆盖；
`test_phase78_closure.py`、`test_phase79_closure.py`、
`test_phase80_closure.py`、`test_phase81_closure.py`、
`test_phase82_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase78_part1_profile_trend_peak_code_length.py`、
`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py` 与
`test_phase85_part1_profile_trend_peak_effective_speed.py` 的 other 测试改名
`test_other_twenty_four_branches_unchanged`→
`test_other_twenty_five_branches_unchanged`（收口为 `test_other_twenty_four_metric_branches_unchanged`→
`test_other_twenty_five_metric_branches_unchanged`），并补
`maxPeakEffectiveSpeed` 轴上限断言（`property real maxPeakEffectiveSpeed` /
`Math.max(10, Math.ceil(maxPeakEffectiveSpeed * 1.15))`）；
`test_phase85_closure.py` 的收口门禁 docstring 随演进为二十八键 / 二十六指标 /
其余二十五指标原样不动，`test_phase84_closure.py` 的“二十五指标 / 二十七键原样不动”
同步为“二十六指标 / 二十八键原样不动”，`test_phase84_closure.py` 的键集测试改名
`test_trend_key_set_still_exactly_twenty_seven`→
`test_trend_key_set_still_exactly_twenty_eight`。
- 不改单场速度与正确率口径：单场 speed 仍为单场内整场速度
（见 `SessionStat.speed`），单场正确率仍为单场正确字数占比（见 Phase 71）；
`metrics.py` 注册表不动——单场正确率的 `history_key` 仍为 None，
本轮只读趋势展示，不给历史记录补单场正确率字段。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设峰值正确率列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `peakAccuracy` 只进趋势图，不进快照与明细载体。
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

- 目标测试：Phase 52–86 part1 与收口 + `test_typing_history_gateway.py` 共 982 项全过
  （含新 part1 10 项 + 78/79/80/81/82/84/85 号 other 测试改名后
  的 `maxPeakEffectiveSpeed` 轴上限断言）。
- 辨别力用例：同字数同耗时同正确率同速度同总击键数同修正次数同退格次数同标顶次数
  同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键
  同平均击键同平均正确率同平均有效速度的两天，峰值正确率 100.0 vs 50.0（逐场派生值最大值），
  而非周期正确率 50.0（两天同值，无法区分）或平均正确率 50.0（两天同值，无法区分）。
- ruff：本轮改动的 57 个 `.py` 文件 `check` 与 `format --check` 全过；仓库级全量
`check` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py` 与
`src/backend/integration/ott_federation_provider.py` 与
`src/backend/integration/ott_rule_interpreter.py`，未改动文件，既有，与本轮无关）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误。
- 全量第一轮：4226 passed / 26 failed / 3 errors；与基线 34 项逐项比对：
唯一差异为 `test_every_scenario_passes` 由 ERROR 翻转为 FAILED（`no_proxy` 含
`[::1]` 触发 `httpx.InvalidURL: Invalid port: ':1]'`，既有环境性失败，见
ADR-315），另 6 项基线节点本轮通过；新增失败 0。
- 全量第二轮：与第一轮失败集完全一致，4226 passed / 26 failed / 3 errors；
与基线比对同第一轮；新增失败 0。

## 后续

- Phase 86-part1 完成；Phase 86 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键与平均击键、平均有效速度、峰值有效速度系列之外，有逐周期峰值正确率同口径系列：同字数同耗时同正确率
同速度同总击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度的两天在趋势图峰值正确率指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值正确率当成正确率或平均正确率或把指标画错位置。
- 至此，个人中心趋势图二十六指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
