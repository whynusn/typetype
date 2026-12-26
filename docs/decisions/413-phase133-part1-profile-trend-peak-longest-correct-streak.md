# ADR-413: Phase 133-part1——个人中心趋势图峰值最长连对系列

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

个人中心趋势图已在 Phase 52–105-part1 与 Phase 127-part1、Phase 131-part1、Phase 132-part1 下发四十八指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错），
但趋势图仍没有峰值最长连对指标：同总字数同总正确字数同平均正确字数同峰值正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值有效速度同峰值正确率同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数同平均正确字数同峰值正确字数同平均击键总数同峰值击键总数同总击键总数同平均最慢字耗时同平均最长连对同平均最长连错的
两天在趋势图上看不出峰值最长连对的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值有效速度同为 50.0、峰值正确率同为
50.0、峰值打词率同为 50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0、平均击键总数同为 150.0、峰值击键总数同为 200.0、总击键总数同为 300、平均最慢字耗时同为 1.2、平均最长连对同为 25.0、平均最长连错同为 1.0，
一天两场单场最长连对为 38 与 12 字、一天两场单场最长连对均为 25 字，字数与总正确字数、平均正确字数、峰值正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均错字、峰值错字、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数、平均最慢字耗时、平均最长连对、平均最长连错
四十八柱同高，峰值最长连对
38.0 与 25.0 仍需心算——前者单场峰值最长连对 38.0 字，后者单场峰值最长连对 25.0 字；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将四十八柱断言为
相同，只锁定峰值最长连对的辨别；峰值恒 ≥ 同周期平均最长连对（38.0 ≥ 25.0；25.0 ≥ 25.0，两场打平时峰值与均值相等），峰值恒 ≤ 单场最长连对之和（38.0 ≤ 50.0；25.0 ≤ 50.0）。
峰值最长连对是周期内各场最长连对原值的最大值（字，单场最长连对，
见 `SessionStat.longest_correct_streak`：事件流内折叠的单场最长连续正确段，见 ADR-399；
与平均最长连对同源不同口径，见 ADR-409；与峰值正确字数同款峰值口径，见 ADR-351）。
本轮之前不存在数据缺口：`longestCorrectStreak` 自 Phase 126-part1 起已进历史记录
（注册表 `history_key` 为 `longestCorrectStreak`，见 metrics.py；网关 `_normalize_record`
以 `_safe_int` 归一，见 ADR-399），Phase 131 起网关已收集各粒度 `longest_correct_streaks`
列表（见 ADR-409），本轮直接复用，不新增声明 / 收集；旧记录（Phase 126 前落库）无此键，
归一为 0 计入聚合——0 不影响最大值，故含旧记录的周期峰值不被拉低（与均值口径不同：
0 场计入均值会拉低均值，见 ADR-409；与 Phase 103 keyStrokeCount 旧记录口径的均值影响同款来源、不同后果，见 ADR-353）。
本轮：网关趋势四粒度逐周期新增
`peakLongestCorrectStreak`——周期内各场最长连对原值的最大值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
峰值最长连对是周期内各场最长连对的最高水平；也不是平均最长连对本身——平均最长连对是周期内各场 longestCorrectStreak 原值的均值（字，见 ADR-409），
峰值最长连对是周期内各场 longestCorrectStreak 原值的最大值（字）；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0——
与平均正确字数的守卫同款（见 ADR-257）：0 不影响最大值，全负 / 非法单场归 0 后峰值为 0.0；
新增 `_max_longest_correct_streak` 辅助函数（置于 `_mean_longest_correct_streak` 之后，与 `_max_correct_chars` 同峰值口径，见 ADR-351，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgSlowestCharTime, avgLongestCorrectStreak, peakLongestCorrectStreak, avgLongestWrongStreak, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
五十一项；`ProfileTrendChart` 指标切换补第四十九项“峰值最长连对”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错 / 峰值最长连对，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值最长连对读逐周期 `peakLongestCorrectStreak`
原值，缺失以 0 兜底，新的末位 else 分支；平均最长连错自此为 `metricIndex === 47` 显式分支，平均最长连对仍为 `metricIndex === 46` 显式分支）、轴上限（峰值最长连对走自己的
`max(5, ceil(max × 1.15))`，与平均最长连对同款轴底 5、峰值量纲，无 100 封顶；平均最长连错自此为 `metricIndex === 47` 显式分支）、刻度格式（峰值最长连对刻度为一位小数
`"%.1f"`，`metricIndex === 48` 走 `"%.1f"` 分支，与平均最长连对同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（峰值最长连对系列用主色 `primaryColor`——峰值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均最长连错，漏了
峰值最长连对；本轮补上峰值最长连对一项，docstring 不作断言、
只作说明。
本轮未做：多设备水位同步（仍待用户决策）、52dazi 官方格式（仍待用户决策）、
峰值最长连错 `peakLongestWrongStreak`（本轮不做，测试锁定趋势项不含该键）。

## 决策

- 网关趋势四粒度逐周期新增 `peakLongestCorrectStreak`：周期内各场最长连对原值的
最大值（字，单场最长连对 = 历史记录 `longestCorrectStreak` 原值；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0，不影响最大值，与平均正确字数的守卫同款，见 ADR-257；
0 不影响最大值——缺失键的旧记录归一为 0，不拉低新旧记录混合周期的峰值（本轮钳制测试锁定：
两场 longestCorrectStreak -5 与 40，钳制后峰值 40.0；两场 -5 与 -3，全负归 0 后峰值 0.0、不等于未钳制最大值 -3.0）；
峰值取整 1 位小数——最长连对是峰值量纲，与峰值正确字数同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
`timeSeconds`——`timeSeconds` 是各场 time 原值的和（见 ADR-251），
峰值最长连对是周期内各场最长连对的最高水平；
也不是平均最长连对本身——平均最长连对是周期内各场 longestCorrectStreak 原值的均值（字，见 ADR-409），
峰值最长连对是周期内各场 longestCorrectStreak 原值的最大值（字）；
也不是总量——总量是各场最长连对原值的和（本轮鉴别例锁定：
一天三场 longestCorrectStreak 38、12、0，峰值 38.0、不等于总量 50.0；一天三场 6、6、6，峰值 6.0、不等于总量 18.0）；
新增 `_max_longest_correct_streak` 辅助函数（置于 `_mean_longest_correct_streak` 之后，与 `_max_correct_chars` 同峰值口径，见 ADR-351，仅字段不同）；
峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和（本轮鉴别例锁定：[38, 12] → 38.0、[20, 20] → 20.0、[36, 0, 0] → 36.0、[6, 6, 6] → 6.0、[40, 40, 41] → 41.0）
→ 趋势项键集恰五十一项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgSlowestCharTime, avgLongestCorrectStreak, peakLongestCorrectStreak, avgLongestWrongStreak, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十九项“峰值最长连对”：缺省仍为字数；
绘图值读逐周期 `peakLongestCorrectStreak` 原值（缺失以 0 兜底，新的末位 else 分支；
平均最长连错自此为 `metricIndex === 47` 显式分支，平均最长连对仍为 `metricIndex === 46` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（峰值量纲，轴底 5，无 100 封顶；新增 `maxPeakLongestCorrectStreak` 属性，读逐周期 `peakLongestCorrectStreak` 原值，缺失以 0 兜底）；
刻度为一位小数 `"%.1f"`（`metricIndex === 48` 走 `"%.1f"` 分支，与平均最长连对同款）；
柱色用主色 `primaryColor`（峰值量纲，不另设专色）；柱标签新的末位 else 为“峰值最长连对”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase133.py`，机械变更、断言语义不变）：
Phase 52–105 收口与 part1 及 Phase 106–132 收口与 part1
断言同步演进为四十九指标 / 五十一键；新 part1 文件按五十一键 / 四十九指标写成。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase133_part1_profile_trend_peak_longest_correct_streak.py`：11/11 通过
（含判别例、非法值、单场钳制、键集五十一项、指标切换四十九项与架构提及断言；架构提及断言在
ADR-413 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + Phase 131 part1 与收口 + Phase 132 part1 与收口 + 网关 + 注册表）：100/100 通过。
- 更广组合（全部 `tests/test_phase*.py` + `test_typing_history_gateway.py`）：3939/3939 通过。
- `ruff check`：128 个改动 Python 文件全过。
- `ruff format --check`：128 个改动 Python 文件已格式化（`ruff format` 规范化 64 个文件后复核全过；其中 R7b 合并的轴上限末行约 99 字符由 format 拆回 `"…"` 与 `in code` 两行，与 132 轮提交态同款）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告既有 / 0 错误。
- 全量（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs）：两遍完全一致——5918 通过 / 28 失败 / 6 错误；
  失败 / 错误节点 34 项全部为 `fail_after.txt` 基线 34 项本身，新增 0；基线节点本轮
  全部复现（无未复现项；132 轮曾有 5 项基线节点未复现的环境性波动，本轮未出现）。
  另：本轮更广组合初跑发现 `test_phase126_part1` 与 `test_phase126_closure`
  各一处“趋势读最长连对为均值”断言的键表（此前只断言趋势项里唯一含 longestCorrectStreak 的键
  为 `avgLongestCorrectStreak`），按 Phase 132 翻转 Phase 128 的前例补峰值一项
  （两场 19 与 95 字，峰值 95.0，旧名 `test_trend_reads_longest_correct_streak_as_avg` 不变）；
  两文件各补 Phase 133 演进段，历史陈述保留。

## 后续

- Phase 133-part1 完成；Phase 133 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数、总击键总数、平均最慢字耗时、平均最长连对、平均最长连错、峰值最长连对系列之外，有收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值最长连对当成总量或平均最长连对或把指标画错位置。
- 至此，个人中心趋势图四十九指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错 / 峰值最长连对）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；峰值最长连错本轮未做。
