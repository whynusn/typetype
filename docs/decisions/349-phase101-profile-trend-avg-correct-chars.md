# ADR-349: Phase 101-part1——个人中心趋势图平均正确字数系列

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

个人中心趋势图已在 Phase 52–100-part1 下发四十指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数），
但趋势图仍没有平均正确字数指标：同总字数同总正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数的
两天在趋势图上看不出平均正确字数的差别（例如两天各打 200 字、总正确字数同为 100、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值打词率同为
50.0、平均键准同为 80.0、峰值键准同为 100.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0，
一天两场单场正确字数为 100 与 0 字、一天四场单场正确字数均为 25 字，字数与总正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数
二十八柱同高，平均正确字数
50.0 与 25.0 仍需心算——前者单场平均打对 50 字，后者单场平均打对 25 字；场次 2 与 4、
总击键数 20 与 40、总修正次数 14 与 28、总退格次数 14 与 28、总标顶次数 14 与 28、平均字数 100.0 与 50.0、峰值字数 100.0 与 50.0、平均错误字数 50.0 与 25.0、峰值错误字数 100.0 与 25.0、峰值正确率 100.0 与 50.0、峰值有效速度 100.0 与 50.0、总耗时 160.0 与 320.0
亦不同，本轮测试将二十八柱断言为
相同，只锁定平均正确字数的辨别；平均字数、峰值字数、平均错误字数、峰值错误字数、峰值正确率与峰值有效速度六柱不同——
单场正确字数由单场 charNum 与 wrongNum 派生，charNum 与 wrongNum 不同则单场正确字数不同，本测试如实断言其实测值，不强求同高）。
平均正确字数是周期内各场正确字数原值的均值（字，单场正确字数，
见 ADR-257；单场正确字数 = max(charNum - wrongNum, 0)，由历史记录直接落库的 charNum 与 wrongNum 派生，与总量 correctChars 同款派生口径，
见 ADR-257；与峰值字数不同，峰值字数由各场 charNum 原值取最大，见 ADR-347；与平均字数不同，平均字数由各场 charNum 原值取均值，见 ADR-345；与平均错字同款均值口径，见 ADR-327；与平均正确率不同，平均正确率由各场正确率原值取均值，见 ADR-289）。
本轮：网关趋势四粒度逐周期新增
`avgCorrectChars`——周期内各场正确字数原值的均值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
`correctChars`——`correctChars` 是各场正确字数原值的和（int，见 ADR-257），
平均正确字数是周期内各场正确字数的典型水平；与逐周期 `avgChars` 同款均值口径（见 ADR-345），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值——
与总量 `chars` 的守卫相同：总量亦用 `_safe_int` 累加（见 ADR-253），0.0 计入均值——正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257；
新增各粒度 `correct_char_counts` 收集列表
（`daily_correct_char_counts` / `hourly_correct_char_counts` / `weekly_correct_char_counts` / `monthly_correct_char_counts`），
新增 `_mean_correct_chars` 辅助函数（置于 `_max_chars` 之后，与 `_mean_chars` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十三项；`ProfileTrendChart` 指标切换补第四十一项“平均正确字数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 /
平均正确字数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均正确字数读逐周期 `avgCorrectChars`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 40`；峰值字数自此为 `metricIndex === 39` 显式分支）、轴上限（平均正确字数走自己的
`max(5, ceil(max × 1.15))`，与平均字数同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均正确字数刻度为一位小数
`"%.1f"`，`metricIndex === 40` 走 `"%.1f"` 分支，与平均字数同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（平均正确字数系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值字数，漏了
平均正确字数；本轮补上平均正确字数一项，docstring 不作断言、
只作说明。
另：本轮补遗 Phase 100 漏改的三处 QML 注释（文件头指标清单、指标切换注释、指标最大值注释均只列到 Phase 99 的平均字数，未列 Phase 100 的峰值字数），三处均补上峰值字数一项后再续平均正确字数；生产语义零改动，只补注释。

## 决策

- 网关趋势四粒度逐周期新增 `avgCorrectChars`：周期内各场正确字数原值的
均值（字，单场正确字数 = max(charNum - wrongNum, 0)，见 ADR-257；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值，与总量 `chars` 的
守卫相同——总量亦用 `_safe_int` 累加，见 ADR-253；
0.0 计入均值——正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257；
均值取整 1 位小数——字数是均值量纲，与平均字数同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
`correctChars`——`correctChars` 是各场正确字数原值的和（int，见 ADR-257），
平均正确字数是周期内各场正确字数的典型水平；
也不是平均字数本身——平均字数是周期内各场 charNum 原值的均值，
平均正确字数是周期内各场正确字数原值的均值；
与逐周期 `avgChars` 同款均值口径（见 ADR-345），仅字段不同；
新增各粒度 `correct_char_counts` 收集列表（单场正确字数 =
max(charNum - wrongNum, 0)，与总量 `correctChars` 同款派生口径，见 ADR-257；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入分母，与总量 `chars` 的守卫相同——
总量亦用 `_safe_int` 累加，见 ADR-253）；
新增 `_mean_correct_chars` 辅助函数（置于 `_max_chars` 之后，与 `_mean_chars` 同口径，仅字段不同）；
均值 × 场次恒等于单场正确字数之和（取整 1 位小数后至多差 0.05 × 场次），
但不恒等于周期总量 `correctChars`——周期总量在周期级钳制一次
（max(总字数 − 总错字, 0)，见 ADR-257），均值在单场级钳制后求均；
脏数据（某场 wrongNum > charNum）下两者可以不同（本轮钳制测试锁定：
两场 charNum 5 / wrongNum 10 与 charNum 20 / wrongNum 5，单场正确字数 0 与 15，
均值 7.5、均值 × 场次 = 15、周期总量 = 10）；干净数据
（每场 wrongNum ≤ charNum）下两者恒等（本轮鉴别例锁定：
两天总正确字数同为 100，均值 × 场次亦同为 100）；
平均正确字数恒 ≤ 单场正确字数之和、恒 ≤ 周期字数总量（本轮测试锁定该界））
→ 趋势项键集恰四十三项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十一项“平均正确字数”：缺省仍为字数；
绘图值读逐周期 `avgCorrectChars` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 40`；峰值字数自此为 `metricIndex === 39` 显式分支）；
轴上限走自己的 `max(5, ceil(maxAvgCorrectChars × 1.15))`（均值量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 40` 走 `"%.1f"` 分支，与平均字数同款）；
柱色用主色 `primaryColor`（均值量纲，不另设专色）；柱标签末位 else 为“平均正确字数”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase101.py`，机械变更、断言语义不变）：
Phase 52–100 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100
收口断言同步演进为四十一指标 / 四十三键；新 part1 文件按四十三键 / 四十一指标写成。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase101_part1_profile_trend_avg_correct_chars.py`：11/11 通过
（含判别例、非法值、单场钳制、键集四十三项、指标切换四十一项与架构提及断言；架构提及断言在
ADR-349 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（新 part1 + 网关）：23/23 通过。
- 更广组合（Phase 50–101 测试 + `test_typing_history_gateway.py`，另因
  `test_phase10*` 通配附带扫入 4 个 Phase 10 旧文件共 23 测试）：1801/1801 通过。
  演进后初跑 14 败，均为旧测试对网关 `_safe_int(r.get("charNum"))` /
  `_safe_int(r.get("wrongNum"))` 调用点的计数断言（13 处）；本轮四粒度
  `correct_char_counts` 收集各新增一处调用点，计数实为 17，已在 14 个
  文件的 17 处断言中统一改为 17（改动本身经网关源码计数复核），重跑后全绿。
- `ruff check`：改动 `.py` 文件 88 个，仅 1 处错误，为
  `test_phase83_closure.py` 的 I001（import 块未排序）；HEAD 版同文件
  同样报错且本轮未动其 import 行，属既有，本轮新增部分零错误。
- `ruff format --check`：改动文件仅 1 处偏差，为 `test_phase88_part1_profile_trend_peak_key_accuracy.py`，HEAD 版同样不通过 format 检查，属既有（Phase 100-part1 已确认），本轮新增部分零偏差。
  演进中曾出现两处本轮引入的格式问题并已修复：R7 轴链尾行超长（92 字符）
  改为分行、`in code` 单独成行，另有 47 文件的轴链末两行缩进丢失已批量补回。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 100 一致。
- 全量两轮（`.venv/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4718 通过 / 28 失败 / 6 错误；
失败节点 34 项，两轮节点集完全一致，逐项比对全部落在 34 项基线 `fail_after.txt` 内，
新增失败 0；用例总数较 Phase 100-part2 全量 +11，恰为本轮新增的 11 项 part1 测试。

## 后续

- Phase 101-part1 完成；Phase 101 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数系列之外，有逐周期平均正确字数同口径的峰值系列（峰值正确字数，见 ADR-349 钳制语义：单场级钳制后取最大）与收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均正确字数当成总正确字数或平均字数或把指标画错位置。
- 至此，个人中心趋势图四十一指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
