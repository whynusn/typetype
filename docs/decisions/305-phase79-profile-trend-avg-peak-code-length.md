# ADR-305: Phase 79-part1——个人中心趋势图平均峰值码长系列

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

个人中心趋势图已在 Phase 52–78-part1 下发十九指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长），
但趋势图仍没有平均峰值码长指标：同字数同耗时同正确率同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长的
两天在趋势图上看不出平均峰值码长的差别（例如两天各打 200 字、正确率同为
95.0、总击键同为 280、总修正同为 30、总退格同为 20、总标顶同为 50、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字，一天两场单场峰值码长为
1.50 与 2.00 键/字、一天两场单场峰值码长均为 1.50 键/字，字数与击键、修正、退格、标顶、码长、打词率、峰值码长八柱同高，平均峰值码长
1.75 与 1.50 仍需心算——后者各场峰值的典型水平低 0.25 键/字）。
平均峰值码长是周期内各场 `peakCodeLength` 原值的均值（键/字，单场内历次码长的最小值，即最佳码长，
码长越低越好；见 `domain/typing_events.py` `PeaksUpdated`：`s.codeLength < state.peak_code_length`
时更新，初值 `inf`；未出现时 `domain/metrics.py` `_peak_code_length` 记 0.0，落库精度 2 位小数；
字数为 0 的场峰值无定义）。ADR-303 已言明它是另一统计量（不是峰值码长，也不是平均码长），本轮下发。
记录本身已有 `peakCodeLength` 字段（`_normalize_record`
以 `_safe_float` 归一化）。
本轮：网关趋势四粒度逐周期新增 `avgPeakCodeLength`——周期内各场
peakCodeLength 原值的均值，取整 2 位小数；无有效峰值的周期为 0.0，不由字数、
总击键数或平均码长反推，不是逐周期峰值码长 `peakCodeLength`——`peakCodeLength` 是各场 peakCodeLength 原值的最小值，码长越低越好，
峰值码长是周期内单场最佳码长，平均峰值码长是各场峰值的典型水平；与逐周期 `avgPeakSpeed` 同款均值口径（见 ADR-285），
仅字段不同；
0.0 为“无峰值”哨兵，不进均值——否则含无峰值场的周期均值被拉低；
字数为 0 的场不计入——无字场峰值无定义，与平均正确率
同款守卫，见 ADR-289；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength}`
二十二项；`ProfileTrendChart` 指标切换补第二十项“平均峰值码长”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均峰值码长读逐周期 `avgPeakCodeLength`
原值，缺失以 0 兜底）、轴上限（平均峰值码长走自己的
`max(5, ceil(max × 1.15))`，与峰值码长同款轴底 5、码长量纲无 100 上限）、刻度格式（平均峰值码长刻度为两位小数
`"%.2f"`，与峰值码长同款；平均打词率仍为一位小数
`"%.1f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("平均峰值码长")`）
与柱色（平均峰值码长系列用主色 `primaryColor`——码长量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 补平均峰值码长——
纯文档修正，不改行为；`metrics.py` 注册表 `peakCodeLength` 的既有
label“最长码长”不动——本轮只读展示，不改单场口径与既有文案。

## 决策

- 网关趋势四粒度逐周期新增 `avgPeakCodeLength`：周期内各场 peakCodeLength 原值
的均值（键/字，单场内历次码长的最小值，即最佳码长，见 typing_events
PeaksUpdated；缺失 / 非法 / 负值不计入，与速度同款守卫，见 ADR-259；
0.0 为“无峰值”哨兵（未出现时记 0.0，见 metrics `_peak_code_length`），
不进均值；字数为 0 的场不计入——无字场峰值无定义，与平均正确率同款守卫，见 ADR-289；
均值取整 2 位小数——码长量级为个位数且落库精度为 2 位小数，1 位小数会抹掉真实改进；
无有效峰值的周期为 0.0，不由字数、总击键数或平均码长反推，不是逐周期峰值码长
`peakCodeLength`——`peakCodeLength` 是各场 peakCodeLength 原值的最小值，码长越低越好，
峰值码长是周期内单场最佳码长，平均峰值码长是各场峰值的典型水平；与逐周期 `avgPeakSpeed` 同款均值口径（见 ADR-285），
仅字段不同）
→ 趋势项键集恰二十二项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength}`
→ 指标切换补第二十项平均峰值码长（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长，缺省字数、纯展示切换，
`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均峰值码长轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.2f"`、
柱标签 `qsTr("平均峰值码长")`，峰值码长分支 `maxPeakCodeLength` /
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
平均峰值码长绘图值读逐周期 `avgPeakCodeLength` 原值、缺失以 0 兜底 →
平均峰值码长柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长仍用主色 →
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
的 10 处趋势全等断言随键集演进为二十二项（含 `avgPeakCodeLength`，无峰值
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
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`
的四粒度键集断言随键集演进为二十二项，刻度格式断言随二十指标演进为
`metricIndex === 16 || metricIndex === 18 || metricIndex === 19` 走两位小数 `"%.2f"`，柱标签断言随二十指标演进为
`metricIndex === 18` 峰值码长、末位平均峰值码长；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为二十二项，
刻度格式与柱标签断言同款演进为二十指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py`、`test_phase76_closure.py` 与
`test_phase77_closure.py` 的指标顺序断言随二十指标演进（`METRIC_LABELS`
末位补平均峰值码长，顺序消息同步为二十指标；其中 65/66/67/68/70 号
只含中文标签不含 peakCodeLength 标识符，主演进脚本按标识符过滤时
漏掉，已由补遗脚本同款演进，其“Phase 78 的趋势图十九指标原样不动”
注释同步为“Phase 79 的趋势图二十指标原样不动”）；
`test_phase64_part1_profile_trend_peak_speed.py`、
`test_phase69_part1_profile_trend_avg_peak_speed.py`、
`test_phase69_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase74_part1_profile_trend_backspaces.py`、
`test_phase75_closure.py`、`test_phase75_part1_profile_trend_biao_dings.py`、
`test_phase76_closure.py`、`test_phase76_part1_profile_trend_avg_code_length.py`、
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的分支枚举注释随演进修正为峰值码长是
`metricIndex === 18` 显式分支、末位 else 为平均峰值码长；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为峰值码长是
`metricIndex === 18` 显式分支、末位 else 读逐周期 `avgPeakCodeLength` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与 `test_phase76_closure.py` 的轴上限注释随演进修正为峰值码长是
`metricIndex === 18` 显式分支、平均峰值码长为末位 else 分支；其中 76 号的轴上限链断言同款演进为末位 else 平均峰值码长，
73/74/75 号不设轴上限链断言（与 Phase 78 既定范围一致，本轮未新增）；
`test_phase77_closure.py` 与
`test_phase77_part1_profile_trend_avg_word_typing_rate.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为峰值码长是 `metricIndex === 18` 显式分支、
末位 else 为平均峰值码长，轴上限链断言同款演进为末位 else 平均峰值码长；
77 号不设绘图值 push 顺序断言（仅 78 号有），本轮未新增；
其他十九分支断言仍锁 Phase 78 既定范围（平均峰值码长之外十九分支原样
不动），平均峰值码长分支由本轮新测试覆盖；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_twenty_one_items_all_granularities`→
`test_trend_key_set_exactly_twenty_two_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的键集测试改名
`test_all_four_granularities_carry_twenty_one_key_set`→
`test_all_four_granularities_carry_twenty_two_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py`、
`test_phase76_closure.py` 与
`test_phase77_closure.py` 的 docstring
键集随演进为二十二项。
`test_phase78_closure.py` 与
`test_phase78_part1_profile_trend_peak_code_length.py` 的指标切换测试改名
`test_metric_selector_has_nineteen_items…`→
`test_metric_selector_has_twenty_items…`，other 测试改名
`test_other_eighteen_…`→`test_other_nineteen_…`并补
`maxAvgPeakCodeLength` 轴上限分支存在断言。
- 编号说明：Phase 79 的 ADR 是连续的——305（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`avgPeakCodeLength` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改峰值码长定义：逐周期平均峰值码长取落入该周期的各场 peakCodeLength 原值的
均值，不是各场 peakCodeLength 原值的最小值（那是逐周期峰值码长，见 ADR-303），
也不是各场 peakCodeLength 原值的最大值（码长越低越好，最大值
是周期内最差单场峰值，不是平均峰值），也不是周期内码长最小值（单场 codeLength
的最小值是另一统计量）；不由总击键 / 总字数反推——周期汇总比值（周期内总击键 /
周期内总字）是另一统计量，不是本键。
- 不改单场峰值口径：单场 peakCodeLength 仍为单场内历次码长的最小值（见
typing_events PeaksUpdated），`metrics.py` 注册表 label“最长码长”不动——
本轮只读展示，不改单场口径与既有文案；label 与最小值语义的措辞问题属后续
候选，不在本轮顺手改。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设平均峰值码长列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgPeakCodeLength` 只进趋势图，不进快照与明细载体。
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
`tests/test_phase79_part1_profile_trend_avg_peak_code_length.py` 10 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、Phase 63-part1、Phase 64-part1、Phase 69-part1、Phase 71-part1、Phase 72-part1、Phase 73-part1、Phase 74-part1、Phase 75-part1、Phase 76-part1、Phase 77-part1、Phase 78-part1、
Phase 52/53/54/55/56/61/62/63/64/65/66/67/68/69/70/71/72/73/74/75/76/77/78
收口、趋势图组件 + 整页 + 快照组合计
646 项全过；改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：4004 通过 / 28 失败 / 6 错误，连续两轮全量结果逐项一致；
失败与错误节点 34 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（通过数较 Phase 78-part2 全量
+10：+10 项本轮新增的 part1 测试；失败与错误节点与 Phase 78-part2 全量
逐项一致，无环境漂移）。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase79_part1.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase79_part1_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase79_part1.txt`。

## 后续

- Phase 79-part1 完成；Phase 79 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、总退格次数、总标顶次数、平均码长、平均打词率与峰值码长系列之外，有逐周期平均峰值码长同口径系列：同字数同耗时同正确率
同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长的两天在趋势图平均峰值码长指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均峰值码长当成峰值码长或把指标画错位置。
- 至此，个人中心趋势图二十指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；`metrics.py` 注册表
`peakCodeLength` label“最长码长”与最小值语义的措辞问题仍属后续候选。
