# ADR-257: Phase 55-part1——个人中心趋势图正确率系列

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

历史记录自带单场字数 `charNum` 与错误字数 `wrongNum`
（均经 `_normalize_record` 以 `_safe_int` 归一、钳制非负），统计卡片
已在 Phase 50-part1 下发总耗时，最近成绩表已在 Phase 51-part1
补齐单场耗时列，个人中心趋势图已在 Phase 52-part1 下发逐周期
总耗时、在 Phase 53-part1 下发逐周期错误字数、在 Phase 54-part1
下发逐周期正确字数，但趋势图仍没有正确率指标：同字数不同
正确率的两天在趋势图上看不出差别（例如两天各打 100 字，一天
错 1 字、一天错 25 字，字数一柱同高、错误字一柱一长、正确字
一柱一短，但“正确率 99% 与 75%”仍需心算）。本轮：网关趋势四粒度
逐周期新增 `accuracy`——已归一的正确字数 / 字数 × 100，取整
1 位小数；无字周期为 0.0，不由字数或平均速度反推，与设置页
按日趋势错误率分图同款百分比口径（正确字 / 字数）；趋势项键集
自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy}`
七项；`ProfileTrendChart` 指标切换补第五项“正确率”（字数 / 耗时 /
错误字 / 正确字 / 正确率，缺省字数，纯展示切换、不调桥接）→ 同一
柱状图按指标切换：绘图值（正确率读逐周期 `accuracy` 原值，缺失以
0 兜底）、轴上限（正确率走自己的
`min(100, max(5, ceil(maxAccuracy * 1.15)))`，与设置页按日趋势
错误率分图同款 100 上限，不共轴、不双轴）、刻度格式（耗时与
正确率刻度一位小数 `"%.1f"`，字数、错误字与正确字均为 `"%d"`）、
柱标签（字数 / 耗时 / 错误字 / 正确字 / 正确率）与柱色（正确率
系列用主色 `primaryColor`——比率量纲，不另设专色；错误字仍用
警示色，正确字仍用成功色，字数 / 耗时仍用主色）。既有行为不动：
范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按 period 分支、
柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、
图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认个人中心趋势图是最后一个只有字数、耗时、错误字数
与正确字数、没有正确率维度的趋势展示面（设置页按日趋势已有
错误率分图，单字轨迹已有错误率折线图，均不在本轮范围）。

## 决策

- 网关趋势四粒度逐周期新增 `accuracy`：已归一的正确字数 /
  字数 × 100，取整 1 位小数（`_accuracy` 静态守卫：字数为 0 时
  返回 0.0；正确字数即 `chars − errors`、下限钳制为 0，与
  Phase 54-part1 `correctChars` 同款派生口径；float，不由字数
  或平均速度反推，与设置页按日趋势错误率分图同款百分比口径）
  → 趋势项键集恰七项
  `{date, period, chars, timeSeconds, errorChars, correctChars, accuracy}`
  → 指标切换补第五项正确率（字数 / 耗时 / 错误字 / 正确字 /
  正确率，缺省字数、纯展示切换，`metricIndex` 只读
  `trendMetricSelector.currentIndex`，不调桥接、不改范围）→
  正确率轴上限走自己的
  `min(100, max(5, ceil(maxAccuracy * 1.15)))`、刻度 `"%.1f"`、
  柱标签 `qsTr("正确率")`，字数分支 `maxChars` / `"%d"`、耗时
  分支 `maxTimeSeconds` / `"%.1f"`、错误字分支 `maxErrorChars` /
  `"%d"` 与正确字分支 `maxCorrectChars` / `"%d"` 原样不动 →
  正确率绘图值读逐周期 `accuracy` 原值、缺失以 0 兜底 → 正确率
  柱色用主色 `primaryColor`，错误字仍用警示色，正确字仍用成功色，
  字数 / 耗时仍用主色 → 范围切换四项与缺省按天、横轴标签按 period
  分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度 180、无数据
  EmptyState 文案均不动 → 趋势仍走页面下发的快照（Snapshot 持有
  `typingHistoryDailyTrend`、页面
  `profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
  桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
  `get_trend(self._trend_period)` → 统计卡片第七张总耗时卡片
  与最近成绩表耗时列、设置页按日趋势 `total_ms` 分图与错误率
  分图、单字轨迹错误率与正确字数折线图原样不动，趋势图不实例化
  其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
  的 10 处趋势全等断言随键集演进为七项（含 `accuracy`，该批
  夹具 `errorChars` 均为 0 故 `accuracy` 均为 100.0）；
  `test_phase52_part1_profile_trend_time.py`、
  `test_phase53_part1_profile_trend_error_chars.py` 与
  `test_phase54_part1_profile_trend_correct_chars.py` 的四粒度
  键集断言随键集演进为七项，刻度格式断言随耗时与正确率一位
  小数演进，柱标签断言随五指标演进；
  `test_phase52_closure.py`、`test_phase53_closure.py` 与
  `test_phase54_closure.py` 的键集断言改名并演进为七项，刻度
  格式与柱标签断言随五指标演进。
- 编号说明：Phase 55 的 ADR 是连续的——257（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`accuracy` 只读展示，不参与排序键与窗口
  判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
  周期补 0 的语义不动。
- 不改错误率系列：本轮只补正确率（相对量），不补逐周期
  错误率（正确率的补数）；错误率仍只在设置页按日趋势分图与
  单字轨迹错误率折线图展示，不进个人中心趋势图。
- 不改统计卡片与最近成绩表：七卡顺序、取值与列数判定不动；
  最近成绩表六列与耗时列不动；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 的 `total_ms` 与
  五张分图（含错误率分图）不动；本轮只补个人中心趋势图，
  不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；逐周期 `accuracy` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹错误率图：Phase 30 的错误率折线图口径
  （轴顶不超 100%、断点语义）只被本轮复用为轴上限规则，其组件
  本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase55_part1_profile_trend_accuracy.py` 11 项
  与既有网关趋势、Phase 52-part1、Phase 53-part1、Phase 54-part1、
  Phase 52/53/54 收口、趋势图组件 + 整页 + 快照组合计 97 项全过；
  改动文件 ruff format 通过；ruff check 有 1 项既有 UP035
 （`typing` 导入 `Callable`，HEAD 上已存在，与本轮改动无关，
  本轮未动导入行）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3260 通过 / 28 失败 / 6 错误；失败与错误节点集与基线
  fail_after.txt 的 34 个节点完全一致，新增失败为 0（属既有
  环境性失败，见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase55_part1.txt`）。

## 后续

- Phase 55-part1 完成；Phase 55 收口属下轮候选：个人中心
  趋势图至此在字数、总耗时、错误字数与正确字数系列之外，有逐
  周期正确率同口径系列：同字数不同正确率的两天在趋势图正确率
  指标下不再同高。下一次键集、守卫口径或指标切换语义漂移时，
  报红的是本轮测试，而不是悄悄把正确率当成逐周期错误率或
  把指标画错位置。
- 至此，个人中心趋势图五指标（字数 / 总耗时 / 错误字数 /
  正确字数 / 正确率）均已下发并逐 Phase 落地；多设备水位同步
  与 52dazi 官方格式仍为后续候选，仍待用户决策。
