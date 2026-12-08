# ADR-299: Phase 76-part1——个人中心趋势图平均码长系列

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

个人中心趋势图已在 Phase 52–75-part1 下发十六指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
总退格次数 / 总标顶次数），
但趋势图仍没有码长指标：同字数同耗时同正确率同击键数同修正次数同退格次数同标顶次数的
两天在趋势图上看不出平均码长的差别（例如两天各打 200 字、正确率同为
95.0、总击键同为 280、总修正同为 30、总退格同为 20、总标顶同为 50，一天两场码长均为
2.00 键/字、一天两场码长均为 2.50 键/字，字数与击键、修正、退格、标顶五柱同高，平均码长
2.00 与 2.50 仍需心算——后者每字多敲 0.50 键）。
记录本身已有 `codeLength` 字段（`_normalize_record`
以 `_safe_float` 归一化；单场原值即 `session_stat.codeLength`，
见 `domain/metrics.py`「码长」：单场击键总数 / 单场字数，单位键/字；
字数为 0 的场码长无定义，`SessionStat.codeLength` 此时为哨兵 0.0）。
本轮：网关趋势四粒度逐周期新增 `avgCodeLength`——周期内各场
codeLength 原值的均值，取整 2 位小数；无有效码长的周期为 0.0，不由字数、
总击键数或平均速度反推，不是逐周期总击键数 `keyStrokes`——
`keyStrokes` 是各场 keyStroke 原值的和，击键数计按键总数，码长是每字的
平均击键数；
与逐周期 `avgAccuracy` 同款均值口径（见 ADR-289），仅字段与取整位数不同；
字数为 0 的场不计入——码长在无字场上无定义，哨兵 0.0 不进均值分母，与平均正确率
同款守卫（见 ADR-289）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength}`
十九项；`ProfileTrendChart` 指标切换补第十七项“平均码长”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均码长读逐周期 `avgCodeLength`
原值，缺失以 0 兜底）、轴上限（平均码长走自己的
`max(5, ceil(max × 1.15))`，与错误字、正确字、场次、总击键数、
总修正次数、总退格次数与总标顶次数同款计数轴底 5、无 100 上限）、刻度格式（平均码长刻度为两位小数
`"%.2f"`，与落库精度同款；其余一位小数指标仍为 `"%.1f"`，计数指标仍为整数
`"%d"`）、
柱标签（`qsTr("平均码长")`）
与柱色（平均码长系列用主色 `primaryColor`——比率量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。

## 决策

- 网关趋势四粒度逐周期新增 `avgCodeLength`：周期内各场 codeLength 原值
的均值（键/字；缺失 / 非法 / 负值不计入，与速度同款守卫，见 ADR-259；
字数为 0 的场不计入——码长在无字场上无定义，`SessionStat.codeLength`
此时为哨兵 0.0，与平均正确率同款守卫，见 ADR-289；均值取整 2 位小数——
码长量级为个位数且落库精度为 2 位小数，见 `metrics.py` history_precision，
1 位小数会抹掉真实改进；无有效码长的周期
为 0.0，不由字数、总击键数或平均速度反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场 keyStroke 原值的和，击键数计按键
总数，码长是每字的平均击键数）
→ 趋势项键集恰十九项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength}`
→ 指标切换补第十七项平均码长（字数 / 耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长，缺省字数、纯展示切换，
`metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
平均码长轴上限走自己的
`max(5, ceil(max × 1.15))`、刻度 `"%.2f"`、
柱标签 `qsTr("平均码长")`，总标顶次数分支 `maxBiaoDings` /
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
平均码长绘图值读逐周期 `avgCodeLength` 原值、缺失以 0 兜底 →
平均码长柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数仍用主色 →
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
的 10 处趋势全等断言随键集演进为十九项（含 `avgCodeLength`，无码长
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
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`、`test_phase63_closure.py`、
`test_phase64_closure.py`、`test_phase69_closure.py`、
`test_phase71_closure.py`、`test_phase72_closure.py`、
`test_phase73_closure.py`、`test_phase74_closure.py` 与
`test_phase75_closure.py`
的四粒度键集断言随键集演进为十九项，刻度格式断言随十七指标演进为
`metricIndex === 16` 走两位小数 `"%.2f"`，柱标签断言随十七指标演进为
`metricIndex === 15` 总标顶次数、末位平均码长；
`test_phase61_closure.py`、`test_phase62_closure.py`、
`test_phase63_closure.py` 与 `test_phase64_closure.py` 的指标顺序
断言随十七指标演进；
`test_phase65_closure.py`、`test_phase66_closure.py`、
`test_phase67_closure.py`、`test_phase68_closure.py` 与
`test_phase70_closure.py` 的趋势图十六指标原样不动断言随十七指标演进；
`test_phase61_closure.py`、`test_phase62_closure.py` 与
`test_phase63_closure.py` 的柱标签链注释与 `test_phase64_closure.py`
的柱标签链注释随演进修正为总标顶次数是 `metricIndex === 15` 显式分支、
末位 else 为平均码长；
`test_phase64_part1_profile_trend_peak_speed.py`、
`test_phase69_part1_profile_trend_avg_peak_speed.py`、
`test_phase69_closure.py`、`test_phase71_closure.py` 与
`test_phase72_closure.py` 的分支枚举注释随演进修正为总标顶次数是
`metricIndex === 15` 显式分支、末位 else 为平均码长；
`test_phase69_closure.py`、`test_phase71_part1_profile_trend_avg_accuracy.py`、
`test_phase71_closure.py`、`test_phase72_part1_profile_trend_key_strokes.py`、
`test_phase72_closure.py`、`test_phase73_part1_profile_trend_corrections.py`、
`test_phase73_closure.py`、`test_phase74_part1_profile_trend_backspaces.py` 与
`test_phase74_closure.py` 的绘图值注释随演进修正为总标顶次数是
`metricIndex === 15` 显式分支、末位 else 读逐周期 `avgCodeLength` 原值；
`test_phase73_closure.py` 与
`test_phase73_part1_profile_trend_corrections.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为总标顶次数是 `metricIndex === 15` 显式分支、
末位 else 为平均码长，并补 `maxAvgCodeLength`、
`maxBiaoDings` 显式分支与绘图值顺序断言；
`test_phase74_closure.py` 与
`test_phase74_part1_profile_trend_backspaces.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为总标顶次数是 `metricIndex === 15` 显式分支、
末位 else 为平均码长，并补 `maxAvgCodeLength`、
`maxBiaoDings` 显式分支与绘图值顺序断言；
`test_phase75_closure.py` 与
`test_phase75_part1_profile_trend_biao_dings.py` 的轴上限、刻度、柱标签、
绘图值与柱色注释随演进修正为总标顶次数是 `metricIndex === 15` 显式分支、
末位 else 为平均码长，并补 `maxAvgCodeLength` 末位 else 分支断言；
其他十六分支断言仍锁 Phase 75 既定范围（平均码长之外十六分支原样
不动），平均码长分支由本轮新测试覆盖；
`test_phase63_closure.py` 的键集测试改名
`test_trend_key_set_exactly_eighteen_items_all_granularities`→
`test_trend_key_set_exactly_nineteen_items_all_granularities`；
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py` 与 `test_phase75_closure.py` 的键集测试改名
`test_all_four_granularities_carry_eighteen_key_set`→
`test_all_four_granularities_carry_nineteen_key_set`；
`test_phase64_closure.py`、`test_phase71_closure.py`、
`test_phase72_closure.py`、`test_phase73_closure.py`、
`test_phase74_closure.py` 与 `test_phase75_closure.py` 的 docstring
键集随演进为十九项。
- 编号说明：Phase 76 的 ADR 是连续的——299（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`avgCodeLength` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改码长定义：逐周期平均码长取落入该周期的各场 codeLength 原值的
均值，不是各场 codeLength 原值的和，也不是周期内总击键数（那是
`keyStrokes`，见 ADR-291）或总字数（`chars`）或平均速度（`speed`，
见 ADR-259）；不由总击键数 / 总字数反推——周期汇总比值（总击键 /
总字）是另一统计量，不是本键。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与
列数判定不动；最近成绩表十列不动（不设码长列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `avgCodeLength` 只进趋势图，不进快照与明细载体。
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
`tests/test_phase76_part1_profile_trend_avg_code_length.py` 10 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、Phase 63-part1、Phase 64-part1、Phase 69-part1、Phase 71-part1、Phase 72-part1、Phase 73-part1、Phase 74-part1、Phase 75-part1、
Phase 52/53/54/55/56/61/62/63/64
收口、Phase 65/66/67/68/69/70/71/72/73/74/75 收口、趋势图组件 + 整页 + 快照组合计
606 项全过；另补跑个人中心 QML 趋势图 / 快照 / 整页与统计卡片相关
662 项全过；改动文件 ruff check / format 通过；
scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3919 通过 / 26 失败 / 3 错误，连续两轮全量结果逐项一致；
失败与错误节点 29 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（通过数较 Phase 75-part2 全量
+10，均为本轮新增的 part1 测试；另 5 项基线内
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
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase76_part1.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase76_part1_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase76_part1.txt`）。

## 后续

- Phase 76-part1 完成；Phase 76 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、总退格次数与总标顶次数系列之外，有逐周期平均码长同口径系列：同字数同耗时同正确率
同击键数同修正次数同退格次数同标顶次数不同平均码长的两天在趋势图平均码长指标下不再同高。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均码长当成总击键数或把指标画错位置。
- 至此，个人中心趋势图十七指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 总退格次数 / 总标顶次数 / 平均码长）均已下发；多设备水位同步（口径未定，先定增量同步范围定义才能
立项）与 52dazi 官方格式仍为后续候选，仍待用户决策。
