# ADR-312: Phase 82 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

Phase 82-part1（ADR-311）已落地个人中心趋势图平均击键系列：
网关趋势四粒度逐周期新增 `avgKeyStroke`（周期内各场 keyStroke 原值的
均值，取整 1 位小数；无有效击键速率的周期为 0.0，不由字数、
总击键数或平均速度反推，不是逐周期总击键数 `keyStrokes`——`keyStrokes`
是各场 keyStroke 原值的和（int），平均击键是各场击键速率的均值；也不是逐周期峰值击键 `peakKeyStroke`——`peakKeyStroke` 是各场 peakKeyStroke 原值的最大值（键/秒），
平均击键是各场整场击键速率的均值；也不是逐周期平均峰值击键 `avgPeakKeyStroke`——`avgPeakKeyStroke`
是各场 peakKeyStroke 原值的均值，平均击键是各场 keyStroke 原值的均值；与逐周期 `speed` 同款均值口径（见 ADR-259），
仅字段不同；缺失 / 非法 / 负值不计入，与速度同款守卫，见 ADR-259；0.0 计入均值——time 为 0 的场 keyStroke 记 0.0 是落库值本身，不是
`avgPeakCodeLength` 那种 inf 转 0.0 的“无峰值”哨兵（见 ADR-305），与
`speed` 同款，见 ADR-259；新增各粒度 `key_stroke_rates` 列表收集，不复用总击键数的 int 求和字典）
→ 趋势项键集自此恰二十五项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, backspaces, biaoDings, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke}`；
`ProfileTrendChart` 指标切换补第二十三项“平均击键”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键，缺省字数，纯展示切换、不调桥接）→
同一柱状图按指标切换：绘图值（平均击键读逐周期 `avgKeyStroke`
原值，缺失以 0 兜底）、轴上限（平均击键走自己的
`max(10, ceil(max × 1.15))`，与平均峰值击键同款轴底 10、速率量纲无 100 上限）、刻度格式（平均击键刻度为一位小数
`"%.1f"`，与平均峰值击键同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）、
柱标签（`qsTr("平均击键")`）
与柱色（平均击键系列用主色 `primaryColor`——速率量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，
否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 82 完成：门禁覆盖 ADR-311/312 各一篇、鉴别例（同字数
同耗时同正确率同速度同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键的两天在平均击键指标下不再同高）、
平均击键不是峰值击键、不是平均峰值击键、不是总击键数、与逐周期 `speed` 同款均值口径（仅字段不同）、守卫口径（缺失 / 非法 / 负值不计入、0.0 计入均值、均值取整 1 位小数、出项恒为 float）、无记录周期 0.0、二十五项键集与二十三指标末位、
既有二十二指标与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表 `peakCodeLength` 的既有 label“最长码长”与最小值语义的措辞问题仍属后续候选，本收口不动——只读展示，不改单场口径与既有文案。

## 决策

- Phase 82 收口门禁（生产代码零改动）：新增
`tests/test_phase82_closure.py` 收口门禁——ADR-311/312 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、峰值码长 label 措辞）、part1 测试文件
仍在、ARCHITECTURE.md 宣告 Phase 82 已收口完成（ADR-312）；
鉴别例（同字数同耗时同正确率同速度同击键数同修正次数同退格次数同标顶次数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同峰值击键同平均峰值击键的两天在平均击键指标下不再
同高）、平均击键不是峰值击键（一天三场单场击键速率为 4.0、8.0 与 8.0 键/秒，avgKeyStroke 6.7；一天两场单场击键速率均为 10.0 键/秒，avgKeyStroke 10.0；两天峰值击键均为 12.0）、不是平均峰值击键（一天两场单场击键速率均为 5.0 键/秒，avgKeyStroke 5.0，单场峰值击键 8.0 与 12.0 键/秒，avgPeakKeyStroke 10.0）、不是总击键数（一天两场各击键速率 10.0 键/秒，keyStrokes 20，avgKeyStroke 10.0；不是和 20.0，也不是 20）、与逐周期 `speed` 同款均值口径（各场原值取均值，仅字段不同；不是各场原值的最大值，也不是最小值，也不是总和）、缺失 / 非法 / 负值不计入、0.0 计入均值、均值取整 1 位小数、出项恒为 float、无记录周期 0.0、二十五项键集与二十三指标末位、轴上限 `maxAvgKeyStroke` 走自己的 `max(10, ceil(max × 1.15))`、刻度 `"%.1f"`、
既有二十二指标与邻面原样不动；
范围切换、横轴标签、柱宽分档、图表高度、无数据占位原样不动；统计卡片
十二卡、最近成绩表十列、设置页按日趋势与单字轨迹各分图原样不动；
趋势图不实例化其他个人中心组件。
- 编号说明：Phase 82 的 ADR 是连续的——311（part1），本收口为 312。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不新增统计口径：不给趋势项加新的聚合字段，不给指标切换加第二十四项
指标，不改指标顺序与范围切换，不给平均击键加排序键。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。
- 不改 `metrics.py` 注册表 `peakCodeLength` 的“最长码长”label：措辞问题属后续候选，本收口只读展示，不改单场口径与既有文案。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase82_closure.py` 22 项全过；目标组合
（Phase 52–82 part1 与收口共 62 个文件 + 网关趋势测试 +
metrics 注册表）961 项全过、0 失败；
改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4119 通过 / 28 失败 / 6 错误，
失败集逐项一致；失败与错误节点 34 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（用例总数较 Phase 82-part1 全量 +22，恰为本轮新增的 22 项收口测试且全部通过；
通过数 +17 的差额来自 5 个基线内环境性节点本轮由过变失败，均落在基线 34 项之内；
两轮失败节点集亦逐项一致）。
另 `tests/ui_probe/test_scenario.py` 既有环境性失败——场景装配
`httpx.InvalidURL: Invalid port: ':1]'`，本轮全量日志中同错出现 59 次，
系 `no_proxy` 含 `[::1]` 条目所致，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase82_part2.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase82_part2_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase82_part2.txt`。

## 后续

- Phase 82-part2 完成；Phase 82 至此收口完成：个人中心趋势图二十三指标
（字数 / 总耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 /
最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 /
总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键）均已下发且门禁锁死。
下一次键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均击键当成峰值击键或把指标画错位置。
- 至此，个人中心趋势图二十三指标均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策；`metrics.py` 注册表 `peakCodeLength` label“最长码长”与最小值语义的措辞问题仍属后续候选。
