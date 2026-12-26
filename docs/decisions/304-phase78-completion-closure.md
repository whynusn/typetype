# ADR-304: Phase 78 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

Phase 78-part1（ADR-303）已落地个人中心趋势图峰值码长系列：
网关趋势四粒度逐周期新增 `peakCodeLength`（周期内各场 peakCodeLength 原值
的最小值，取整 2 位小数；无有效峰值的周期为 0.0，不由字数、
总击键数或平均码长反推，不是逐周期平均码长 `avgCodeLength`——
`avgCodeLength` 是各场 codeLength 原值的均值，码长是每字的
平均击键数，峰值码长是周期内单场最佳码长；
与逐周期 `peakSpeed` 同款峰值口径（见 ADR-275），仅聚合方向
不同——速度取最大、码长取最小，码长越低越好；0.0 为“无峰值”哨兵，
不进最小值——否则含无峰值场的周期恒为 0.0；字数为 0 的场不计入——
无字场峰值无定义，与平均正确率同款守卫，见 ADR-289）
→ 趋势项键集自此恰二十一项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength}`；
`ProfileTrendChart` 指标切换补第十九项“峰值码长”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长，缺省字数，纯展示切换、不调桥接）→
同一柱状图按指标切换：绘图值（峰值码长读逐周期 `peakCodeLength`
原值，缺失以 0 兜底）、轴上限（峰值码长走自己的
`max(5, ceil(max × 1.15))`，与平均码长同款轴底 5、码长量纲无 100 上限）、刻度格式（峰值码长刻度为两位小数
`"%.2f"`，与平均码长同款；平均打词率仍为一位小数
`"%.1f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("峰值码长")`）
与柱色（峰值码长系列用主色 `primaryColor`——码长量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 78 完成：门禁覆盖 ADR-303/304 各一篇、鉴别例（同字数
同耗时同正确率同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率的两天在峰值码长指标下不再同高）、
峰值码长不是平均码长、与逐周期 `peakSpeed` 同款峰值口径仅聚合方向不同（速度取最大、码长取最小）、守卫口径（缺失 / 非法 / 负值不计入、0.0 哨兵不进最小值、字数为 0 的场
不计入、最小值取整 2 位小数、出项恒为 float）、无记录周期 0.0、二十一项键集与十九指标末位、
既有十八指标与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表 `peakCodeLength` 的既有 label“最长码长”与最小值语义的措辞问题仍属后续候选，本收口不动——只读展示，不改单场口径与既有文案。

## 决策

- Phase 78 收口门禁（生产代码零改动）：新增
`tests/test_phase78_closure.py` 收口门禁——ADR-303/304 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、峰值码长 label 措辞）、part1 测试文件
仍在、ARCHITECTURE.md 宣告 Phase 78 已收口完成（ADR-304）；
鉴别例（同字数同耗时同正确率同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率的两天在峰值码长指标下不再
同高）、峰值码长不是平均码长（两天平均码长同为 2.00，一天单场峰值码长 2.00、一天单场峰值码长 1.00，avgCodeLength 同高，peakCodeLength 2.00 与 1.00 不再同高）、与逐周期 `peakSpeed` 同款峰值口径（各场峰值原值取最优，仅聚合方向不同：速度取最大、码长取最小；不是各场原值的和，也不是均值，更不是最大值；缺失 peakCodeLength 的场不进最小值）、缺失 / 非法 / 负值不计入、0.0 哨兵不进最小值、字数为 0 的场不计入（无字场峰值无定义，
不进最小值）、最小值取整 2 位小数、出项恒为 float、无记录周期 0.0、二十一项键集与十九指标末位、轴上限 `maxPeakCodeLength` 走自己的 `max(5, ceil(max × 1.15))`、刻度 `"%.2f"`、
既有十八指标与邻面原样不动；
范围切换、横轴标签、柱宽分档、图表高度、无数据占位原样不动；统计卡片
十二卡、最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动；
趋势图不实例化其他个人中心组件。
- 编号说明：Phase 78 的 ADR 是连续的——303（part1），本收口为 304。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不新增统计口径：不给趋势项加新的聚合字段，不给指标切换加第二十项
指标，不改指标顺序与范围切换，不给峰值码长加排序键。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不改 `metrics.py` 注册表 `peakCodeLength` 的“最长码长”label：措辞问题属后续候选，本收口只读展示，不改单场口径与既有文案。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase78_closure.py` 20 项与既有网关趋势、Phase 50-78 part1 与收口、趋势图组件组合计
888 项全过；改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：重跑（ADR-304 与 ARCHITECTURE.md 写入后）3994 通过 / 28 失败 / 6 错误；
第一轮在 ADR/ARCH 写入前跑出 3992 通过 / 30 失败 / 6 错误，多出的 2 个失败节点
正是本轮新增的收口 ADR/ARCH 断言，两轮其余 34 节点逐项一致；
失败与错误节点 34 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（通过数较 Phase 78-part1 全量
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
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase78_part2.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase78_part2_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase78_part2.txt`。

## 后续

- Phase 78-part2 完成；Phase 78 至此收口完成：个人中心趋势图十九指标
（字数 / 总耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 /
总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长）均已下发且门禁锁死。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值码长当成平均码长或把指标画错位置。
- 至此，个人中心趋势图十九指标均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策；`metrics.py` 注册表 `peakCodeLength` label“最长码长”与最小值语义的措辞问题仍属后续候选。
