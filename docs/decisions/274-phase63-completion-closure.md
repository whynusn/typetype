# ADR-274: Phase 63-part2——Phase 63 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

Phase 63 只有 part1（ADR-273：个人中心趋势图平均键准系列——统计卡片
已在 Phase 50-part1 下发平均键准，统计卡片亦有平均键准
（`get_summary()` 的 `average_key_accuracy`——各场 `keyAccuracy` 原值的
均值），最近成绩表亦有单场键准列（行内 `keyAccuracy` 原值，一位小数、
单位 `%`），个人中心趋势图已在 Phase 52-part1 下发逐周期总耗时、在
Phase 53-part1 下发逐周期错误字数、在 Phase 54-part1 下发逐周期
正确字数、在 Phase 55-part1 下发逐周期正确率、在 Phase 56-part1
下发逐周期速度、在 Phase 61-part1 下发逐周期场次、在 Phase 62-part1
下发逐周期最高速度，但趋势图仍没有键准指标：同字数同正确率的两天在
趋势图上看不出击键准确率的差别（例如两天各打 100 字、正确率同为 90%，
一天两场键准 80 与 100、一天一场 95，正确率两柱同高，键准仍需心算）。
本轮：网关趋势四粒度逐周期新增 `keyAccuracy`——周期内各场
`keyAccuracy` 原值的均值，取整 1 位小数；无有效键准的周期为 0.0，
不由字数或正确率反推，与 `get_summary()` 的
`average_key_accuracy` 同口径（摘要平均键准即全部记录 `keyAccuracy`
的均值；不是字符正确率 `accuracy`——键准是击键准确率
（`SessionStat.keyAccuracy`，击键数为 0 时为 100.0，下限钳制为 0），
正确率是字符正确字数占比）；趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy}`
十一项；`ProfileTrendChart` 指标切换补第九项“键准”（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准，缺省字数，
纯展示切换、不调桥接）→ 同一柱状图按指标切换：绘图值（键准读逐周期
`keyAccuracy` 原值，缺失以 0 兜底）、轴上限（键准走自己的
`min(100, max(5, ceil(max × 1.15))`，与正确率同款封顶 100、轴底 5、
刻度一位小数，无 100 以上柱）、刻度格式（键准刻度为一位小数 `\"%.1f\"`，
与耗时、正确率、速度与最高速度同款）、柱标签（字数 / 耗时 / 错误字 /
正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准）与柱色（键准系列用主色
`primaryColor`——比率量纲，不另设专色；错误字仍用警示色，正确字仍用
成功色，字数 / 耗时 / 正确率 / 速度 / 场次 / 最高速度仍用主色）。
既有行为不动：范围切换四项与缺省按天、横轴标签 `formatAxisLabel` 按
period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState
文案、图表高度 180、快照下发链路（组件不直绑桥接趋势属性）均不动；
Bridge / 快照 / 页面零改动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 63 完成。编号说明：Phase 63 的 ADR
是连续的——273（part1），本收口为 274。

## 决策

- 宣告 Phase 63 完成：个人中心趋势图至此在字数、总耗时、错误字数、
  正确字数、正确率、速度、场次与最高速度系列之外，已有逐周期平均键准
  同口径系列：同字数同正确率不同键准的两天在趋势图键准指标下不再同高 →
  网关趋势四粒度逐周期 `keyAccuracy` 为周期内各场 `keyAccuracy` 原值的
  均值（float，取整 1 位小数；缺失 / 非法 / 负值不计入，与平均速度
  同款守卫；无有效键准的周期为 0.0，不由字数或正确率反推，与
  `get_summary()` 的 `average_key_accuracy` 同口径——摘要平均键准即
  全部记录 `keyAccuracy` 的均值（取整 2 位），趋势平均键准即逐周期
  `keyAccuracy` 的均值（取整 1 位），仅取整位数不同；不是字符正确率
  `accuracy`——键准是击键准确率，正确率是字符正确字数占比） →
  趋势项键集恰十一项
  `{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy}`
  → `ProfileTrendChart` 指标切换九项顺序固定为字数 / 耗时 / 错误字 /
  正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准，缺省字数、纯展示切换，
  `metricIndex` 只读 `trendMetricSelector.currentIndex`，不调桥接、
  不改范围 →
  键准轴上限走自己的
  `min(100, max(5, ceil(maxKeyAccuracy * 1.15)))`、刻度 `\"%.1f\"`、
  柱标签链末位 `qsTr(\"键准\")`，字数分支 `maxChars` / `\"%d\"`、耗时
  分支 `maxTimeSeconds` / `\"%.1f\"`、错误字分支 `maxErrorChars` /
  `\"%d\"`、正确字分支 `maxCorrectChars` / `\"%d\"`、正确率分支
  `maxAccuracy` / `\"%.1f\"`、速度分支 `maxSpeed` / `\"%.1f\"`、场次
  分支 `maxSessions` / `\"%d\"` 与最高速度分支 `maxMaxSpeed` / `\"%.1f\"`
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
- 收口门禁 `tests/test_phase63_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-273 与 ADR-274 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  ARCHITECTURE.md 宣告 Phase 63 已收口完成并引用 ADR-274；
  同字数同正确率不同键准：两天各打 100 字、正确率同为 90%，
  一天两场键准 80 与 100、一天一场 95——正确率两柱同高时
  键准 90.0 与 95.0 不再同高；
  同一天内三场键准 80、100 与 90 时摘要 `average_key_accuracy`
  90.0 与趋势当日 `keyAccuracy` 90.0 同口径；
  键准只取各场 `keyAccuracy` 原值的均值：两场字数 / 错误字数相同
  （正确率同为 90.0）、键准各 70 与 90 时平均键准为 80.0；
  趋势项键集四粒度恰十一项；
  指标切换九项顺序固定键准末位、缺省字数、纯展示切换；
  键准轴上限 `min(100, max(5, ceil(maxKeyAccuracy * 1.15)))`、刻度 `\"%.1f\"`、
  绘图值读逐周期 `keyAccuracy` 原值、缺失以 0 兜底；
  柱标签链末位键准、柱色链只有错误字警示色与正确字成功色、其余
  （含键准）均走主色；
  既有八指标分支、范围切换、横轴标签、柱宽分档、无数据占位、
  快照下发链路原样不动；
  统计卡片九张（平均键准卡片仍在）、最近成绩表八列、设置页按日
  趋势 `total_ms` / `avg_ms` 分图、单字轨迹错误字数与正确字数图
  仍在，趋势图不实例化其他个人中心组件、不碰导出。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、聚合、窗口：逐周期平均键准是只读展示，不参与排序键与
  窗口判定；趋势窗口（小时 24 / 天 30 / 周 12 / 月 12）与无记录
  周期补 0 的语义不动。
- 不改键准定义：逐周期平均键准取落入该周期的各场 `keyAccuracy`
  原值的均值，不是字符正确率 `accuracy`（正确字数 / 字数）；摘要的
  `average_key_accuracy` 与趋势的 `keyAccuracy` 口径一致——前者是全库
  `keyAccuracy` 的均值（取整 2 位），后者是逐周期 `keyAccuracy` 的
  均值（取整 1 位）。
- 不改统计卡片与最近成绩表：平均键准卡片、九卡顺序、
  取值与列数判定不动；最近成绩表八列不动（键准列为单场键准，
  不设平均键准列）；趋势图只加指标切换，不动二者。
- 不改设置页按日趋势：`build_daily_totals` 的 `total_ms` 与
  `avg_ms` 分图不动；本轮只收口个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；逐周期 `keyAccuracy` 只进趋势图，不进快照与明细载体。
- 不改单字轨迹错误字数与正确字数图：Phase 34 / 35 的折线图口径
  （断点语义、轴底）只被本轮复用为量纲分图先例，其组件
  本身一行不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase63_closure.py` 17 项
  与既有 Phase 63-part1、Phase 52-part1、Phase 53-part1、Phase 54-part1、
  Phase 55-part1、Phase 56-part1、Phase 61-part1、Phase 62-part1、Phase 52/53/54/55/56/61/62
  收口、网关趋势、趋势图组件 + 整页 + 快照组合计 237 项全过；改动文件 ruff check /
  format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3525 通过 / 28 失败 / 6 错误；失败与错误节点 34 项
  与基线 fail_after.txt 34 个节点逐项完全一致，新增失败为 0
  （与 part1 全量相比，5 个基线节点由通过翻回失败 / 错误：
  test_isolation 2 项、test_qml_smoke 1 项、test_scenario 2 项，
  属既有环境性失败的波动，本轮生产代码零改动）；
  总数较 part1 全量 +17 项，恰为本轮新增的 17 项收口测试
  （见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase63_part2.txt`）。

## 后续

- Phase 63-part1 完成；Phase 63 已收口完成：个人中心
  趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次与
  最高速度系列之外，有逐周期平均键准同口径系列：同字数同正确率不同键准的
  两天在趋势图键准指标下不再同高。下一次键集、守卫口径或指标
  切换语义漂移时，报红的是本轮测试，而不是悄悄把键准当成字符正确率或
  把指标画错位置。
- 至此，个人中心趋势图九指标（字数 / 总耗时 / 错误字数 /
  正确字数 / 正确率 / 速度 / 场次 / 最高速度 / 键准）均已下发并逐 Phase 收口完成；多设备水位同步
  与 52dazi 官方格式仍为后续候选，仍待用户决策。
