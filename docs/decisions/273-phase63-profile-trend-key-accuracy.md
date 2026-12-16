# ADR-273: Phase 63-part1——个人中心趋势图平均键准系列

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

统计卡片已在 Phase 50-part1 下发平均键准，统计卡片亦有平均键准
（`get_summary()` 的 `average_key_accuracy`——各场 `keyAccuracy` 原值的
均值），最近成绩表亦有单场键准列（行内 `keyAccuracy` 原值，一位小数、
单位 `%`），个人中心趋势图已在 Phase 52-part1 下发逐周期总耗时、在
Phase 53-part1 下发逐周期错误字数、在 Phase 54-part1 下发逐周期
正确字数、在 Phase 55-part1 下发逐周期正确率、在 Phase 56-part1 下发
逐周期速度、在 Phase 61-part1 下发逐周期场次、在 Phase 62-part1 下发
逐周期最高速度，但趋势图仍没有键准指标：同字数同正确率的两天在趋势图
上看不出击键准确率的差别（例如两天各打 100 字、正确率同为 90%，一天
两场键准 80 与 100、一天一场 95，正确率两柱同高，键准仍需心算）。
本轮：网关趋势四粒度逐周期新增 `keyAccuracy`——周期内各场 `keyAccuracy`
原值的均值，取整 1 位小数；无有效键准的周期为 0.0，不由字数或正确率反推，
与 `get_summary()` 的 `average_key_accuracy` 同口径（摘要平均键准即
全部记录 `keyAccuracy` 的均值）；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy}`
十一项；`ProfileTrendChart` 指标切换补第九项“键准”（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准，缺省字数，
纯展示切换、不调桥接）→ 同一柱状图按指标切换：绘图值（键准读逐周期
`keyAccuracy` 原值，缺失以 0 兜底）、轴上限（键准走自己的
`min(100, max(5, ceil(max × 1.15)))`，与正确率同款封顶 100、轴底 5、
刻度一位小数，无 100 以上柱）、刻度格式（键准刻度为一位小数 `"%.1f"`，
与耗时、正确率、速度与最高速度同款）、柱标签（字数 / 耗时 / 错误字 /
正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准）与柱色（键准系列用主色
`primaryColor`——比率量纲，不另设专色；错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度仍用主色）。
既有行为不动：范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按
period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState
文案、图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。

## 决策

- 网关趋势四粒度逐周期新增 `keyAccuracy`：周期内各场 `keyAccuracy` 原值
的均值（float，取整 1 位小数；缺失 / 非法 / 负值不计入，与平均速度
同款守卫；无有效键准的周期为 0.0，不由字数或正确率反推，与
`get_summary()` 的 `average_key_accuracy` 同口径——摘要平均键准即
全部记录 `keyAccuracy` 的均值（取整 2 位），趋势平均键准即逐周期
`keyAccuracy` 的均值（取整 1 位），仅取整位数不同；不是字符正确率
`accuracy`——键准是击键准确率（`SessionStat.keyAccuracy`，击键数
为 0 时为 100.0，下限钳制为 0），正确率是字符正确字数占比）
→ 趋势项键集恰十一项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy}`
→ 指标切换补第九项键准（字数 / 耗时 / 错误字 / 正确字 / 正确率 /
速度 / 场次 / 最高速度 / 键准，缺省字数、纯展示切换，`metricIndex` 只读
`trendMetricSelector.currentIndex`，不调桥接、不改范围）→
键准轴上限走自己的
`min(100, max(5, ceil(maxKeyAccuracy * 1.15)))`、刻度 `"%.1f"`、
柱标签 `qsTr("键准")`，字数分支 `maxChars` / `"%d"`、耗时
分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
`"%d"`、正确字分支 `maxCorrectChars` / `"%d"`、正确率分支
`maxAccuracy` / `"%.1f"`、速度分支 `maxSpeed` / `"%.1f"`、场次
分支 `maxSessions` / `"%d"` 与最高速度分支 `maxMaxSpeed` / `"%.1f"`
原样不动 → 键准绘图值读逐周期 `keyAccuracy` 原值、缺失以 0 兜底 →
键准柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用成功色，
字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度仍用主色 → 范围切换四项与缺省按天、横轴标签按 period
分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
`typingHistoryDailyTrend`、页面
`profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
`get_trend(self._trend_period)` → 统计卡片平均键准卡片
与最近成绩表八列、设置页按日趋势与单字轨迹各分图原样不动，趋势图不实例化
其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
的 10 处趋势全等断言随键集演进为十一项（含 `keyAccuracy`，无键准记录
时为 0.0）；
`test_phase52_part1_profile_trend_time.py`、
`test_phase53_part1_profile_trend_error_chars.py`、
`test_phase54_part1_profile_trend_correct_chars.py`、
`test_phase55_part1_profile_trend_accuracy.py`、
`test_phase56_part1_profile_trend_speed.py`、
`test_phase61_part1_profile_trend_sessions.py`、
`test_phase62_part1_profile_trend_max_speed.py` 与
`test_phase52_closure.py`、`test_phase53_closure.py`、
`test_phase54_closure.py`、`test_phase55_closure.py`、
`test_phase56_closure.py`、`test_phase61_closure.py`、
`test_phase62_closure.py`
的四粒度键集断言随键集演进为十一项，刻度格式断言随九指标演进为
`metricIndex === 8` 走一位小数，柱标签断言随九指标演进为
`metricIndex === 7` 最高速度、末位键准；
`test_phase61_closure.py` 与 `test_phase62_closure.py` 的指标顺序断言
随九指标演进；
`test_phase62_part1_profile_trend_max_speed.py` 的末位 else 注释随
演进修正为最高速度是 `metricIndex === 7` 显式分支、末位 else 为键准。
- 编号说明：Phase 63 的 ADR 是连续的——273（part1），收口
属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`keyAccuracy` 只读展示，不参与排序键与窗口
判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
周期补 0 的语义不动。
- 不改键准定义：逐周期平均键准取落入该周期的各场 `keyAccuracy`
原值的均值，不是字符正确率 `accuracy`（正确字数 / 字数）；摘要的
`average_key_accuracy` 与趋势的 `keyAccuracy` 口径一致——前者是全库
`keyAccuracy` 的均值（取整 2 位），后者是逐周期 `keyAccuracy` 的
均值（取整 1 位）。
- 不改统计卡片与最近成绩表：平均键准卡片、九卡顺序、
取值与列数判定不动；最近成绩表八列不动（键准列为单场键准，
不设平均键准列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
均不动；逐周期 `keyAccuracy` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹各分图：平均耗时 / 击键数 / 错误率等分图口径
（断点语义、轴底）只被本轮复用为量纲分图先例，其组件
本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
`tests/test_phase63_part1_profile_trend_key_accuracy.py` 11 项
与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、Phase 52/53/54/55/56/61/62
收口、趋势图组件 + 整页 + 快照组合计 231 项全过；改动文件 ruff check /
format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3513 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
均为基线 fail_after.txt 34 个节点的子集，新增失败为 0
（5 个基线节点本轮通过，属既有环境性失败的波动；唯一类别变化的节点是
`tests/ui_probe/test_scenario.py::test_every_scenario_passes`
（基线为 ERROR，现为 FAILED），为同一基线节点、既有环境性
问题：13 个 app 场景装配失败均为
`httpx.InvalidURL: Invalid port: ':1]'`，与本轮改动无关（属既有
环境性失败，见本轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase63_part1.txt`）。

## 后续

- Phase 63-part1 完成；Phase 63 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次与
最高速度系列之外，有逐周期平均键准同口径系列：同字数同正确率不同键准的
两天在趋势图键准指标下不再同高。下一次键集、守卫口径或指标
切换语义漂移时，报红的是本轮测试，而不是悄悄把键准当成字符正确率或
把指标画错位置。
- 至此，个人中心趋势图九指标（字数 / 总耗时 / 错误字数 /
正确字数 / 正确率 / 速度 / 场次 / 最高速度 / 键准）均已下发；多设备水位同步
与 52dazi 官方格式仍为后续候选，仍待用户决策。
