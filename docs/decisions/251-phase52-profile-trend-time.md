# ADR-251: Phase 52-part1——个人中心趋势图总耗时系列

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

历史记录自带单场耗时 `time`（秒，`SessionStat.time` 经单调时钟
累计，见 ADR-144；`build_history_record` 经指标注册表写出，
`TypingHistoryGateway._normalize_record` 以 `_safe_float` 接住），
统计卡片已在 Phase 50-part1（ADR-247）下发总耗时，最近成绩表
已在 Phase 51-part1（ADR-249）补齐单场耗时列，但个人中心趋势图
（`ProfileTrendChart`，小时 / 天 / 周 / 月四粒度柱状图）仍只画
字数：同字数不同耗时的两天在趋势图上看不出差别——与 Phase 36–51
补齐各展示面总耗时的缺口同款，只是位置在趋势图的绘图指标。
实地核对确认载体缺失而非展示缺失：`TypingHistoryGateway.get_trend`
四粒度方法只聚合 `charNum`，趋势项键集恰为
`{date, period, chars}`，无任何耗时字段；Bridge
`typingHistoryDailyTrend` 直返 `get_trend()`，快照 / 页面链路
原样可用，只缺逐周期耗时聚合与图表指标切换。

## 决策

- 载体口径：趋势四粒度逐周期新增 `timeSeconds`——各记录 `time`
  原值加总，取整 1 位小数，不由字数或平均速度反推；缺失 / 非法 /
  负值不计入（与 `get_summary()` 的 `total_time_seconds` 同守卫，
  共用新增 `_safe_time_seconds` 静态 helper）。鉴别例：字数同为
  100 的两天，耗时 300 秒与 1800 秒在 `timeSeconds` 上一短一长。
  趋势项键集自此恰为 `{date, period, chars, timeSeconds}` 四项。
- 实现：网关四粒度方法各加一对并行累加桶（字数桶不动，另加
  `*_time` 桶）→ 逐周期 `round(..., 1)` 写出；Bridge / 快照 /
  页面零改动（`typingHistoryDailyTrend` 直返 `get_trend()`，新键
  自动随快照下发）。
- 展示口径：`ProfileTrendChart` 头部范围切换之前新增指标切换
  Segmented（字数 / 耗时，缺省字数，纯展示切换、不调桥接）→
  同一柱状图按指标切换：绘图值（字数读 `chars`、耗时读逐周期
  `timeSeconds` 原值，缺失以 0 兜底）、轴上限（各走自己的
  `max(10, ceil(max * 1.15))`，不共轴、不双轴）、刻度格式
  （字数 `"%d"`、耗时 `"%.1f"` 秒一位小数，与 Phase 36/38 图表
  同款一位小数口径）、柱标签（字数 / 耗时）。
- 既有行为不动：范围切换四项与缺省按天、横轴标签
  `formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时
  0.45，否则 0.72）、无数据 EmptyState 文案、行高与图表高度
  180、快照下发链路（组件不直绑桥接趋势属性）均不动。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改记录写入与归一化：`time` 的产生（单调时钟累计）与
  `_normalize_record` 不动，本轮只读聚合；旧记录缺 `time` 时
  趋势耗时为 0.0，不回填、不迁移。
- 不改摘要与统计卡片：`get_summary()` 的 `total_time_seconds`
  五处口径不动，统计卡片第七张总耗时卡片不动；最近成绩表
  六列与耗时列不动。
- 不改设置页按日趋势：`build_daily_totals` 的 `total_ms` 与
  五张分图不动；本轮只补个人中心趋势图，不碰设置页。
- 不做耗时单位分档：趋势图耗时轴只画秒原值（一位小数），不按
  秒 / 分钟 / 小时分档（分档是统计卡片与最近成绩表的展示口径，
  图表沿用 Phase 36/38 原值一位小数口径）。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。

## 演进说明（旧门禁的有意变更，非悄悄放宽）

- `tests/test_typing_history_gateway.py` 四处趋势全等断言随键集
  演进为四项（含 `timeSeconds: 0.0`，因该文件注入记录无 `time`
  字段）；另增四项时间聚合测试（按日加总与取整、缺失非法负值
  不计入、同字数不同耗时鉴别、四粒度同口径）。
- `tests/test_phase50_closure.py` 两处断言同步演进：
  `test_total_time_not_leaked_into_trend_or_recent` 保留
  `TotalTimeSeconds`（摘要级属性名）不进趋势图与最近成绩表的
  断言，并增补趋势图含逐周期 `timeSeconds` 的断言；
  `test_gateway_total_time_only_in_summary` 保留摘要
  `total_time_seconds` 恰 5 处的断言，并增补趋势四粒度走共用
  守卫 `_safe_time_seconds` 与写出 `"timeSeconds"` 的断言。
  此演进与 Phase 39→40 收口断言同步演进（ADR-227 注）同款。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase52_part1_profile_trend_time.py`（8 项）与既有
  `test_typing_history_gateway`（8 项，含新增 4 项时间聚合）、
  `test_phase50_closure`、`test_phase51_closure`、
  `test_qml_profile_trend_chart`、`test_qml_profile_page_complete`、
  `test_qml_profile_snapshot` 组合计 63 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3184 通过 / 26 失败 / 3 错误；失败与错误节点 29 项按
  测试身份全在基线 34 个节点内，新增失败为 0（另 5 个基线节点
  本轮通过，属环境波动；test_every_scenario_passes 由基线 ERROR
  变为 FAILED，根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关）。

## 后续

- Phase 52-part1 完成；Phase 52 收口为后续候选：把本轮
  趋势耗时载体与指标切换不变量固化为自动化门禁并宣告 Phase 52
  完成。
- 至此，累计报告、按日链路各 totals 与条目、实体级 to_dict()、
  薄弱字卡片、单字轨迹文本明细与汇总行、按日趋势文本明细与
  分图、个人中心统计卡片与最近成绩表单场行、个人中心趋势图
  四粒度逐周期均已下发总耗时；多设备水位同步与 52dazi 官方格式
  仍为后续候选，仍待用户决策。
