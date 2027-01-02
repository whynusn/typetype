# ADR-355: Phase 104-part1——个人中心趋势图峰值单场击键总数系列

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

个人中心趋势图已在 Phase 52–103-part1 下发四十三指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数），
但趋势图仍没有峰值单场击键总数指标：同字数同总正确字数同平均正确字数同峰值正确字数同平均击键总数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数的
两天在趋势图上看不出峰值单场击键总数的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均击键总数同为 200.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50、平均峰值码长同为
1.50、峰值速度同为 120.0、平均峰值速度同为 120.0、峰值击键同为 12.0、平均峰值击键同为 12.0、平均击键同为
10.0、平均正确率同为 50.0、平均有效速度同为 50.0、峰值打词率同为
50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0，
一天两场单场击键总数为 300 与 100、一天两场单场击键总数为 200 与 200，四十三柱同高，峰值单场击键总数
300.0 与 200.0 仍需心算——前者单场最多敲 300 次键，后者单场最多敲 200 次键；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将四十三柱断言为
相同，只锁定峰值单场击键总数的辨别；峰值 ≥ 均值（300.0 ≥ 200.0、200.0 ≥ 200.0），峰值 ≤ 单场击键总数之和（300.0 ≤ 400、200.0 ≤ 400），与总量口径自洽）。
峰值单场击键总数是周期内各场击键总数原值的最大值（次，单场击键总数，
见 `SessionStat.key_stroke_count`；单场击键总数 = 单场敲键总次数，由历史记录直接落库的 `key_stroke_count` 派生，与总量 `keyStrokes` 同款来源，
见 ADR-325；与峰值正确字数同款最大值口径，见 ADR-351；与平均击键总数同款字段、不同聚合，见 ADR-353）。
本轮：网关趋势四粒度逐周期新增
`peakKeyStrokeCount`——周期内各场击键总数原值的最大值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场击键速率原值的和（见 ADR-325），
峰值单场击键总数是周期内各场击键总数的最高水平；也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
峰值单场击键总数是周期内各场击键总数原值的最大值（次）；也不是平均击键总数本身——平均击键总数是周期内各场击键总数原值的均值（见 ADR-353），
峰值是同一批原值的最大值；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0——
与总量 `chars` 同款守卫（见 ADR-253）：0.0 不影响最大值，钳制后峰值仍为
各场钳制值的最大；复用 Phase 103 已收集的
`daily/hourly/weekly/monthly_key_stroke_counts` 列表，不新增收集、不新增
`_safe_int(r.get("keyStrokeCount"))` 调用点；新增 `_max_key_stroke_count`
辅助函数（置于 `_mean_key_stroke_count` 之后，与 `_max_correct_chars` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十六项；`ProfileTrendChart` 指标切换补第四十四项“峰值击键总数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数 / 峰值击键总数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值击键总数读逐周期 `peakKeyStrokeCount`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 43`；平均击键总数自此为 `metricIndex === 42` 显式分支）、轴上限（峰值击键总数走自己的
`max(5, ceil(max × 1.15))`，与峰值字数同款轴底 5、峰值量纲，无 100 封顶）、刻度格式（峰值击键总数刻度为一位小数
`"%.1f"`，`metricIndex === 43` 走 `"%.1f"` 分支，与平均击键总数同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（峰值击键总数系列用主色 `primaryColor`——峰值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均击键总数，漏了
峰值击键总数；本轮补上峰值击键总数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `peakKeyStrokeCount`：周期内各场击键总数原值的
最大值（次，单场击键总数 = 历史记录 `keyStrokeCount` 原值；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值，与总量 `chars` 的守卫相同，见 ADR-253；
0.0 不影响最大值——钳制后峰值仍为各场钳制值的最大（本轮钳制测试锁定：
两场 keyStrokeCount -5 与 25，钳制后峰值 25.0、均值 12.5（不等于未钳制均值 10.0）；
两场 -5 与 -10，钳制后峰值 0.0、不等于未钳制最大值 -5.0）；
最大值取整 1 位小数——击键总数是峰值量纲，与峰值字数同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场击键速率原值的和（见 ADR-325），
峰值单场击键总数是周期内各场击键总数的最高水平；
也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
峰值单场击键总数是周期内各场击键总数原值的最大值（次）；
也不是平均击键总数——平均击键总数是同一批原值的均值（见 ADR-353），
峰值是同一批原值的最大值；
也不是总量——总量是各场击键总数原值的和（本轮鉴别例锁定：
一天三场 keyStrokeCount 300、100、50，峰值 300.0、不等于总量 450、不等于均值 150.0；一天三场 50、50、50，峰值 50.0、不等于总量 150、不等于均值 50.0 的总量口径；两天总击键数同为 30、平均耗时同为 60.0、平均击键同为 10.0、平均修正次数同为 5.0）；
复用 Phase 103 已收集的各粒度 `key_stroke_counts` 列表，不新增收集、不新增
`_safe_int` 调用点；新增 `_max_key_stroke_count` 辅助函数（置于 `_mean_key_stroke_count` 之后，与 `_max_correct_chars` 同口径，仅字段不同）；
峰值恒 ≥ 均值、恒 ≤ 单场击键总数之和（本轮鉴别例锁定：两天 300.0 ≥ 200.0、200.0 ≥ 200.0；300.0 ≤ 400、200.0 ≤ 400）
→ 趋势项键集恰四十六项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十四项“峰值击键总数”：缺省仍为字数；
绘图值读逐周期 `peakKeyStrokeCount` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 43`；平均击键总数自此为 `metricIndex === 42` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（峰值量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 43` 走 `"%.1f"` 分支，与平均击键总数同款）；
柱色用主色 `primaryColor`（峰值量纲，不另设专色）；柱标签末位 else 为“峰值击键总数”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase104.py` 与补遗 `evolve_phase104_fixup.py` / `evolve_phase104_followup.py`，机械变更、断言语义不变）：
Phase 52–103 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101/102/103
收口断言同步演进为四十四指标 / 四十六键；新 part1 文件按四十六键 / 四十四指标写成。
演进中曾出现本轮引入的问题并已修复：adapt 脚本漏改 R7 新轴链首行索引
（`metricIndex === 41` 应为 42，致链尾 41 重复、缺 42 分支），已在改编时补
`R7-new-axis-first` 一节并重跑演进（`git checkout -- tests/` 后重跑，
`evolve_phase104.py` 与 `adapt_evolve104.py` 同步修正）；
R7 轴链后两行缩进丢失（53 文件的轴链末两行行首缩进丢失，已由补遗脚本
`evolve_phase104_fixup.py` 批量补回 12 空格缩进，并按 ruff format 既定形式把 90 字符末行拆为两行；
本补遗首行不叠加缩进，免去 Phase 103 补遗的 24 空格 de-indent 一轮）；
R13 相邻锚点仅命中 1 处，其余分组布局由 `evolve_phase104_followup.py`
补齐（29 文件，20 处无锚点冻结，与既定范围一致）。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase104_part1_profile_trend_peak_key_stroke_count.py`：11/11 通过
（含判别例、非法值、单场钳制、键集四十六项、指标切换四十四项与架构提及断言；架构提及断言在
ADR-355 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- `tests/test_metrics_registry.py`：5/5 通过。
- 目标组合（Phase 91–104 part1 与收口 + 网关 + 注册表）：463/463 通过。
- 更广组合（Phase 50–104 测试 + `test_typing_history_gateway.py`，另因
  `test_phase10*` 通配附带扫入 4 个 Phase 10 旧文件共 23 测试）：1906/1906 通过。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：本轮新增的 part1 文件 1 处偏差已由 `ruff format` 修掉；
其余改动文件零偏差（`test_phase88_part1` / `test_phase101_part1` 的既有偏差本轮未复现，
`test_phase83_closure.py` 的 I001 本轮未复现）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 103 一致。

## 后续

- Phase 104-part1 完成；Phase 104 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数、峰值击键总数系列之外，有收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值击键总数当成总击键数或平均击键或平均击键总数或把指标画错位置。
- 至此，个人中心趋势图四十四指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
