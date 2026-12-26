# ADR-301: Phase 77-part1——个人中心趋势图平均打词率系列

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

个人中心趋势图已在 Phase 52–76-part1 下发十七指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
总退格次数 / 总标顶次数 / 平均码长），
但趋势图仍没有打词率指标：同字数同耗时同正确率同击键数同修正次数同退格次数同标顶次数同平均码长的
两天在趋势图上看不出平均打词率的差别（例如两天各打 200 字、正确率同为
95.0、总击键同为 280、总修正同为 30、总退格同为 20、总标顶同为 50、平均码长同为
2.00 键/字，一天两场打词率均为 40.0%、一天两场打词率均为 60.0%，字数与击键、修正、退格、标顶、码长六柱同高，平均打词率
40.0% 与 60.0% 仍需心算——后者每百字多 20 字是词组上屏）。
记录本身已有 `wordTypingRate` 字段（`_normalize_record`
以 `_safe_float` 归一化；单场原值即 `typing_service._compute_word_typing_rate`
的返回值，见 `domain/services/typing_service.py`：词组字符数 / 总已输入字符数 × 100，
单位 %，落库精度 2 位小数；无词组或无输入的场打词率为 0.0，见
`domain/metrics.py`「打词率」）。
本轮：网关趋势四粒度逐周期新增 `avgWordTypingRate`——周期内各场
wordTypingRate 原值的均值，取整 1 位小数；无有效打词率的周期为 0.0，不由字数、
总击键数或平均码长反推，不是逐周期平均码长
`avgCodeLength`——`avgCodeLength` 是各场 codeLength 原值的均值，码长是每字的
平均击键数，打词率是词组字符占总已输入字符的比率；
与逐周期 `avgAccuracy` 同款均值口径（见 ADR-289），仅字段不同；
字数为 0 的场不计入——无字场无已输入字符，打词率无定义，与平均正确率
同款守卫，见 ADR-289；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate}`
二十项；`ProfileTrendChart` 指标切换补第十八项“平均打词率”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均打词率读逐周期 `avgWordTypingRate`
原值，缺失以 0 兜底）、轴上限（平均打词率走自己的
`min(100, max(5, ceil(max × 1.15)))`，与正确率、键准、平均正确率同款比率轴封顶 100）、刻度格式（平均打词率刻度为一位小数
`"%.1f"`，与耗时、正确率、速度、最高速度、键准、峰值速度、平均峰值速度与平均正确率同款；平均码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("平均打词率")`）
与柱色（平均打词率系列用主色 `primaryColor`——比率量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。

## 决策

- 网关趋势四粒度逐周期新增 `avgWordTypingRate`：周期内各场 wordTypingRate 原值
的均值（%，词组字符数 / 总已输入字符数 × 100，见 typing_service
`_compute_word_typing_rate`；缺失 / 非法 / 负值不计入，与速度同款守卫，见 ADR-259；
字数为 0 的场不计入——无字场无已输入字符，打词率无定义，与平均正确率同款守卫，见 ADR-289；
均值取整 1 位小数——打词率是百分比量纲，与平均正确率、键准同款 1 位小数；
无有效打词率的周期为 0.0，不由字数、总击键数或平均码长反推，不是逐周期平均码长
`avgCodeLength`——`avgCodeLength` 是各场 codeLength 原值的均值，码长是每字的
平均击键数，打词率是词组字符占总已输入字符的比率）
→ 趋势项键集恰二十项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate}`
→ 指标切换补第十八项平均打词率（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率，缺省字数、纯展示切换，
`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均打词率轴上限走自己的
`min(100, max(5, ceil(max × 1.15)))`、刻度 `"%.1f"`、
柱标签 `qsTr("平均打词率")`，平均码长分支 `maxAvgCodeLength` /
`"%.2f"`、
总标顶次数分支 `maxBiaoDings` /
`"%d"`、
总退格次数分支 `maxBackspaces` / `"%d"`、
总修正次数分支 `maxCorrections` / `"%d"`、
总击键数分支 `maxKeyStrokes` / `"%d"`、
字数分支 `maxChars` / `"%d"`、耗时分支 `maxTimeSeconds` /
`"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` / `"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"`、场次
分支 `maxSessions` / `"%d"`、最高速度分支 `maxMaxSpeed` /
`"%.1f"`、键准分支 `maxKeyAccuracy` / `"%.1f"`、峰值速度分支 `maxPeakSpeed` /
`"%.1f"`、平均峰值速度分支 `maxAvgPeakSpeed` / `"%.1f"` 与平均正确率
分支 `maxAvgAccuracy` / `"%.1f"` 原样不动 →
平均打词率绘图值读逐周期 `avgWordTypingRate` 原值、缺失以 0 兜底 →
平均打词率柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长仍用主色 →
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
的 10 处趋势全等断言随键集演进为二十项（含 `avgWordTypingRate`，无打词率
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
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`
的四粒度键集断言随键集演进为二十项，刻度格式断言随十八指标演进为
`metricIndex === 17` 走一位小数 `"%.1f"`，柱标签断言随十八指标演进为
`metricIndex === 16` 平均码长、末位平均打词率；
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与
`test_phase76_closure.py` 的键集全等断言（`TREND_KEY_SET`，64 号为
`TREND_KEYS`）随键集演进为二十项，
刻度格式与柱标签断言同款演进为十八指标；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py`、`test_phase64_closure.py`、
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py`、
`test_phase69_closure.py`、`test_phase70_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py`、
`test_phase75_closure.py` 与
`test_phase76_closure.py` 的指标顺序断言随十八指标演进（`METRIC_LABELS`
末位补平均打词率，顺序消息同步为十八指标）；
`test_phase64_part1_profile_trend_peak_speed.py`、
`test_phase69_part1_profile_trend_avg_peak_speed.py`、
`test_phase69_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase74_part1_profile_trend_backspaces.py`、
`test_phase75_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的分支枚举注释随演进修正为平均码长是
`metricIndex === 16` 显式分支、末位 else 为平均打词率；
`test_phase69_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的绘图值注释随演进修正为平均码长是
`metricIndex === 16` 显式分支、末位 else 读逐周期 `avgWordTypingRate` 原值；
`test_phase73_closure.py`、`test_phase74_closure.py` 与
`test_phase75_closure.py` 的轴上限注释随演进修正为平均码长是
`metricIndex === 16` 显式分支、平均打词率为末位 else 分支，并补
`maxAvgWordTypingRate` 轴上限分支存在断言；
`test_phase76_closure.py` 与
`test_phase76_part1_profile_trend_avg_code_length.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为平均码长是 `metricIndex === 16` 显式分支、
末位 else 为平均打词率，并补 `maxAvgWordTypingRate` 末位 else 分支断言与绘图值顺序断言；
其他十七分支断言仍锁 Phase 76 既定范围（平均打词率之外十七分支原样
不动），平均打词率分支由本轮新测试覆盖；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_nineteen_items_all_granularities`→
`test_trend_key_set_exactly_twenty_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py` 与
`test_phase76_closure.py` 的键集测试改名
`test_all_four_granularities_carry_nineteen_key_set`→
`test_all_four_granularities_carry_twenty_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py`、`test_phase75_closure.py` 与
`test_phase76_closure.py` 的 docstring
键集随演进为二十项。
- 编号说明：Phase 77 的 ADR 是连续的——301（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`avgWordTypingRate` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改打词率定义：逐周期平均打词率取落入该周期的各场 wordTypingRate 原值的
均值，不是各场 wordTypingRate 原值的和，也不是周期内词组字符数（那是
单场派生量）或总字数（`chars`）或平均速度（`speed`，
见 ADR-259）；不由词组字符 / 总字数反推——周期汇总比值（周期内词组字符 /
周期内总字）是另一统计量，不是本键。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设打词率列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgWordTypingRate` 只进趋势图，不进快照与明细载体。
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
`tests/test_phase77_part1_profile_trend_avg_word_typing_rate.py` 10 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、Phase 63-part1、Phase 64-part1、Phase 69-part1、Phase 71-part1、Phase 72-part1、Phase 73-part1、Phase 74-part1、Phase 75-part1、Phase 76-part1、
Phase 52/53/54/55/56/61/62/63/64/65/66/67/68/69/70/71/72/73/74/75/76
收口、趋势图组件 + 整页 + 快照组合计
586 项全过；改动文件 ruff check / format 通过；
scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3949 通过 / 26 失败 / 3 错误，连续两轮全量结果逐项一致；
失败与错误节点 29 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（通过数较 Phase 76-part2 全量
+15：+10 项本轮新增的 part1 测试，+5 项基线内
ui_probe 环境敏感节点本轮通过：test_app_scenarios_are_sandboxed、
test_scenarios_are_free_of_qml_noise、
test_scenario_subprocess_env_is_sandboxed、
test_no_unexpected_warnings、
test_scenario_engine_reports_failures_selfcheck——本轮改动为网关
趋势字段与 QML 指标切换，无法导致其通过，属基线捕获至今的环境漂移，
方向为好转而非回归；另 test_every_scenario_passes 同一节点由基线 ERROR
变为本轮 FAILED，底层原因相同——13 个场景装配均报
InvalidURL: Invalid port: ':1]' 环境性失败，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase77_part1.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase77_part1_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase77_part1.txt`）。

## 后续

- Phase 77-part1 完成；Phase 77 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、总退格次数、总标顶次数与平均码长系列之外，有逐周期平均打词率同口径系列：同字数同耗时同正确率
同击键数同修正次数同退格次数同标顶次数同平均码长不同平均打词率的两天在趋势图平均打词率指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均打词率当成平均码长或把指标画错位置。
- 至此，个人中心趋势图十八指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率）均已下发；多设备水位同步（口径未定，先定增量同步范围定义才能
立项）与 52dazi 官方格式仍为后续候选，仍待用户决策；峰值码长仍未进趋势图，属后续候选。
