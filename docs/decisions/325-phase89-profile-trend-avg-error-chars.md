# ADR-325: Phase 89-part1——个人中心趋势图平均错误字数系列

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

个人中心趋势图已在 Phase 52–88-part1 下发二十八指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 /
峰值打词率 / 峰值键准），
但趋势图仍没有平均错误字数指标：同字数同耗时同正确率同速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准的
两天在趋势图上看不出平均错误字数的差别（例如两天各打 200 字、周期正确率同为
50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为
50.0、峰值正确率同为 50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 100.0，
一天两场单场错误字数均为 50、一天四场单场错误字数均为 25，字数与错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、平均键准、峰值键准
二十柱同高，平均错误字数
50.0 与 25.0 仍需心算——后者单场平均少错 25.0 个字）。
平均错误字数是周期内各场 wrongNum 原值的均值（次，单场错误字数，
见 `metrics.py` 注册表“错字”，`history_key` 为 `wrongNum`；
单场 wrongNum 由历史记录直接落库，与总错误字数同款落库原值口径，
见 ADR-253；与平均正确率不同，平均正确率由 `charNum` / `wrongNum`
派生，见 ADR-289）。与平均正确率不同，平均错误字数不由 `charNum` /
`wrongNum` 派生比值——单场错误字数本身就是落库值，网关内直接读原值取均值，不由逐周期
`errorChars` 反推——周期内各场错误字数的均值不等于总错误字数（各场错误字数
的和：鉴别例两天总错误字数同为 100，平均错误字数分别为 50.0 与 25.0）。
ADR-253 已言明总错误字数是各场 wrongNum 原值的和，平均错误字数是
各场 wrongNum 原值的均值对应物（不是总错误字数，也不是单场错误字数
本身），本轮下发。
本轮：网关趋势四粒度逐周期新增 `avgErrorChars`——周期内各场
wrongNum 原值的均值，取整 1 位小数；无有效场的周期为 0.0，不由
字数或总错误字数反推，不是逐周期错误字 `errorChars`——`errorChars`
是各场 wrongNum 原值的和（见 ADR-253），平均错误字数是各场错误字数的
典型水平；与逐周期 `avgKeyStroke` 同款均值口径（见 ADR-311），仅字段不同；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0——与总错误字数同款守卫，见 ADR-253；
0.0 计入均值——wrongNum 记 0 是落库值本身（未错字的场），与平均击键同款
（含 0.0 的场取均值，见 ADR-311）；
与打词率守卫有一处不同：错误字数收集无字数守卫——字数为 0 的场若带有
wrongNum 原值仍计入（与总错误字数同款收集，见 ADR-253），打词率在无字场上
无定义故不计入（见 ADR-301），本轮测试锁定该差异，不另设字数守卫；
均值 × 场次恒等于总错误字数——平均错误字数与总错误字数共用同一
`_safe_int` 收集口径，同一周期内两者由同一组原值算出；
新增各粒度 `error_counts` 收集列表（`errorChars` 总量仍用既有
`*_errors` 累加，`_safe_int(r.get("wrongNum"))` 调用点由九处增至十三处，
见本轮三处守卫计数断言的同步演进）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars}`
三十一项；`ProfileTrendChart` 指标切换补第二十九项“平均错字”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均错字读逐周期 `avgErrorChars`
原值，缺失以 0 兜底）、轴上限（平均错字走自己的
`max(5, ceil(max × 1.15))`，与平均击键同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均错字刻度为一位小数
`"%.1f"`，与平均击键同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("平均错字")`）
与柱色（平均错字系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值键准，漏了
平均错误字数；本轮补上平均错误字数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `avgErrorChars`：周期内各场 wrongNum 原值的
均值（次，单场错误字数，见 `metrics.py` 注册表“错字”，`history_key`
为 `wrongNum`；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0，与总错误字数同款守卫，见 ADR-253；
0.0 计入均值——wrongNum 记 0 是落库值本身，与平均击键同款，见 ADR-311；
均值取整 1 位小数——错误字数是计数均值，与平均击键同款 1 位小数；
无有效场的周期为 0.0，不由字数或总错误字数反推，不是逐周期错误字
`errorChars`——`errorChars` 是各场 wrongNum 原值的和（见 ADR-253），平均错误字数是
各场错误字数的典型水平；也不是单场错误字数本身——单场错误字数是某一场的原值，
平均错误字数是周期内各场原值的均值；
与逐周期 `avgKeyStroke` 同款均值口径（见 ADR-311），仅字段不同；
新增各粒度 `error_counts` 收集列表，不复用 `*_errors` 累加（累加值是和，
不是逐场原值列表）；
字数为 0 的场仍计入——错误字数收集无字数守卫，与总错误字数同款，见 ADR-253，
与打词率守卫不同，见 ADR-301）
→ 趋势项键集恰三十一项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars}`
→ 指标切换补第二十九项平均错字（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均错字轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("平均错字")`，峰值键准分支 `maxPeakKeyAccuracy` /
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
平均错字绘图值读逐周期 `avgErrorChars` 原值、缺失以 0 兜底 →
平均错字柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准仍用主色 →
范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片十二卡与最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为三十一项（各补 `avgErrorChars: 0.0`；
本轮 10 处 `_record` 均不带 wrongNum 字段，故新键值均为 0.0——演进脚本的 R2 规则只匹配
`"peakKeyAccuracy": 0.0,` 行，本轮 10 处全为 0.0 形态，无需手工补值）；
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
`test_phase87_closure.py`、`test_phase88_closure.py`
的四粒度键集断言随键集演进为三十一项，刻度格式断言随二十九指标演进为
`metricIndex === 28` 走一位小数 `"%.1f"`，柱标签断言随二十九指标演进为
`metricIndex === 27` 峰值键准、末位平均错字；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为三十一项，
刻度格式与柱标签断言同款演进为二十九指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随二十九指标演进（`METRIC_LABELS`
末位补平均错字，顺序消息同步为二十九指标；其中 65/66/67/68/70 号
只含中文标签不含 avgErrorChars 标识符，但其 METRIC_LABELS 末位“峰值键准”标签行
与主演进脚本的标签规则匹配，由主脚本直接演进，无需补遗；其“Phase 88 的趋势图二十八指标原样不动”
注释同步为“Phase 89 的趋势图二十九指标原样不动”）；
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
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、末位 else 为平均错字；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、末位 else 读逐周期 `avgErrorChars` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、末位 else 为平均错字；其中 76 号的轴上限链断言同款演进为末位 else 平均错字，
73/74/75 号不设轴上限链断言（与 Phase 82 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为平均击键是
`metricIndex === 22` 显式分支、平均有效速度是 `metricIndex === 23` 显式分支、峰值有效速度是
`metricIndex === 24` 显式分支、峰值正确率是 `metricIndex === 25` 显式分支、峰值打词率是
`metricIndex === 26` 显式分支、峰值键准是 `metricIndex === 27` 显式分支、末位 else 为平均错字，
轴上限链断言同款演进为末位 else 平均错字；
77 号不设绘图值 push 顺序断言（仅 78/79/80/81/82 号有），本轮未新增；
其他二十八分支断言仍锁 Phase 88 既定范围（平均错字之外二十八分支原样
不动），平均错字分支由本轮新测试覆盖；
`test_phase53_closure.py`、`test_phase57_closure.py` 与
`test_phase59_closure.py` 的 `_safe_int` 守卫计数断言随本轮新增四处收集调用
演进为十三处（`self._safe_int(r.get("wrongNum"))`；`charNum` 仍为九处）；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_thirty_items_all_granularities`→
`test_trend_key_set_exactly_thirty_one_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_thirty_key_set`→
`test_all_four_granularities_carry_thirty_one_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为三十一项。
`test_phase79_closure.py`、`test_phase80_closure.py`、
`test_phase81_closure.py`、`test_phase82_closure.py`、
`test_phase83_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py`、
`test_phase85_part1_profile_trend_peak_effective_speed.py`、
`test_phase86_part1_profile_trend_peak_accuracy.py`、
`test_phase87_part1_profile_trend_peak_word_typing_rate.py` 与
`test_phase88_part1_profile_trend_peak_key_accuracy.py` 的指标切换测试改名
`test_metric_selector_has_twenty_eight_items…`→
`test_metric_selector_has_twenty_nine_items…`（83 号为
`test_metric_selector_still_has_twenty_eight_items_in_order`→
`test_metric_selector_still_has_twenty_nine_items_in_order`）；绘图值 push 断言
未扩展——峰值键准 push 与顺序断言仍成立（QML 仍含该分支与顺序），
平均错字 push（含 `else if (metricIndex === 27)`）与顺序由本轮新 part1
测试覆盖；
`test_phase78_closure.py`、`test_phase79_closure.py`、
`test_phase80_closure.py`、`test_phase81_closure.py`、
`test_phase82_closure.py`、`test_phase84_closure.py`、
`test_phase85_closure.py`、`test_phase86_closure.py`、
`test_phase87_closure.py`、`test_phase88_closure.py`、
`test_phase78_part1_profile_trend_peak_code_length.py`、
`test_phase79_part1_profile_trend_avg_peak_code_length.py`、
`test_phase80_part1_profile_trend_peak_key_stroke.py`、
`test_phase81_part1_profile_trend_avg_peak_key_stroke.py`、
`test_phase82_part1_profile_trend_avg_key_stroke.py`、
`test_phase84_part1_profile_trend_avg_effective_speed.py`、
`test_phase85_part1_profile_trend_peak_effective_speed.py`、
`test_phase86_part1_profile_trend_peak_accuracy.py`、
`test_phase87_part1_profile_trend_peak_word_typing_rate.py` 与
`test_phase88_part1_profile_trend_peak_key_accuracy.py` 的 other 测试改名
`test_other_twenty_seven_branches_unchanged`→
`test_other_twenty_eight_branches_unchanged`（收口为 `test_other_twenty_seven_metric_branches_unchanged`→
`test_other_twenty_eight_metric_branches_unchanged`），并补
`maxPeakKeyAccuracy` 轴上限断言（`property real maxPeakKeyAccuracy` /
`Math.min(100, Math.max(5, Math.ceil(maxPeakKeyAccuracy * 1.15)))`）——仅
88 号 part1 的 other 测试含该锚点，其余 19 处 other 测试不设峰值打词率轴上限断言，
与既定范围一致，本轮未新增；
`test_phase88_closure.py` 的收口门禁 docstring 随演进为三十一键 / 二十九指标 /
其余二十八指标原样不动，`test_phase87_closure.py` 的“二十八指标 / 三十键原样不动”
同步为“二十九指标 / 三十一键原样不动”，`test_phase83_closure.py` 的键集测试改名
`test_trend_key_set_still_exactly_thirty`→
`test_trend_key_set_still_exactly_thirty_one`。
- 不改单场速度与正确率口径：单场 speed 仍为单场内整场速度
（见 `SessionStat.speed`），单场正确率仍为单场正确字数占比（见 Phase 71）；
`metrics.py` 注册表不动——单场错误字数的 `history_key` 本就为
`wrongNum`，本轮只读趋势展示，不给历史记录补字段。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设平均错字列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgErrorChars` 只进趋势图，不进快照与明细载体。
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

- 目标测试：Phase 52–89 part1 与收口 + `test_typing_history_gateway.py` 共 1303 项全过
  （含新 part1 10 项 + 88 号 part1 other 测试改名后
  的 `maxPeakKeyAccuracy` 轴上限断言）。
- 辨别力用例：同字数同耗时同正确率同速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键
  同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准的两天，平均错误字数 50.0 vs 25.0（逐场原值均值），
  而非总错误字数 100（两天同值，无法区分）；均值 × 场次恒等于总量（50.0 × 2 = 25.0 × 4 = 100）。
- ruff：本轮改动的 65 个 `.py` 文件（64 个已跟踪 + 新 part1 测试 1 个）`check` 全过；`format --check` 除
`tests/test_phase88_part1_profile_trend_peak_key_accuracy.py` 的 4 处既有格式偏差
外全过——该 4 处（docstring 后空行、两处长 assert 换行、
`maxPeakWordTypingRate` 断言换行）在 HEAD 已存在，与本轮无关，本轮未顺手重排；
本轮新增的格式偏差（网关 4 处长行、演进脚本 R7 链尾 `in code` 另起一行、
R13 追加的长断言）已逐一修正，见演进脚本注释；仓库级全量
`check` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py` 与
`src/backend/integration/ott_federation_provider.py` 与
`src/backend/integration/ott_rule_interpreter.py`，未改动文件，既有，与本轮无关）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误。
- 全量第一轮：4326 通过 / 26 失败 / 3 错误（通过数 = 基线 4316 + 本轮新增 10 项；
失败 / 错误数与基线轮次一致，本轮节点清单以第二轮留存为准）。
- 全量第二轮：4326 通过 / 26 失败 / 3 错误；失败与错误节点按节点 ID 去重
29 项，全部落在基线 34 项内，新增失败 0；基线中另有 5 项 ui_probe 抖动节点
（`test_app_scenarios_are_sandboxed`、`test_scenario_subprocess_env_is_sandboxed`、
`test_no_unexpected_warnings`、`test_scenario_engine_reports_failures_selfcheck`、
`test_scenarios_are_free_of_qml_noise`）本轮未复现，属既有抖动，非回归。

## 后续

- Phase 89-part1 完成；Phase 89 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准系列之外，有逐周期平均错误字数同口径系列：同字数同耗时同正确率
同速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准的两天在趋势图平均错字指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均错误字数当成总错误字数或把指标画错位置。
- 至此，个人中心趋势图二十九指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
