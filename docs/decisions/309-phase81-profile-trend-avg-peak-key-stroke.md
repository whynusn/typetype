# ADR-309: Phase 81-part1——个人中心趋势图平均峰值击键系列

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

个人中心趋势图已在 Phase 52–80-part1 下发二十一指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键），
但趋势图仍没有平均峰值击键指标：同字数同耗时同正确率同速度同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键的
两天在趋势图上看不出平均峰值击键的差别（例如两天各打 200 字、正确率同为
95.0、速度同为 60.0、总击键同为 280、总修正同为 30、总退格同为 20、总标顶同为 50、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.75 键/字、峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒，一天两场单场峰值击键为
8.0 与 12.0 键/秒、一天两场单场峰值击键均为 12.0 键/秒，字数与击键、修正、退格、标顶、码长、打词率、峰值码长、平均峰值码长、峰值速度、峰值击键十一柱同高，平均峰值击键
10.0 与 12.0 仍需心算——后者各场峰值的典型水平高 2.0 键/秒）。
平均峰值击键是周期内各场 `peakKeyStroke` 原值的均值（键/秒，单场内峰值击键速率，
见 `domain/typing_events.py` `PeaksUpdated`：`state.peak_key_stroke =
max(state.peak_key_stroke, s.keyStroke)`，1 秒峰值守卫，见 ADR-143；未出现时单场峰值记 0.0，
落库精度 2 位小数，见 `domain/metrics.py` 注册表）。
ADR-307 已言明峰值击键是另一统计量（周期内各场 `peakKeyStroke` 原值的最大值），
平均峰值击键是它的均值对应物（不是峰值击键，也不是总击键数），本轮下发。
记录本身已有 `peakKeyStroke` 字段（`_normalize_record`
以 `_safe_float` 归一化）。
本轮：网关趋势四粒度逐周期新增 `avgPeakKeyStroke`——周期内各场 peakKeyStroke 原值的
均值，取整 1 位小数；无有效峰值的周期为 0.0，不由字数、
总击键数或平均速度反推，不是逐周期峰值击键 `peakKeyStroke`——`peakKeyStroke` 是各场 peakKeyStroke 原值的最大值（键/秒），
平均峰值击键是各场峰值击键速率的均值；也不是逐周期总击键数 `keyStrokes`——`keyStrokes`
是各场 keyStroke 原值的和（int），平均峰值击键是各场峰值击键速率的均值；与逐周期 `avgPeakSpeed` 同款均值口径（见 ADR-285），
仅字段不同；
缺失 / 非法 / 负值不计入，与峰值速度同款守卫，见 ADR-275；
0.0 计入均值——峰值未出现时单场峰值记 0.0 是落库值本身（见 `metrics.py` 注册表），
不是 `avgPeakCodeLength` 那种 inf 转 0.0 的“无峰值”哨兵（见 ADR-305），
与 `avgPeakSpeed` 同款（含 0.0 的场取均值，见 ADR-285）；
复用 Phase 80 已收集的各粒度 `peak_key_strokes` 列表，不新增遍历；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke}`
二十四项；`ProfileTrendChart` 指标切换补第二十二项“平均峰值击键”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均峰值击键读逐周期 `avgPeakKeyStroke`
原值，缺失以 0 兜底）、轴上限（平均峰值击键走自己的
`max(10, ceil(max × 1.15))`，与峰值击键同款轴底 10、速率量纲无 100 上限）、刻度格式（平均峰值击键刻度为一位小数
`"%.1f"`，与峰值击键同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("平均峰值击键")`）
与柱色（平均峰值击键系列用主色 `primaryColor`——速率量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`metrics.py` 注册表 `peakCodeLength` 的既有 label“最长码长”不动——
本轮只读展示，不改单场口径与既有文案；label 与最小值语义的措辞问题属后续
候选，不在本轮顺手改。

## 决策

- 网关趋势四粒度逐周期新增 `avgPeakKeyStroke`：周期内各场 peakKeyStroke 原值
的均值（键/秒，单场内峰值击键速率，见 typing_events
PeaksUpdated；缺失 / 非法 / 负值不计入，与峰值速度同款守卫，见 ADR-275；
0.0 计入均值——峰值未出现记 0.0 是落库值本身，不是 avgPeakCodeLength 那种
inf 转 0.0 的“无峰值”哨兵（见 ADR-305），与 avgPeakSpeed 同款，见 ADR-285；
均值取整 1 位小数——击键速率是速率量纲，与峰值击键同款 1 位小数；
无有效峰值的周期为 0.0，不由字数、总击键数或平均速度反推，不是逐周期峰值击键
`peakKeyStroke`——`peakKeyStroke` 是各场 peakKeyStroke 原值的最大值（键/秒），
平均峰值击键是各场峰值击键速率的均值；也不是逐周期总击键数
`keyStrokes`（各场 keyStroke 原值的和，int）——总击键数计各场
击键速率原值之和，平均峰值击键是各场峰值击键速率的均值；与逐周期 `avgPeakSpeed`
同款均值口径（见 ADR-285），仅字段不同；复用 Phase 80 已收集的各粒度
`peak_key_strokes` 列表，不新增遍历）
→ 趋势项键集恰二十四项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke}`
→ 指标切换补第二十二项平均峰值击键（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键，
缺省字数、纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均峰值击键轴上限走自己的
`max(10, ceil(max × 1.15))`、刻度 `"%.1f"`、柱标签 `qsTr("平均峰值击键")`，峰值击键分支 `maxPeakKeyStroke` /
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
`"%.1f"`、键准分支 `maxKeyAccuracy` / `"%.1f"`、峰值速度分支 `maxPeakSpeed` /
`"%.1f"`、平均峰值速度分支 `maxAvgPeakSpeed` / `"%.1f"` 与平均正确率
分支 `maxAvgAccuracy` / `"%.1f"` 原样不动 →
平均峰值击键绘图值读逐周期 `avgPeakKeyStroke` 原值、缺失以 0 兜底 →
平均峰值击键柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键仍用主色 →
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
的 10 处趋势全等断言随键集演进为二十四项（含 `avgPeakKeyStroke`，无峰值
记录时为 0.0）；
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
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`、
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的四粒度键集断言随键集演进为二十四项，刻度格式断言随二十二指标演进为
`metricIndex === 21` 走一位小数 `"%.1f"`，柱标签断言随二十二指标演进为
`metricIndex === 20` 峰值击键、末位平均峰值击键；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为二十四项，
刻度格式与柱标签断言同款演进为二十二指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随二十二指标演进（`METRIC_LABELS`
末位补平均峰值击键，顺序消息同步为二十二指标；其中 65/66/67/68/70 号
只含中文标签不含 peakKeyStroke 标识符，主演进脚本按标识符过滤时
漏掉，已由补遗脚本同款演进，其“Phase 80 的趋势图二十一指标原样不动”
注释同步为“Phase 81 的趋势图二十二指标原样不动”；61/62/63/64 号
顺序消息的 Phase 79 遗留陈旧尾巴（止于峰值码长）由本轮一并补齐）；
`test_phase64_part1_profile_trend_peak_speed.py`、
`test_phase69_part1_profile_trend_avg_peak_speed.py`、
`test_phase69_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase74_part1_profile_trend_backspaces.py`、
`test_phase75_closure.py`、`test_phase75_part1_profile_trend_biao_dings.py`、
`test_phase76_closure.py`、`test_phase76_part1_profile_trend_avg_code_length.py`、
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的分支枚举注释随演进修正为峰值击键是
`metricIndex === 20` 显式分支、末位 else 为平均峰值击键；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为峰值击键是
`metricIndex === 20` 显式分支、末位 else 读逐周期 `avgPeakKeyStroke` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为峰值击键是
`metricIndex === 20` 显式分支、平均峰值击键为末位 else 分支；其中 76 号的轴上限链断言同款演进为末位 else 平均峰值击键，
73/74/75 号不设轴上限链断言（与 Phase 80 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为峰值击键是 `metricIndex === 20` 显式分支、
末位 else 为平均峰值击键，轴上限链断言同款演进为末位 else 平均峰值击键；
77 号不设绘图值 push 顺序断言（仅 78/79/80 号有），本轮未新增；
其他二十一分支断言仍锁 Phase 80 既定范围（平均峰值击键之外二十一分支原样
不动），平均峰值击键分支由本轮新测试覆盖；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_twenty_three_items_all_granularities`→
`test_trend_key_set_exactly_twenty_four_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_twenty_three_key_set`→
`test_all_four_granularities_carry_twenty_four_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为二十四项。
`test_phase80_closure.py` 与
`test_phase80_part1_profile_trend_peak_key_stroke.py` 的指标切换测试改名
`test_metric_selector_has_twenty_one_items…`→
`test_metric_selector_has_twenty_two_items…`，other 测试改名
`test_other_twenty_…`→`test_other_twenty_one_…`并补
`maxPeakKeyStroke` 轴上限分支存在断言（峰值击键本轮成为其他分支之一）；
`test_phase79_closure.py` 与
`test_phase79_part1_profile_trend_avg_peak_code_length.py` 的指标切换测试改名
`test_metric_selector_has_twenty_one_items…`→
`test_metric_selector_has_twenty_two_items…`，绘图值 push 断言同款演进为平均峰值击键末位
（含 part1 文件的 `else if (metricIndex === 20)`，收口文件 else-if 只到 11 不补），other 测试改名
`test_other_twenty_…`→`test_other_twenty_one_…`；`test_phase78_closure.py` 与
`test_phase78_part1_profile_trend_peak_code_length.py` 的绘图值 push 断言同款演进为平均峰值击键末位
（含 part1 文件的 `else if (metricIndex === 20)`，收口文件 else-if 只到 11 不补），other 测试改名
`test_other_twenty_…`→`test_other_twenty_one_…`；77 号不设绘图值 push 顺序断言，本轮未新增。
- 编号说明：Phase 81 的 ADR 是连续的——309（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`avgPeakKeyStroke` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改峰值击键定义：逐周期平均峰值击键取落入该周期的各场 peakKeyStroke 原值的
均值，不是各场 peakKeyStroke 原值的最大值（那是逐周期峰值击键，见 ADR-307），
也不是各场 peakKeyStroke 原值的最小值（码长取最小是因为码长越低越好，
击键速率越高越好，取最大的是峰值击键、取均值的是平均峰值击键），也不是周期内击键速率的最大值（单场 keyStroke
的周期最大值是另一统计量）；不由总击键 / 总字数反推——周期汇总比值（周期内总击键 /
周期内总字）是另一统计量，不是本键。
- 不改单场峰值口径：单场 peakKeyStroke 仍为单场内历次击键速率的最大值（见
typing_events PeaksUpdated，1 秒峰值守卫不动），`metrics.py` 注册表 label“最长码长”不动——
本轮只读展示，不改单场口径与既有文案；label 与最小值语义的措辞问题属后续
候选，不在本轮顺手改。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设平均峰值击键列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgPeakKeyStroke` 只进趋势图，不进快照与明细载体。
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

- 目标测试全过：新
`tests/test_phase81_part1_profile_trend_avg_peak_key_stroke.py` 10 项
与既有网关趋势、指标注册表、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、Phase 63-part1、Phase 64-part1、Phase 69-part1、Phase 71-part1、Phase 72-part1、Phase 73-part1、Phase 74-part1、Phase 75-part1、Phase 76-part1、Phase 77-part1、Phase 78-part1、Phase 79-part1、Phase 80-part1、
Phase 52/53/54/55/56/61/62/63/64/65/66/67/68/69/70/71/72/73/74/75/76/77/78/79/80
收口、趋势图组件 + 整页 + 快照组合计
712 项全过；改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：4065 通过 / 28 失败 / 6 错误，连续两轮全量结果逐项一致；
失败与错误节点 34 项与基线 fail_after.txt 的 34 个节点逐项一致，
新增失败节点为 0。通过数较 Phase 80-part1 全量
+26（+10 项本轮新增的 part1 测试，+21 项 Phase 80 收口测试，
-5 项既有 ui_probe 波动回落——Phase 80-part1 时通过的 5 项基线节点本轮
全部失败；失败与错误之分亦为波动：28 失败 / 6 错误相对 Phase 80-part1
的 26 失败 / 3 错误，节点集合不变）。其中
`tests/ui_probe/test_scenario.py::test_every_scenario_passes`
在基线内为 ERROR、本轮为 FAILED，同为既有环境性失败——场景装配
`httpx.InvalidURL: Invalid port: ':1]'`（本轮每轮出现 28 次），13 个场景全部装配失败，
系 `no_proxy` 含 `[::1]`
条目所致，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase81_part1.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase81_part1_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase81_part1.txt`。

## 后续

- Phase 81-part1 完成；Phase 81 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长与峰值击键系列之外，有逐周期平均峰值击键同口径系列：同字数同耗时同正确率
同速度同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键的两天在趋势图平均峰值击键指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均峰值击键当成峰值击键或把指标画错位置。
- 至此，个人中心趋势图二十二指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；`metrics.py` 注册表
`peakCodeLength` label“最长码长”与最小值语义的措辞问题仍属后续候选。
