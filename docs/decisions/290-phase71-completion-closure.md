# ADR-290: Phase 71 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

Phase 71-part1（ADR-289）已落地个人中心趋势图平均正确率系列：
网关趋势四粒度逐周期新增 `avgAccuracy`（周期内各场正确率原值的
均值，取整 1 位小数；无有效正确率的周期为 0.0，不由字数或总耗时
反推，与逐周期 `keyAccuracy` 同款均值口径，见 ADR-273，仅字段
不同，不是逐周期正确率 `accuracy`——`accuracy` 是周期内正确字数 /
字数）→ 趋势项键集自此恰十四项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy}`；
`ProfileTrendChart` 指标切换补第十二项“平均正确率”（字数 / 耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率，缺省字数，纯展示切换、不调桥接）→
同一柱状图按指标切换：绘图值（平均正确率读逐周期 `avgAccuracy`
原值，缺失以 0 兜底）、轴上限（平均正确率走自己的
`min(100, max(5, ceil(max × 1.15)))`，与正确率、键准同款轴封顶
100、无 100 以上刻度）、刻度格式（平均正确率刻度为一位小数
`"%.1f"`，与耗时、正确率、速度、最高速度、键准、峰值速度与平均
峰值速度同款）、柱标签（`qsTr("平均正确率")`）与柱色（平均正确率
系列用主色 `primaryColor`——比率量纲，不另设专色；错误字仍用警示色，
正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 71 完成：门禁覆盖 ADR-289/290 各一篇、鉴别例（同字数
同耗时同正确率不同各场正确率分布的两天在平均正确率指标下不再同高）、
平均正确率不是逐周期正确率、守卫口径（字数为 0 的场不计入均值分母、
脏数据钳制为 0）、取整 1 位小数、十四项键集与十二指标末位、既有十一
指标与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者 ADR-185 的决策阻塞至今
有效，后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。

## 决策

- Phase 71 收口门禁（生产代码零改动）：新增
`tests/test_phase71_closure.py` 收口门禁——ADR-289/290 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi）、part1 测试文件
仍在、ARCHITECTURE.md 宣告 Phase 71 已收口完成（ADR-290）；
鉴别例（同字数同耗时同正确率的两天在平均正确率指标下不再
同高）、平均正确率不是逐周期正确率（两场各 10 字全错与 190 字全对，
周期正确率 95.0、平均正确率 50.0）、与逐周期 `keyAccuracy` 同款
均值口径（`_mean_accuracy` 与 `_mean_key_accuracy` 同形）、字数为
0 的场不计入均值分母、脏数据 `wrongNum` 大于 `charNum` 时单场正确率
钳制为 0.0、无记录周期 0.0、均值取整 1 位小数、四粒度趋势项键集恰
十四项；十二指标顺序固定（平均峰值速度之后、模型末位为平均正确率）、
平均正确率轴上限（`maxAvgAccuracy`）走自己的
`min(100, max(5, ceil(max × 1.15)))`、刻度一位小数、柱标签末位 else
为平均正确率、绘图值读逐周期 `avgAccuracy` 原值且平均峰值速度分支在
其前、柱色主色；桥接 / 快照 / 页面链路、既有十一指标分支原样不动；
范围切换、横轴标签、柱宽分档、图表高度、无数据占位原样不动；统计卡片
十二卡、最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动；
趋势图不实例化其他个人中心组件。
- 编号说明：Phase 71 的 ADR 是连续的——289（part1），本收口为 290。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不新增统计口径：不给趋势项加新的聚合字段，不给指标切换加第十三项
指标，不改指标顺序与范围切换，不给平均正确率加排序键。
- 不做多设备水位同步：ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase71_closure.py` 20 项与既有网关趋势、
Phase 50–70 part1 与收口、Phase 71-part1、趋势图组件 + 整页 + 快照组合计 685 项
全过；改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3789 通过 / 26 失败 / 3 错误，连续两轮全量结果逐项一致；
失败与错误节点 29 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败为 0（通过数较 Phase 71-part1 全量 +25，其中 20 项为本轮
新增的收口测试，另 5 项为基线内 ui_probe 环境敏感节点本轮通过：
test_app_scenarios_are_sandboxed、test_scenarios_are_free_of_qml_noise、
test_scenario_subprocess_env_is_sandboxed、test_no_unexpected_warnings、
test_scenario_engine_reports_failures_selfcheck——本轮改动为测试与文档
零生产代码改动，无法导致其通过，属基线捕获至今的环境漂移，方向为
好转而非回归；另 test_every_scenario_passes 同一节点由基线 ERROR
变为本轮 FAILED，底层原因相同——13 个场景装配均报
InvalidURL: Invalid port: ':1]' 环境性失败，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase71_part2.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase71_part2_rerun.txt`，
失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase71_part2.txt`）。

## 后续

- Phase 71-part2 完成；Phase 71 至此收口完成：个人中心趋势图十二指标
（字数 / 总耗时 / 错误字数 / 正确字数 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率）均已下发且
门禁锁死。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均正确率当成逐周期正确率或把指标画错位置。
- 至此，个人中心三展示面（趋势图十二指标、统计卡片十二卡、最近成绩表
十列）的正确率维度均已补齐：趋势逐周期正确率（Phase 55）与平均正确率
（Phase 71）、统计卡片平均正确率（Phase 67）、最近成绩表单场正确率
（Phase 68）；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策。
