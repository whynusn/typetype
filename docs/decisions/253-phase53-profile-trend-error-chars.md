# ADR-253: Phase 53-part1——个人中心趋势图错误字数系列

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

历史记录自带单场错误字数 `wrongNum`（`SessionStat.wrong_char_count`
经 `_normalize_record` 以 `_safe_int` 归一、钳制非负），统计卡片
已在 Phase 50-part1 下发总耗时，最近成绩表已在 Phase 51-part1
补齐单场耗时列，个人中心趋势图已在 Phase 52-part1 下发逐周期
总耗时并补齐字数 / 耗时双指标切换，但趋势图仍只有字数与耗时
两个指标：同字数同耗时、错误量不同的两天在趋势图上看不出
差别（例如两天各打 100 字、各耗时 300 秒，一天错 1 字、一天
错 25 字，字数与耗时两柱同高）。本轮：网关趋势四粒度逐周期
新增 `errorChars`——各记录 `wrongNum` 原值相加（int，不由字数
或平均速度反推；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0，
与 `charNum` 同守卫）；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars}` 五项；
`ProfileTrendChart` 指标切换补第三项“错误字”（字数 / 耗时 /
错误字，缺省字数，纯展示切换、不调桥接）→ 同一柱状图按指标
切换：绘图值（错误字读逐周期 `errorChars` 原值，缺失以 0 兜底）、
轴上限（错误字走自己的 `max(5, ceil(max * 1.15))`，与 Phase 34
错误字数折线图同款轴底 5、刻度取整、无 100 上限，不共轴、
不双轴）、刻度格式（只有耗时刻度一位小数 `"%.1f"`，字数与
错误字均为 `"%d"`）、柱标签（字数 / 耗时 / 错误字）与柱色
（错误字系列用警示色 `systemCriticalColor`，与 Phase 34
错误字数折线图同款，字数 / 耗时仍用主色）。既有行为不动：
范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按 period
分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState
文案、图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均
不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认个人中心趋势图是最后一个只有字数与耗时、没有
错误字数维度的趋势展示面（设置页按日趋势已有错误率分图，
单字轨迹已有错误字数折线图，均不在本轮范围）。

## 决策

- 网关趋势四粒度逐周期新增 `errorChars`：各记录 `wrongNum`
  原值相加（int，不由字数或平均速度反推；缺失 / 非法 / 负值
  由 `_safe_int` 钳制为 0，与 `charNum` 同守卫）→ 趋势项键集
  恰五项 `{date, period, chars, timeSeconds, errorChars}` →
  指标切换补第三项错误字（字数 / 耗时 / 错误字，缺省字数、
  纯展示切换，`metricIndex` 只读 `trendMetricSelector.currentIndex`，
  不调桥接、不改范围）→ 错误字轴上限走自己的
  `max(5, ceil(maxErrorChars * 1.15))`、刻度 `"%d"`、柱标签
  `qsTr("错误字")`，字数分支 `maxChars` / `"%d"` 与耗时分支
  `maxTimeSeconds` / `"%.1f"` 原样不动 → 错误字绘图值读逐周期
  `errorChars` 原值、缺失以 0 兜底 → 错误字柱色用警示色
  `systemCriticalColor`，字数 / 耗时仍用主色 → 范围切换四项
  与缺省按天、横轴标签按 period 分支、柱宽分档（>30 时 0.45，
  否则 0.72）、图表高度 180、无数据 EmptyState 文案均不动 →
  趋势仍走页面下发的快照（Snapshot 持有
  `typingHistoryDailyTrend`、页面
  `profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
  桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
  `get_trend(self._trend_period)` → 统计卡片第七张总耗时卡片
  与最近成绩表耗时列、设置页按日趋势 `total_ms` 分图与错误率
  分图原样不动，趋势图不实例化其他个人中心组件、不碰导出。
- 演进（有意变更，非放宽）：`test_typing_history_gateway.py`
  的 `_record` 助手补 `wrong` 参数，10 处趋势全等断言随键集
  演进为五项（含 `errorChars: 0`），另增 4 项错误字聚合测试；
  `test_phase52_part1_profile_trend_time.py` 的四粒度键集断言
  随键集演进为五项，刻度格式与柱标签断言随三指标演进；
  `test_phase52_closure.py` 的键集断言改名并演进为五项，
  指标切换断言补第三项错误字，刻度格式与柱标签断言随三指标演进。
- 编号说明：Phase 53 的 ADR 是连续的——253（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`errorChars` 只读展示，不参与排序键与窗口
  判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
  周期补 0 的语义不动。
- 不改错误率系列：本轮只补错误字数（绝对量），不补逐周期
  错误率（相对量）；错误率仍只在设置页按日趋势分图与单字
  轨迹错误率折线图展示，不进个人中心趋势图。
- 不改统计卡片与最近成绩表：七卡顺序、取值与列数判定不动；
  最近成绩表六列与耗时列不动；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 的 `total_ms` 与
  五张分图（含错误率分图）不动；本轮只补个人中心趋势图，
  不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；逐周期 `errorChars` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹错误字数图：Phase 34 的错误字数折线图口径
  （轴底 5、刻度取整、无 100 上限）只被本轮复用为轴规则，
  其组件本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase53_part1_profile_trend_error_chars.py`
  9 项与既有网关趋势、Phase 52-part1、Phase 52 收口、Phase 50/51
  收口、趋势图组件 + 整页 + 快照组合计 89 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3210 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
  全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
  （5 个基线节点本轮通过，属环境波动；
  test_every_scenario_passes 由基线 ERROR 变为 FAILED，根因同为
  ui_probe 场景装配 InvalidURL 环境问题，与本轮改动无关）。

## 后续

- Phase 53-part1 完成；Phase 53 收口属下轮候选：个人中心
  趋势图至此在字数与总耗时系列之外，有逐周期错误字数同口径
  系列：同字数同耗时、错误量不同的两天在趋势图错误字指标下
  不再同高。下一次键集、守卫口径或指标切换语义漂移时，报红的
  是本轮测试，而不是悄悄把错误率当成逐周期错误字数或把指标
  画错位置。
- 至此，个人中心趋势图三指标（字数 / 总耗时 / 错误字数）均已
  下发并逐 Phase 落地；多设备水位同步与 52dazi 官方格式仍为
  后续候选，仍待用户决策。
