# ADR-402: Phase 127 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

Phase 127-part1（ADR-401）已落地个人中心趋势图平均最慢字耗时系列：
网关趋势四粒度逐周期新增 `avgSlowestCharTime`——周期内各场
`slowestCharTime` 原值的均值（秒，单场最慢字耗时，见
`SessionStat.slowest_char_time`：单场慢字条目中的最大单字平均耗时，无慢字场记 0.0，见 ADR-389；
与总耗时不同，总耗时由各场 time 原值求和，见 ADR-251；与平均耗时同款均值口径，见 ADR-341；
与平均击键总数同款均值口径，见 ADR-353），取整 1 位小数；无有效场的周期为 0.0，不由总耗时、
总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
平均最慢字耗时是周期内各场最慢字耗时的典型水平；也不是总量——总量是各场最慢字耗时原值的和
（本轮鉴别例锁定：一天三场 slowestCharTime 3.0、0.0、0.0，均值 1.0、不等于总量 3.0；
一天三场 0.5、0.5、0.5，均值 0.5、不等于总量 1.5）；也不是平均击键本身——平均击键是周期内各场
击键速率原值的均值（键/秒，见 ADR-336），平均最慢字耗时是周期内各场最慢字耗时原值的均值（秒）；
缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入均值——
与平均耗时的守卫相同（见 ADR-341）：0.0 场计入均值，会拉低均值；
新增 `_mean_slowest_char_time` 辅助函数（置于 `_total_key_stroke_count` 之后，与 `_mean_time` 同口径，仅字段不同）；
新增各粒度 `slowest_char_times` 收集；
均值 × 场次 = 单场最慢字耗时之和（3.0 与 2.4）；
单场最慢字耗时由历史记录直接落库的 `slowestCharTime` 原值直读——Phase 121 已补数据缺口：
注册表“最慢字耗时”指标 `history_key` 为 `slowestCharTime`（`slice_key` 仍为 `slowest_char_time`），
网关 `_normalize_record` 以 `_safe_float` 归一，见 ADR-389；
旧记录（Phase 121 前落库）无此键，归一为 0.0 计入均值，故含旧记录的周期均值会被拉低，与 Phase 103
keyStrokeCount 旧记录口径同款，见 ADR-353；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgSlowestCharTime, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十八项；`ProfileTrendChart` 指标切换补第四十六项“平均最慢字耗时”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均最慢字耗时读逐周期 `avgSlowestCharTime`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 45`；总击键总数自此为 `metricIndex === 44` 显式分支）、轴上限（平均最慢字耗时走自己的
`max(5, ceil(max × 1.15))`，与总击键总数同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均最慢字耗时刻度为一位小数
`"%.1f"`，`metricIndex === 45` 走 `"%.1f"` 分支，与总击键总数同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（平均最慢字耗时系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到总击键总数，漏了
平均最慢字耗时；本轮补上平均最慢字耗时一项，docstring 不作断言、
只作说明。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 127 完成：门禁覆盖 ADR-401/402 各一篇、网关四粒度
四十八键与平均最慢字耗时均值口径（含鉴别例 1.5 vs 1.2、非总耗时、
非平均耗时、非平均击键、非平均修正次数、非总量、守卫与 0 场拉低均值、
均值 = 单场最慢字耗时之和 / 场次、单场钳制均值 1.0（≠ 未钳制均值 0.5）的区分、
新增 _mean_slowest_char_time 调用点为五处、新增 slowest_char_times 收集与 _safe_time_seconds slowestCharTime
守卫四处、单场最慢字耗时落库历史记录与分片快照（注册表 history_key 为 slowestCharTime、
slice_key 为 slowest_char_time、label 为“最慢字耗时”、unit 为 "秒"、
history_precision 为 2（派生默认）、build_history_record 含
slowestCharTime（倒数第六键）、build_slice_stats 含 slowest_char_time（在
slowChars 之前）））、趋势图四十六指标顺序与平均最慢字耗时轴上限 /
刻度 / 柱标签 / 绘图值、其余四十五指标与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage →
ProfileTrendChart）与统计卡片十二卡与最近成绩表三十一列与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 105 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与平均最慢字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的平均最慢字耗时列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非最慢字耗时，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“最慢字耗时”指标的
history_key 为 slowestCharTime、slice_key 为 slowest_char_time（单场
最慢字耗时进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-389）、unit
为 "秒"（秒量纲，见 metrics.py）、history_precision 为 2（派生默认，见 ADR-389）。

编号说明：Phase 127 的 ADR 是连续的——401（part1），本收口为 402。

## 决策

- Phase 127 收口门禁（生产代码零改动）：新增
`tests/test_phase127_closure.py` 收口门禁——ADR-401/402 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、四十六指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 127 已收口完成（ADR-402）；
网关四粒度四十八键与平均最慢字耗时均值口径（同总耗时同平均耗时同平均击键同平均修正次数同总击键总数
两天平均最慢字耗时 1.5 与 1.2 可分、缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入均值、
0.0 场拉低均值、均值 × 场次 = 单场最慢字耗时之和、单场钳制均值 1.0（≠ 未钳制均值 0.5）、
不是总量、新增 `_mean_slowest_char_time` 调用点为五处、新增 `slowest_char_times` 收集与
`_safe_time_seconds` slowestCharTime 守卫四处、注册表 history_key 为 slowestCharTime、
slice_key 为 slowest_char_time、label 为“最慢字耗时”、unit 为 "秒"、
history_precision 为 2、build_history_record 含 slowestCharTime（倒数第六键）、
build_slice_stats 含 slowest_char_time（在 slowChars 之前））；
趋势图四十六指标顺序
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 /
峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 /
峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 /
峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 /
峰值击键总数 / 总击键总数 / 平均最慢字耗时，平均最慢字耗时第四十六项、总击键总数第四十五项）与平均最慢字耗时轴上限
（`max(5, ceil(max × 1.15))`，末位 else 分支，不另设 `metricIndex === 45`）与刻度
（一位小数 `"%.1f"`，`metricIndex === 45` 走 `"%.1f"` 分支）与柱标签（末位 else 为“平均最慢字耗时”）与绘图值
（读逐周期 `avgSlowestCharTime` 原值，缺失以 0 兜底，末位 else 分支，无 `metricIndex === 45` 显式分支，
总击键总数绘图值在前）与范围切换 / 横轴标签 / 无数据占位原样不动；其余四十五指标分支与
快照下发链路（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileTrendChart 只收属性）原样不动；统计卡片十二卡与最近成绩表三十一列与设置页按日趋势
（`build_daily_totals`）一行不动、`avgSlowestCharTime` 与 `slowestCharTime` 与
`slowest_char_time` 与 `peakSlowestCharTime` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 127 的 ADR 是连续的——401（part1），本收口为 402。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`avgSlowestCharTime` 仍为周期内各场 `slowestCharTime` 原值的
均值（取整 1 位小数；缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入均值；
0.0 场拉低均值；无有效场的周期为 0.0；均值 × 场次 = 单场最慢字耗时之和）；
不把均值改成总量或峰值；不把单场列改成趋势均值；不把 slowChars 明细改成落库单值直显。
- 不改键名与键集：趋势项键集不动，注册表 `history_key`
仍为 `slowestCharTime`，`slice_key` 仍为 `slowest_char_time`；不给历史记录补字段，
不给分片快照补平均最慢字耗时。
- 不改趋势图指标名与顺序：四十六指标顺序不动，本轮不新增第四十七指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的平均最慢字耗时列。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与三十一列顺序、取值、
列宽与对齐格式均不动；不给最近成绩表加列。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场最慢字耗时进历史记录与分片快照（注册表既有口径），逐周期平均最慢字耗时只进趋势图，不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase127_closure.py` 24 项全过；目标组合
（Phase 83 收口与 part1 + Phase 106–127 收口 + Phase 121/122/123/124/125/126/127-part1 +
注册表，本轮实测口径）666 项全过
（= Phase 126-part2 口径 631 + 24 项新收口 + 11 项 Phase 127-part1）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5683 通过 / 28 失败 / 6 错误；失败与错误节点 34 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
逐项比对：新增失败节点为 0——34 项与基线逐行完全一致；用例总数
较 Phase 127-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过；
通过数 +24 = 24 新测试，失败 / 错误节点数不变）。
全量输出存
hidden_files/full_run_part2_phase127.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 127 收口完成；至此，个人中心趋势图四十六指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 /
总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 /
峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均修正 / 峰值修正 / 平均退格 / 峰值退格 /
平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时）均已下发并收口；个人中心三展示面
（趋势图四十六指标、统计卡片十二卡、最近成绩表三十一列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（趋势图四十六指标已补齐全部落库的单场原值均值、峰值与总量；
再立指标需另找单场原值来源，不再是注册表收口）。
