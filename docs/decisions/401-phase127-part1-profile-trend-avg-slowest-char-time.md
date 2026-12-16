# ADR-401: Phase 127-part1——个人中心趋势图平均最慢字耗时系列

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

个人中心趋势图已在 Phase 52–105-part1 下发四十五指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数），
但趋势图仍没有平均最慢字耗时指标：同总字数同总正确字数同平均正确字数同峰值正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数同平均正确字数同峰值正确字数同平均击键总数同峰值击键总数同总击键总数的
两天在趋势图上看不出平均最慢字耗时的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为 50.0、峰值正确率同为
50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0、平均击键总数同为 150.0、峰值击键总数同为 200.0、总击键总数同为 300，
一天两场单场最慢字耗时为 2.0 与 1.0 秒、一天两场单场最慢字耗时均为 1.2 秒，字数与总正确字数、平均正确字数、峰值正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均错字、峰值错字、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数
四十五柱同高，平均最慢字耗时
1.5 与 1.2 仍需心算——前者单场平均最卡 1.5 秒，后者单场平均最卡 1.2 秒；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将四十五柱断言为
相同，只锁定平均最慢字耗时的辨别；均值 × 场次 = 单场最慢字耗时之和（3.0 与 2.4），与总量口径自洽）。
平均最慢字耗时是周期内各场最慢字耗时原值的均值（秒，单场最慢字耗时，
见 `SessionStat.slowest_char_time`：单场慢字条目中的最大单字平均耗时，无慢字场记 0.0，见 ADR-389；
与总耗时不同，总耗时由各场 time 原值求和，见 ADR-251；与平均耗时同款均值口径，见 ADR-341；
与平均击键总数同款均值口径，见 ADR-353）。
本轮之前不存在数据缺口：`slowestCharTime` 自 Phase 121-part1 起已进历史记录
（注册表 `history_key` 为 `slowestCharTime`，见 metrics.py；网关 `_normalize_record`
以 `_safe_float` 归一，见 ADR-389），网关可直接聚合；但旧记录（Phase 121 前落库）无此键，
归一为 0.0 计入均值，故含旧记录的周期均值会被拉低，与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353。
本轮：网关趋势四粒度逐周期新增
`avgSlowestCharTime`——周期内各场最慢字耗时原值的均值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
平均最慢字耗时是周期内各场最慢字耗时的平均水平；也不是平均耗时本身——平均耗时是周期内各场 time 原值的均值（秒，见 ADR-341），
平均最慢字耗时是周期内各场 slowestCharTime 原值的均值（秒）；缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入均值——
与平均耗时的守卫相同（见 ADR-341）：0.0 场计入均值，会拉低均值；
新增 `_mean_slowest_char_time` 辅助函数（置于 `_total_key_stroke_count` 之后，与 `_mean_time` 同口径，仅字段不同）；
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
另：QML 文件头注释链、选择器注释链与最大值注释链的 Phase 105 漏改
（此前均停在 Phase 104，总击键总数未入链）由本轮实施脚本一并补遗，
只改注释、不改断言语义。

## 决策

- 网关趋势四粒度逐周期新增 `avgSlowestCharTime`：周期内各场最慢字耗时原值的
均值（秒，单场最慢字耗时 = 历史记录 `slowestCharTime` 原值；缺失 / 非法 / 负值由 `_safe_time_seconds` 钳制为 0.0 计入均值，与平均耗时的守卫相同，见 ADR-341；
0.0 场计入均值——缺失键的旧记录归一为 0.0，会拉低新旧记录混合周期的均值（本轮钳制测试锁定：
两场 slowestCharTime -1.0 与 2.0，钳制后均值 1.0、不等于未钳制均值 0.5）；
均值取整 1 位小数——最慢字耗时是均值量纲，与平均耗时同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
平均最慢字耗时是周期内各场最慢字耗时的平均水平；
也不是平均耗时本身——平均耗时是周期内各场 time 原值的均值（秒，见 ADR-341），
平均最慢字耗时是周期内各场 slowestCharTime 原值的均值（秒）；
也不是总量——总量是各场最慢字耗时原值的和（本轮鉴别例锁定：
一天三场 slowestCharTime 3.0、0.0、0.0，均值 1.0、不等于总量 3.0；一天三场 0.5、0.5、0.5，均值 0.5、不等于总量 1.5；两天总击键数同为 30、平均耗时同为 60.0、平均击键同为 10.0、平均修正次数同为 5.0）；
新增 `_mean_slowest_char_time` 辅助函数（置于 `_total_key_stroke_count` 之后，与 `_mean_time` 同口径，仅字段不同）；
均值 × 场次 = 单场最慢字耗时之和（本轮鉴别例锁定：两天 3.0 与 2.4）
→ 趋势项键集恰四十八项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgSlowestCharTime, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十六项“平均最慢字耗时”：缺省仍为字数；
绘图值读逐周期 `avgSlowestCharTime` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 45`；总击键总数自此为 `metricIndex === 44` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（均值量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 45` 走 `"%.1f"` 分支，与总击键总数同款）；
柱色用主色 `primaryColor`（均值量纲，不另设专色）；柱标签末位 else 为“平均最慢字耗时”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase127.py`，机械变更、断言语义不变）：
Phase 52–105 收口与 part1 及 Phase 106–126 收口与 part1
断言同步演进为四十六指标 / 四十八键；新 part1 文件按四十八键 / 四十六指标写成。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase127_part1_profile_trend_avg_slowest_char_time.py`：11/11 通过
（含判别例、非法值、单场钳制、键集四十八项、指标切换四十六项与架构提及断言；架构提及断言在
ADR-401 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + Phase 103/104/105 part1 与收口 + 网关 + 注册表）：133/133 通过。
- 更广组合（Phase 50–127 测试 + `test_typing_history_gateway.py`）：2819/2819 通过。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：改动 `.py` 文件全部通过（演进脚本 R7b 合并行由
  `ruff format` 复原为缩进 + `in code` 独行；`test_phase83_closure.py`
  一处既有 I001 导入排序由 `ruff check --fix` 顺手修正）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误。
- 全量（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs）：5659 通过 / 28 失败 / 6 错误，
  失败 / 错误节点 34 项全部为基线 `fail_after.txt` 的 34 项，新增失败 0。
  另：本轮先以演进脚本外方式复核发现 part1 初版遗留 223 项新增失败
  （旧文件全等断言未随新键演进），演进后归零；`test_phase121_closure.py`
  一处“趋势不读最慢字耗时”断言按 ADR-401 改为读均值断言（2.4 秒）。

## 后续

- Phase 127-part1 完成；Phase 127 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数、平均最慢字耗时系列之外，有收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均最慢字耗时当成总耗时或平均耗时或把指标画错位置。
- 至此，个人中心趋势图四十六指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
