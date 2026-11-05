# ADR-259: Phase 56-part1——个人中心趋势图速度系列

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场速度 `speed`（字/分，经 `_normalize_record`
以 `_safe_float` 归一），统计卡片已在 Phase 50-part1 下发平均 /
最高速度，最近成绩表已在 Phase 51-part1 补齐单场速度列，个人
中心趋势图已在 Phase 52-part1 下发逐周期总耗时、在 Phase 53-part1
下发逐周期错误字数、在 Phase 54-part1 下发逐周期正确字数、在
Phase 55-part1 下发逐周期正确率，但趋势图仍没有速度指标：同字数
同耗时不同速度的两天在趋势图上看不出差别（例如两天各打 100 字、
耗时各 300 秒，一天平均 60 字/分、一天 180 字/分，字数与耗时两柱
同高，速度仍需心算）。本轮：网关趋势四粒度逐周期新增 `speed`——
周期内各场 `speed` 原值的均值，取整 1 位小数；无有效速度的周期为
0.0，不由字数或总耗时反推，与 `get_summary()` 的 `average_speed`
同口径（仅取整位数不同：摘要 2 位、趋势 1 位）；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed}`
八项；`ProfileTrendChart` 指标切换补第六项“速度”（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（速度读逐周期 `speed` 原值，缺失以
0 兜底）、轴上限（速度走自己的
`max(10, ceil(maxSpeed * 1.15))`，与字数 / 耗时同款轴底 10，无 100
上限，不共轴、不双轴）、刻度格式（耗时、正确率与速度刻度一位小数
`"%.1f"`，字数、错误字与正确字均为 `"%d"`）、柱标签（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度）与柱色（速度系列用主色
`primaryColor`——速率量纲，不另设专色；错误字仍用警示色，正确字仍
用成功色，字数 / 耗时 / 正确率仍用主色）。既有行为不动：范围切换
四项与缺省按天、横轴标签 `formatAxisLabel` 按 period 分支、柱宽按
条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表
高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；Bridge /
快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认个人中心趋势图是最后一个只有字数、耗时、错误字数、
正确字数与正确率、没有速度维度的趋势展示面（设置页按日趋势已有
平均耗时分图，单字轨迹已有平均耗时折线图，均不在本轮范围；最近
成绩表单场速度列与统计卡片平均 / 最高速度卡片已在 Phase 50/51
下发，均不在本轮范围）。

## 决策

- 网关趋势四粒度逐周期新增 `speed`：周期内各场 `speed` 原值的
  均值，取整 1 位小数（`_mean_speed` 静态守卫：无有效速度的周期
  返回 0.0；缺失 / 非法 / 负值 `speed` 不计入均值分母，与
  `get_summary()` 的 `average_speed` 同口径——各场 `speed` 原值
  均值，仅取整位数不同；float，不由字数或总耗时反推）
  → 趋势项键集恰八项
  `{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed}`
  → 指标切换补第六项速度（字数 / 耗时 / 错误字 / 正确字 / 正确率 /
  速度，缺省字数、纯展示切换，`metricIndex` 只读
  `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
  速度轴上限走自己的
  `max(10, ceil(maxSpeed * 1.15))`、刻度 `"%.1f"`、
  柱标签 `qsTr("速度")`，字数分支 `maxChars` / `"%d"`、耗时
  分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
  `"%d"`、正确字分支 `maxCorrectChars` / `"%d"` 与正确率分支
  `maxAccuracy` / `"%.1f"` 原样不动 →
  速度绘图值读逐周期 `speed` 原值、缺失以 0 兜底 → 速度
  柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用成功色，
  字数 / 耗时 / 正确率仍用主色 → 范围切换四项与缺省按天、横轴标签按 period
  分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
  EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
  `typingHistoryDailyTrend`、页面
  `profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
  桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
  `get_trend(self._trend_period)` → 统计卡片平均 / 最高速度卡片
  与最近成绩表速度列、设置页按日趋势 `total_ms` 与 `avg_ms` 分图、
  单字轨迹平均耗时与正确字数折线图原样不动，趋势图不实例化
  其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
  的 10 处趋势全等断言随键集演进为八项（含 `speed`，该批
  夹具均未设 `speed` 故 `speed` 均为 0.0）；
  `test_phase52_part1_profile_trend_time.py`、
  `test_phase53_part1_profile_trend_error_chars.py`、
  `test_phase54_part1_profile_trend_correct_chars.py` 与
  `test_phase55_part1_profile_trend_accuracy.py` 的四粒度
  键集断言随键集演进为八项，刻度格式断言随耗时、正确率与速度
  一位小数演进，柱标签断言随六指标演进；
  `test_phase52_closure.py`、`test_phase53_closure.py`、
  `test_phase54_closure.py` 与 `test_phase55_closure.py`
  的键集断言改名并演进为八项，刻度格式与柱标签断言随六指标演进。
- 编号说明：Phase 56 的 ADR 是连续的——259（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`speed` 只读展示，不参与排序键与窗口
  判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
  周期补 0 的语义不动。
- 不改速度定义：逐周期速度取各场 `speed` 原值的均值，不用
  字数 / 总耗时反推（`chars / timeSeconds × 60`）；摘要的
  `average_speed`（2 位）与趋势的 `speed`（1 位）只是取整位数
  不同，口径一致。
- 不改统计卡片与最近成绩表：平均 / 最高速度卡片、七卡顺序、
  取值与列数判定不动；最近成绩表六列与速度列不动；趋势图只加
  指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 的 `total_ms` 与
  `avg_ms` 分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；逐周期 `speed` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹平均耗时图：Phase 31 的平均耗时折线图口径
  （断点语义、轴底 10ms）只被本轮复用为量纲分图先例，其组件
  本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase56_part1_profile_trend_speed.py` 11 项
  与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
  Phase 55-part1、Phase 52/53/54/55 收口、趋势图组件 + 整页 +
  快照组合计 141 项全过；改动文件 ruff format 通过；ruff check
  仅 1 项既有 UP035（`typing` 导入 `Callable`，HEAD 上已存在，
  与本轮改动无关，本轮未动导入行）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3293 通过 / 28 失败 / 6 错误；失败与错误节点集与基线
  fail_after.txt 的 34 个节点完全一致，新增失败为 0（属既有
  环境性失败，见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase56_part1.txt`）。

## 后续

- Phase 56-part1 完成；Phase 56 收口属下轮候选：个人中心
  趋势图至此在字数、总耗时、错误字数、正确字数与正确率系列之外，
  有逐周期速度同口径系列：同字数同耗时不同速度的两天在趋势图速度
  指标下不再同高。下一次键集、守卫口径或指标切换语义漂移时，
  报红的是本轮测试，而不是悄悄把速度当成字数 / 总耗时反推或
  把指标画错位置。
- 至此，个人中心趋势图六指标（字数 / 总耗时 / 错误字数 /
  正确字数 / 正确率 / 速度）均已下发并逐 Phase 落地；多设备水位同步
  与 52dazi 官方格式仍为后续候选，仍待用户决策。
