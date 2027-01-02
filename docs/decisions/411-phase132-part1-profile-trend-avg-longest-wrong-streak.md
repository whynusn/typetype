# ADR-411: Phase 132-part1——个人中心趋势图平均最长连错系列

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

个人中心趋势图已在 Phase 52–105-part1 与 Phase 127-part1、Phase 131-part1 下发四十七指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对），
但趋势图仍没有平均最长连错指标：同总字数同总正确字数同平均正确字数同峰值正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数同平均正确字数同峰值正确字数同平均击键总数同峰值击键总数同总击键总数同平均最慢字耗时同平均最长连对的
两天在趋势图上看不出平均最长连错的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为 50.0、峰值正确率同为
50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0、平均击键总数同为 150.0、峰值击键总数同为 200.0、总击键总数同为 300、平均最慢字耗时同为 1.2、平均最长连对同为 1.0，
一天两场单场最长连错为 38 与 12 字、一天两场单场最长连错均为 20 字，字数与总正确字数、平均正确字数、峰值正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均错字、峰值错字、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数、平均最慢字耗时、平均最长连对
四十七柱同高，平均最长连错
25.0 与 20.0 仍需心算——前者单场平均最长连错 25.0 字，后者单场平均最长连错 20.0 字；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将四十七柱断言为
相同，只锁定平均最长连错的辨别；均值 × 场次 = 单场最长连错之和（50.0 与 40.0），与总量口径自洽）。
平均最长连错是周期内各场最长连错原值的均值（字，单场最长连错，
见 `SessionStat.longest_wrong_streak`：事件流内折叠的单场最长连续错误段，见 ADR-403；
与总耗时不同，总耗时由各场 time 原值求和，见 ADR-251；与平均耗时同款均值口径，见 ADR-341；
与平均击键总数同款均值口径，见 ADR-353；与平均最长连对同款均值口径，见 ADR-409）。
本轮之前不存在数据缺口：`longestWrongStreak` 自 Phase 128-part1 起已进历史记录
（注册表 `history_key` 为 `longestWrongStreak`，见 metrics.py；网关 `_normalize_record`
以 `_safe_int` 归一，见 ADR-403），网关可直接聚合；但旧记录（Phase 128 前落库）无此键，
归一为 0 计入均值，故含旧记录的周期均值会被拉低，与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353。
本轮：网关趋势四粒度逐周期新增
`avgLongestWrongStreak`——周期内各场最长连错原值的均值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
平均最长连错是周期内各场最长连错的平均水平；也不是平均耗时本身——平均耗时是周期内各场 time 原值的均值（秒，见 ADR-341），
平均最长连错是周期内各场 longestWrongStreak 原值的均值（字）；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值——
与平均正确字数的守卫同款（见 ADR-257）：0 场计入均值，会拉低均值；
新增 `_mean_longest_wrong_streak` 辅助函数（置于 `_mean_longest_correct_streak` 之后，与 `_mean_time` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgSlowestCharTime, avgLongestCorrectStreak, avgLongestWrongStreak, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
五十项；`ProfileTrendChart` 指标切换补第四十八项“平均最长连错”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均最长连错读逐周期 `avgLongestWrongStreak`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 47`；平均最长连对自此为 `metricIndex === 46` 显式分支）、轴上限（平均最长连错走自己的
`max(5, ceil(max × 1.15))`，与平均最长连对同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均最长连错刻度为一位小数
`"%.1f"`，`metricIndex === 47` 走 `"%.1f"` 分支，与平均最长连对同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（平均最长连错系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均最长连对，漏了
平均最长连错；本轮补上平均最长连错一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `avgLongestWrongStreak`：周期内各场最长连错原值的
均值（字，单场最长连错 = 历史记录 `longestWrongStreak` 原值；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值，与平均正确字数的守卫同款，见 ADR-257；
0 场计入均值——缺失键的旧记录归一为 0，会拉低新旧记录混合周期的均值（本轮钳制测试锁定：
两场 longestWrongStreak -5 与 40，钳制后均值 20.0、不等于未钳制均值 17.5）；
均值取整 1 位小数——最长连错是均值量纲，与平均最长连对同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
平均最长连错是周期内各场最长连错的平均水平；
也不是平均耗时本身——平均耗时是周期内各场 time 原值的均值（秒，见 ADR-341），
平均最长连错是周期内各场 longestWrongStreak 原值的均值（字）；
也不是总量——总量是各场最长连错原值的和（本轮鉴别例锁定：
一天三场 longestWrongStreak 36、0、0，均值 12.0、不等于总量 36.0；一天三场 6、6、6，均值 6.0、不等于总量 18.0）；
新增 `_mean_longest_wrong_streak` 辅助函数（置于 `_mean_longest_correct_streak` 之后，与 `_mean_time` 同口径，仅字段不同）；
均值 × 场次 = 单场最长连错之和（本轮鉴别例锁定：两天 50.0 与 40.0）
→ 趋势项键集恰五十项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgSlowestCharTime, avgLongestCorrectStreak, avgLongestWrongStreak, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十八项“平均最长连错”：缺省仍为字数；
绘图值读逐周期 `avgLongestWrongStreak` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 47`；平均最长连对自此为 `metricIndex === 46` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（均值量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 47` 走 `"%.1f"` 分支，与平均最长连对同款）；
柱色用主色 `primaryColor`（均值量纲，不另设专色）；柱标签末位 else 为“平均最长连错”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase132.py`，机械变更、断言语义不变）：
Phase 52–105 收口与 part1 及 Phase 106–131 收口与 part1
断言同步演进为四十八指标 / 五十键；新 part1 文件按五十键 / 四十八指标写成。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase132_part1_profile_trend_avg_longest_wrong_streak.py`：11/11 通过
（含判别例、非法值、单场钳制、键集五十项、指标切换四十八项与架构提及断言；架构提及断言在
ADR-411 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + Phase 128 part1 与收口 + 网关 + 注册表）：76/76 通过。
- 更广组合（全部 `tests/test_phase*.py` + `test_typing_history_gateway.py`）：3903/3903 通过。
- `ruff check`：126 个改动 Python 文件全过。
- `ruff format --check`：126 个改动 Python 文件已格式化。
- `scripts/verify-framework.sh`：13 通过 / 14 警告既有 / 0 错误。
- 全量（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs）：5887 通过 / 26 失败 / 3 错误；失败 /
  错误节点 29 项全部为 `fail_after.txt` 基线 34 项的子集，新增 0；5 项基线节点本轮
  未复现（环境性波动，Phase 131 小结同款现象）。
  另：本轮更广组合初跑发现 `test_phase128_part1` 与 `test_phase128_closure`
  各一处“趋势不读最长连错”断言（此前 grep 被 head 截断漏检），按 ADR-403
  前例翻转为读均值断言（两场 1 与 2 字，均值 1.5，旧名
  `test_trend_does_not_read_longest_wrong_streak` 改为
  `test_trend_reads_longest_wrong_streak_as_avg`）；两文件各补 Phase 132
  演进段，历史陈述保留。

## 后续

- Phase 132-part1 完成；Phase 132 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数、平均最慢字耗时、平均最长连对、平均最长连错系列之外，有收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均最长连错当成总量或平均耗时或把指标画错位置。
- 至此，个人中心趋势图四十八指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
