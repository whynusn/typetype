# ADR-252: Phase 52-part2——Phase 52 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 52 只有 part1（ADR-251：个人中心趋势图总耗时系列——
历史记录自带单场耗时 `time`（秒，`SessionStat.time` 经单调时钟
累计），统计卡片已在 Phase 50-part1 下发总耗时，最近成绩表
已在 Phase 51-part1 补齐单场耗时列，但个人中心趋势图
（`ProfileTrendChart`，小时 / 天 / 周 / 月四粒度柱状图）仍只画
字数：同字数不同耗时的两天在趋势图上看不出差别。本轮：网关
趋势四粒度逐周期新增 `timeSeconds`——各记录 `time` 原值加总，
取整 1 位小数，不由字数或平均速度反推；缺失 / 非法 / 负值不计入
（与 `get_summary()` 的 `total_time_seconds` 同守卫，共用新增
`_safe_time_seconds` 静态 helper）。趋势项键集自此恰为
`{date, period, chars, timeSeconds}` 四项；`ProfileTrendChart`
头部范围切换之前新增指标切换 Segmented（字数 / 耗时，缺省字数，
纯展示切换、不调桥接）→ 同一柱状图按指标切换：绘图值（字数读
`chars`、耗时读逐周期 `timeSeconds` 原值，缺失以 0 兜底）、轴上限
（各走自己的 `max(10, ceil(max * 1.15))`，不共轴、不双轴）、刻度格式
（字数 `"%d"`、耗时 `"%.1f"` 秒一位小数，与 Phase 36/38 图表
同款一位小数口径）、柱标签（字数 / 耗时）。既有行为不动：范围切换
四项与缺省按天、横轴标签 `formatAxisLabel` 按 period 分支、柱宽
按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、
行高与图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 52 完成。编号说明：Phase 52 的 ADR
是连续的——251（part1），本收口为 252。

## 决策

- 宣告 Phase 52 完成：个人中心趋势图至此在既有字数系列之外，
  已有逐周期总耗时同口径系列——同字数不同耗时的两天在趋势图
  耗时指标下不再同高 → 趋势四粒度逐周期 `timeSeconds` 为各记录
  `time` 原值加总、取整 1 位小数、不由字数或平均速度反推
  （字数同为 100 的两天，耗时 300 秒与 1800 秒在 `timeSeconds`
  上一短一长） → 缺失 / 非法 / 负值不计入（共用
  `_safe_time_seconds` 守卫，与摘要 `total_time_seconds` 同口径）
  → 趋势项键集恰四项 `{date, period, chars, timeSeconds}` →
  指标切换 Segmented 在范围切换之前、缺省字数、纯展示切换
  （`metricIndex` 只读 `trendMetricSelector.currentIndex`，
  不调桥接、不改范围） → 耗时轴上限走自己的
  `max(10, ceil(maxTimeSeconds * 1.15))`、刻度 `"%.1f"`、
  柱标签 `qsTr("耗时")`，字数分支 `maxChars` / `"%d"` / 柱标签
  `qsTr("字数")` 原样不动 → 耗时绘图值读逐周期 `timeSeconds`
  原值、缺失以 0 兜底 → 范围切换四项与缺省按天、横轴标签按
  period 分支、柱宽分档（>30 时 0.45，否则 0.72）、图表高度
  180、无数据 EmptyState 文案均不动 → 趋势仍走页面下发的快照
  （Snapshot 持有 `typingHistoryDailyTrend`、页面
  `profileSnapshot.typingHistoryDailyTrend` 下发），组件不直绑
  桥接趋势属性，Bridge `typingHistoryDailyTrend` 仍走
  `get_trend(self._trend_period)` → 统计卡片第七张总耗时卡片
  与最近成绩表耗时列、设置页按日趋势 `total_ms` 分图原样不动，
  趋势图不实例化其他个人中心组件、不碰导出。
- 收口门禁 `tests/test_phase52_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-251 与 ADR-252 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  ARCHITECTURE.md 宣告 Phase 52 已收口完成并引用 ADR-252；
  同字数不同耗时：两天字数同为 100，耗时 300 秒与 1800 秒
  不同——字数同高，`timeSeconds` 一短一长；
  缺失 / 非法 / 负值 `time` 不计入，逐周期 `timeSeconds` 为 0.0；
  趋势项键集恰四项，四粒度同口径；
  四粒度共用 `_safe_time_seconds` 守卫（定义 + 四处调用），
  摘要 `total_time_seconds` 仍恰 5 处；
  指标切换在范围切换之前、缺省字数、两项字数 / 耗时、
  `metricIndex` 纯展示；
  耗时轴上限 / 刻度格式 / 柱标签分支固定，耗时绘图值读
  `timeSeconds` 原值、缺失以 0 兜底；
  字数分支与范围切换、横轴标签、柱宽分档、图表高度 180、
  无数据占位原样不动；
  趋势经快照下发、组件不直绑桥接；
  统计卡片总耗时卡片、最近成绩表耗时列、设置页按日趋势
  `total_ms` 分图仍在，趋势图不实例化其他组件、不碰导出。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、聚合、窗口：趋势图耗时系列是只读展示，不参与
  排序键与窗口判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）
  与无记录周期补 0 的语义不动。
- 不改统计卡片与最近成绩表：七卡顺序、取值与列数判定不动；
  最近成绩表六列与耗时列不动；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 的 `total_ms` 与
  五张分图不动；本轮只收口个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；逐周期 `timeSeconds` 只进趋势图，不进快照与明细载体。
- 不做耗时单位分档：趋势图耗时轴只画秒原值（一位小数），
  不按秒 / 分钟 / 小时分档（分档是统计卡片与最近成绩表的
  展示口径，图表沿用 Phase 36/38 原值一位小数口径）。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase52_closure.py` 15 项
  与既有 Phase 52-part1、Phase 50 收口、Phase 51 收口、网关
  与个人中心趋势图组件 + 整页 + 快照组合计 78 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3194 通过 / 28 失败 / 6 错误；失败与错误节点 34 项与
  基线 fail_after.txt 的 34 个节点逐项完全一致，新增失败为 0
  （本轮无基线节点通过；test_every_scenario_passes 为基线同款
  ERROR，根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关）。

## 后续

- Phase 52-part1 完成；Phase 52 已收口完成：个人中心
  趋势图至此在既有字数系列之外，有逐周期总耗时同口径系列：
  同字数不同耗时的两天在耗时指标下不再同高。下一次键集、
  守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
  悄悄把平均值当成逐周期总耗时或把指标画错位置。
- 至此，累计报告、按日链路各 totals 与条目、实体级 to_dict()、
  薄弱字卡片、单字轨迹文本明细与汇总行、按日趋势文本明细与
  分图、个人中心统计卡片与最近成绩表单场行、个人中心趋势图
  四粒度逐周期均已下发总耗时并逐 Phase 收口完成；多设备水位同步
  与 52dazi 官方格式仍为后续候选，仍待用户决策。
