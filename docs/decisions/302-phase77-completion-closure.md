# ADR-302: Phase 77 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

Phase 77-part1（ADR-301）已落地个人中心趋势图平均打词率系列：
网关趋势四粒度逐周期新增 `avgWordTypingRate`（周期内各场 wordTypingRate 原值
的均值，取整 1 位小数；无有效打词率的周期为 0.0，不由字数、
总击键数或平均码长反推，不是逐周期平均码长 `avgCodeLength`——
`avgCodeLength` 是各场 codeLength 原值的均值，码长是每字的
平均击键数，打词率是词组字符占总已输入字符的比率；
与逐周期 `avgAccuracy` 同款均值口径（见 ADR-289），仅字段
不同；字数为 0 的场不计入——无字场无已输入字符，打词率无定义，
与平均正确率同款守卫，见 ADR-289）
→ 趋势项键集自此恰二十项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate}`；
`ProfileTrendChart` 指标切换补第十八项“平均打词率”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率，缺省字数，纯展示切换、不调桥接）→
同一柱状图按指标切换：绘图值（平均打词率读逐周期 `avgWordTypingRate`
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
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 77 完成：门禁覆盖 ADR-301/302 各一篇、鉴别例（同字数
同耗时同正确率同击键数同修正次数同退格次数同标顶次数同平均码长的两天在平均打词率指标下不再同高）、
平均打词率不是平均码长、与逐周期 `avgAccuracy` 同款均值口径（不是各场原值的和，
也不是周期汇总比值）、守卫口径（缺失 / 非法 / 负值不计入、字数为 0 的场
不计入、均值取整 1 位小数、出项恒为 float）、无记录周期 0.0、二十项键集与十八指标末位、
既有十七指标与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。

## 决策

- Phase 77 收口门禁（生产代码零改动）：新增
`tests/test_phase77_closure.py` 收口门禁——ADR-301/302 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi）、part1 测试文件
仍在、ARCHITECTURE.md 宣告 Phase 77 已收口完成（ADR-302）；
鉴别例（同字数同耗时同正确率同击键数同修正次数同退格次数同标顶次数同平均码长的两天在平均打词率指标下不再
同高）、平均打词率不是平均码长（两天平均码长同为 2.00，一天两场打词率均为
40.0%、一天两场打词率均为 60.0%，avgCodeLength 同高，avgWordTypingRate 40.0 与 60.0 不再同高）、与逐周期 `avgAccuracy` 同款均值口径（各场原值
的均值，取整 1 位小数，仅字段不同；不是各场原值的和，也不是周期汇总比值；
缺失 wordTypingRate 的场不进均值分母）、缺失 / 非法 / 负值不计入、字数为 0 的场不计入（无字场打词率无定义，
不进均值分母）、均值取整 1 位小数、出项恒为 float、无记录周期 0.0、二十项键集与十八指标末位、轴上限 `maxAvgWordTypingRate` 走自己的 `min(100, max(5, ceil(max × 1.15)))`、刻度 `"%.1f"`、
既有十七指标与邻面原样不动；
范围切换、横轴标签、柱宽分档、图表高度、无数据占位原样不动；统计卡片
十二卡、最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动；
趋势图不实例化其他个人中心组件。
- 编号说明：Phase 77 的 ADR 是连续的——301（part1），本收口为 302。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不新增统计口径：不给趋势项加新的聚合字段，不给指标切换加第十九项
指标，不改指标顺序与范围切换，不给平均打词率加排序键。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase77_closure.py` 20 项与既有网关趋势、
Phase 50-77 part1 与收口、趋势图组件 + 整页 + 快照组合计
865 项全过；改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3964 通过 / 28 失败 / 6 错误，连续两轮全量结果逐项一致；
失败与错误节点 34 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（通过数较 Phase 77-part1 全量
+15：+20 项本轮新增的收口测试，−5 项基线内
ui_probe 环境敏感节点本轮由通过变回失败：test_app_scenarios_are_sandboxed、
test_scenarios_are_free_of_qml_noise、
test_scenario_subprocess_env_is_sandboxed、
test_no_unexpected_warnings、
test_scenario_engine_reports_failures_selfcheck——本轮改动为测试与文档
零生产代码改动，无法导致其失败，属基线捕获至今的环境漂移，方向为
不利而非回归，失败状态与基线 fail_after.txt 逐项一致；
另 test_every_scenario_passes 同一节点由 part1 的 FAILED 变为本轮
ERROR，底层原因相同——13 个场景装配均报
InvalidURL: Invalid port: ':1]' 环境性失败，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase77_part2.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase77_part2_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase77_part2.txt`。

## 后续

- Phase 77-part2 完成；Phase 77 至此收口完成：个人中心趋势图十八指标
（字数 / 总耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 /
总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率）均已下发且门禁锁死。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均打词率当成平均码长或把指标画错位置。
- 至此，个人中心趋势图十八指标均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策；峰值码长仍未进趋势图，属后续候选。
