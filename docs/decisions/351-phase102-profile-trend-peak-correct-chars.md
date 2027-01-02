# ADR-351: Phase 102-part1——个人中心趋势图峰值正确字数系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–101-part1 下发四十一指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数），
但趋势图仍没有峰值正确字数指标：同总字数同总正确字数同平均正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值打词率同平均键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同平均字数同峰值字数的
两天在趋势图上看不出峰值正确字数的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值打词率同为
50.0、平均键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0，
一天两场单场正确字数为 100 与 0 字、一天两场单场正确字数均为 50 字，字数与总正确字数、平均正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值打词率、键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均错字、平均字数、峰值字数
三十柱同高，峰值正确字数
100.0 与 50.0 仍需心算——前者单场最多打对 100 字，后者单场最多打对 50 字；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将三十柱断言为
相同，只锁定峰值正确字数的辨别；峰值正确率（100.0 与 50.0）、峰值键准（100.0 与 80.0）、峰值错误字数（100.0 与 50.0）与峰值有效速度（100.0 与 50.0）四柱不同——
单场正确字数由单场 charNum 与 wrongNum 派生，charNum 与 wrongNum 不同则单场正确字数不同，本测试如实断言其实测值，不强求同高）。
峰值正确字数是周期内各场正确字数原值的最大值（字，单场正确字数，
见 ADR-257；单场正确字数 = max(charNum - wrongNum, 0)，由历史记录直接落库的 charNum 与 wrongNum 派生，与总量 correctChars 同款派生口径，
见 ADR-257；与峰值字数不同，峰值字数由各场 charNum 原值取最大，见 ADR-347；与平均正确字数不同，平均正确字数由各场正确字数原值取均值，见 ADR-349；与峰值错误字数同款峰值口径，见 ADR-327；与峰值耗时同款峰值口径，见 ADR-343）。
本轮：网关趋势四粒度逐周期新增
`peakCorrectChars`——周期内各场正确字数原值的最大值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
`correctChars`——`correctChars` 是各场正确字数原值的和（int，见 ADR-257），
峰值正确字数是周期内各场正确字数的最高水平；与逐周期 `peakChars` 同款峰值口径（见 ADR-347），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值——
与总量 `chars` 的守卫相同：总量亦用 `_safe_int` 累加（见 ADR-253），0.0 不影响最大值；
复用 Phase 101 已收集的各粒度 `correct_char_counts` 列表
（`daily_correct_char_counts` / `hourly_correct_char_counts` / `weekly_correct_char_counts` / `monthly_correct_char_counts`），
不新增收集、不新增 `_safe_int(r.get("charNum"))` / `_safe_int(r.get("wrongNum"))` 调用点（网关内两守卫调用仍各为十七处）；
新增 `_max_correct_chars` 辅助函数（置于 `_mean_correct_chars` 之后，与 `_max_chars` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十四项；`ProfileTrendChart` 指标切换补第四十二项“峰值正确字数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 /
峰值正确字数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（峰值正确字数读逐周期 `peakCorrectChars`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 41`；平均正确字数自此为 `metricIndex === 40` 显式分支）、轴上限（峰值正确字数走自己的
`max(5, ceil(max × 1.15))`，与峰值错字同款轴底 5、计数峰值量纲，无 100 封顶）、刻度格式（峰值正确字数刻度为一位小数
`"%.1f"`，`metricIndex === 41` 走 `"%.1f"` 分支，与峰值错字同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（峰值正确字数系列用主色 `primaryColor`——计数峰值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到平均正确字数，漏了
峰值正确字数；本轮补上峰值正确字数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `peakCorrectChars`：周期内各场正确字数原值的
最大值（字，单场正确字数 = max(charNum - wrongNum, 0)，见 ADR-257；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值，与总量 `chars` 的
守卫相同——总量亦用 `_safe_int` 累加，见 ADR-253；
0.0 不影响最大值——正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257；
最大值取整 1 位小数——字数是计数峰值量纲，与峰值错字同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
`correctChars`——`correctChars` 是各场正确字数原值的和（int，见 ADR-257），
峰值正确字数是周期内各场正确字数的最高水平；
也不是平均正确字数本身——平均正确字数是周期内各场正确字数原值的均值，
峰值正确字数是周期内各场正确字数原值的最大值；
与逐周期 `peakChars` 同款峰值口径（见 ADR-347），仅字段不同；
复用 Phase 101 已收集的各粒度 `correct_char_counts` 列表，不新增收集、不新增
`_safe_int(r.get("charNum"))` / `_safe_int(r.get("wrongNum"))` 调用点（仍各为十七处）；
新增 `_max_correct_chars` 辅助函数（置于 `_mean_correct_chars` 之后，与 `_max_chars` 同口径，仅字段不同）；
峰值正确字数恒 ≥ 平均正确字数、恒 ≤ 周期字数总量（本轮测试锁定该界）；
峰值正确字数不恒 ≤ 周期总量 `correctChars`——周期总量在周期级钳制一次
（max(总字数 − 总错字, 0)，见 ADR-257），峰值在单场级钳制后取最大；
脏数据（某场 wrongNum > charNum）下峰值可以大于总量（本轮钳制测试锁定：
两场 charNum 5 / wrongNum 10 与 charNum 20 / wrongNum 5，单场正确字数 0 与 15，
峰值 15.0、周期总量 = 10）；干净数据
（每场 wrongNum ≤ charNum）下峰值恒 ≤ 总量（本轮鉴别例锁定：
两天总正确字数同为 100，峰值 100.0 与 50.0 均 ≤ 100））
→ 趋势项键集恰四十四项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十二项“峰值正确字数”：缺省仍为字数；
绘图值读逐周期 `peakCorrectChars` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 41`；平均正确字数自此为 `metricIndex === 40` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（计数峰值量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 41` 走 `"%.1f"` 分支，与峰值错字同款）；
柱色用主色 `primaryColor`（计数峰值量纲，不另设专色）；柱标签末位 else 为“峰值正确字数”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase102.py` 与补遗 `evolve_phase102_followup.py`，机械变更、断言语义不变）：
Phase 52–101 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101
收口断言同步演进为四十二指标 / 四十四键；新 part1 文件按四十四键 / 四十二指标写成。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase102_part1_profile_trend_peak_correct_chars.py`：11/11 通过
（含判别例、非法值、单场钳制、键集四十四项、指标切换四十二项与架构提及断言；架构提及断言在
ADR-351 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + 网关）：23/23 通过。
- 更广组合（Phase 50–102 测试 + `test_typing_history_gateway.py`，另因
  `test_phase10*` 通配附带扫入 4 个 Phase 10 旧文件共 23 测试）：1836/1836 通过。
  演进后初跑 7 败，其中 5 败为网关期望 dict 未补 `peakCorrectChars`（演进脚本 R2 补入后转绿，
  各 dict 峰值正确字数恒等于同 dict 的 `peakChars` 实测值——本文件记录均不带 wrongNum，
  单场正确字数 = charNum，已由 `wrong=` 调用点零命中复核；判别例 1 败为
  `peakCorrectChars != correctChars` 断言在第一天恰好相等（峰值 100.0 = 总量 100，
  已改为只断言第二天 50.0 ≠ 100 并注明），1 败为架构提及断言（ADR-351 与 ARCHITECTURE.md 落地后转绿）。
- `ruff check`：89 个改动 `.py` 文件（88 个已跟踪文件 + 新 part1 文件）全部通过。
- `ruff format --check`：89 个改动文件仅 2 处偏差，均为既有：
  `test_phase88_part1_profile_trend_peak_key_accuracy.py`（HEAD 版同样不通过 format 检查，
  Phase 100-part1 已确认）与 `test_phase101_part1_profile_trend_avg_correct_chars.py`
  （类定义前 4 个空行，HEAD 版同样不通过 format 检查，属 Phase 101-part1 写入时遗留，
  本轮未动该区域）；本轮新增部分零偏差。
  演进中曾出现本轮引入的格式问题并已修复：R7 轴链尾行缩进丢失（49 文件的轴链末两行
  行首缩进丢失为 0 列，已由补遗脚本 `evolve_phase102_fixup.py` 批量补回 12 空格缩进，
  并按 ruff format 既定形式把 90 字符末行拆为两行；新 part1 文件同款末行与类前多余空行亦已修复）。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 101 一致。
- 全量两轮（`.venv/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4758 通过 / 26 失败 / 3 错误；
失败节点 29 项，两轮节点集完全一致（第 3 轮取数复核：29 项逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败 0；基线 34 项中有 5 项本轮通过，均为 ui_probe 环境敏感节点，
属既有环境抖动）；
用例总数较 Phase 101-part2 全量 +11，恰为本轮新增的 11 项 part1 测试。

## 后续

- Phase 102-part1 完成；Phase 102 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数、峰值正确字数系列之外，有收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把峰值正确字数当成总正确字数或平均正确字数或把指标画错位置。
- 至此，个人中心趋势图四十二指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
