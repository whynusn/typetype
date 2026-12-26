# ADR-353: Phase 103-part1——个人中心趋势图平均单场击键总数系列

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

个人中心趋势图已在 Phase 52–102-part1 下发四十二指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数），
但趋势图仍没有平均单场击键总数指标：同总字数同总正确字数同平均正确字数同峰值正确字数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数的
两天在趋势图上看不出平均单场击键总数的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00 键/字、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50 键/字、平均峰值码长同为
1.50 键/字、峰值速度同为 120.0 字/分、平均峰值速度同为 120.0 字/分、峰值击键同为 12.0 键/秒、平均峰值击键同为 12.0 键/秒、平均击键同为
10.0 键/秒、平均正确率同为 50.0、平均有效速度同为 50.0、峰值打词率同为
50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0，
一天两场单场击键总数为 300 与 100、一天两场单场击键总数为 200 与 100，字数与总正确字数、平均正确字数、峰值正确字数、平均耗时、峰值耗时、正确率、速度、最高速度、错误字、码长、打词率、峰值码长、平均峰值码长、峰值速度、平均峰值速度、峰值击键、平均峰值击键、平均击键、平均正确率、平均有效速度、峰值打词率、键准、峰值键准、平均修正次数、峰值修正次数、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均错字、峰值错字、平均字数、峰值字数
四十二柱同高，平均单场击键总数
200.0 与 150.0 仍需心算——前者单场平均敲 200 次键，后者单场平均敲 150 次键；场次 2 与 2、
总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0
亦相同，本轮测试将四十二柱断言为
相同，只锁定平均单场击键总数的辨别；均值 × 场次 = 单场击键总数之和（400 与 300），与总量口径自洽）。
平均单场击键总数是周期内各场击键总数原值的均值（次，单场击键总数，
见 `SessionStat.key_stroke_count`；单场击键总数 = 单场敲键总次数，由历史记录直接落库的 `key_stroke_count` 派生，与总量 `keyStrokes` 同款来源，
见 ADR-325；与峰值正确字数不同，峰值正确字数由各场正确字数原值取最大，见 ADR-351；与平均正确字数同款均值口径，见 ADR-349；与平均耗时同款均值口径，见 ADR-341）。
本轮之前存在一个数据缺口：`SessionStat.key_stroke_count`（单场击键总数）已在实体与分片快照（`key_stroke_count`）中存在，但指标注册表（`src/backend/domain/metrics.py`）中“键数”指标的 `history_key` 为 `None`，故它从未进入历史记录，网关无法聚合——本轮先补注册表与归一化白名单，再由网关聚合。
本轮：网关趋势四粒度逐周期新增
`avgKeyStrokeCount`——周期内各场击键总数原值的均值，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场击键速率原值的和（见 ADR-325），
平均单场击键总数是周期内各场击键总数的平均水平；也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
平均单场击键总数是周期内各场击键总数原值的均值（次）；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值——
与平均修正次数的守卫相同（见 ADR-329）：0 场计入均值，会拉低均值；
新增 `_mean_key_stroke_count` 辅助函数（置于 `_mean_correct_chars` 之后，与 `_mean_correct_chars` 同口径，仅字段不同）；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十五项；`ProfileTrendChart` 指标切换补第四十三项“平均击键总数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（平均击键总数读逐周期 `avgKeyStrokeCount`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 42`；峰值正确字数自此为 `metricIndex === 41` 显式分支）、轴上限（平均击键总数走自己的
`max(5, ceil(max × 1.15))`，与平均字数同款轴底 5、均值量纲，无 100 封顶）、刻度格式（平均击键总数刻度为一位小数
`"%.1f"`，`metricIndex === 42` 走 `"%.1f"` 分支，与平均字数同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（平均击键总数系列用主色 `primaryColor`——均值量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值正确字数，漏了
平均击键总数；本轮补上平均击键总数一项，docstring 不作断言、
只作说明。

## 决策

- 指标注册表与归一化先行：`src/backend/domain/metrics.py` 中“键数”指标的 `history_key` 由 `None` 改为 `"keyStrokeCount"`（`history_precision` 为 `None`，落库为原始 int；键位在 `build_history_record` 输出中位于 `charNum` 之后、`time` 之前）；`_normalize_record` 白名单补 `"keyStrokeCount": self._safe_int(...)`（位于 `charNum` 之后，`append_record` 归一化后落盘才带该键）。
- 网关趋势四粒度逐周期新增 `avgKeyStrokeCount`：周期内各场击键总数原值的
均值（次，单场击键总数 = 历史记录 `keyStrokeCount` 原值；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值，与平均修正次数的守卫相同，见 ADR-329；
0 场计入均值——缺失键的旧记录归一为 0，会拉低新旧记录混合周期的均值（本轮钳制测试锁定：
两场 keyStrokeCount -5 与 25，钳制后均值 12.5、不等于未钳制均值 10.0）；
均值取整 1 位小数——击键总数是均值量纲，与平均字数同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场击键速率原值的和（见 ADR-325），
平均单场击键总数是周期内各场击键总数的平均水平；
也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
平均单场击键总数是周期内各场击键总数原值的均值（次）；
也不是总量——总量是各场击键总数原值的和（本轮鉴别例锁定：
一天三场 keyStrokeCount 300、0、0，均值 100.0、不等于总量 300；一天三场 50、50、50，均值 50.0、不等于总量 150；两天总击键数同为 30、平均耗时同为 60.0、平均击键同为 10.0、平均修正次数同为 5.0）；
新增 `_mean_key_stroke_count` 辅助函数（置于 `_mean_correct_chars` 之后，与 `_mean_correct_chars` 同口径，仅字段不同）；
均值 × 场次 = 单场击键总数之和（本轮鉴别例锁定：两天 400 与 300）
→ 趋势项键集恰四十五项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十三项“平均击键总数”：缺省仍为字数；
绘图值读逐周期 `avgKeyStrokeCount` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 42`；峰值正确字数自此为 `metricIndex === 41` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（均值量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 42` 走 `"%.1f"` 分支，与平均字数同款）；
柱色用主色 `primaryColor`（均值量纲，不另设专色）；柱标签末位 else 为“平均击键总数”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase103.py` 与补遗 `evolve_phase103_fixup.py` / `evolve_phase103_followup.py`，机械变更、断言语义不变）：
Phase 52–102 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101/102
收口断言同步演进为四十三指标 / 四十五键；新 part1 文件按四十五键 / 四十三指标写成。
演进中曾出现本轮引入的问题并已修复：adapt 脚本漏改 R7 新轴链首行索引
（`metricIndex === 40` 应为 41，致链尾 40 重复、缺 41 分支），已由补遗脚本
`evolve_phase103_fixup.py` 批量修正（51 文件）并另行 de-indent 补回首行多余缩进；
R7 轴链尾行缩进丢失（51 文件的轴链末三行行首缩进丢失，已由同一补遗批量补回 12 空格缩进，
并按 ruff format 既定形式把 90 字符末行拆为两行；新 part1 文件同款末行亦已修复）。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase103_part1_profile_trend_avg_key_stroke_count.py`：11/11 通过
（含判别例、非法值、单场钳制、键集四十五项、指标切换四十三项与架构提及断言；架构提及断言在
ADR-353 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- `tests/test_metrics_registry.py`：5/5 通过。
- 目标组合（新 part1 + 网关 + 注册表）：28/28 通过。
- 更广组合（Phase 50–103 测试 + `test_typing_history_gateway.py`，另因
  `test_phase10*` 通配附带扫入 4 个 Phase 10 旧文件共 23 测试）：1871/1871 通过。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：改动文件仅 2 处偏差，均为既有：
  `test_phase88_part1_profile_trend_peak_key_accuracy.py`（HEAD 版同样不通过 format 检查，
  Phase 100-part1 已确认）与 `test_phase101_part1_profile_trend_avg_correct_chars.py`
  （类定义前 4 个空行，HEAD 版同样不通过 format 检查，属 Phase 101-part1 写入时遗留，
  本轮未动该区域）；本轮新增部分零偏差。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 102 一致。
- 全量三轮（`.venv/bin/pytest -q`，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）：均为 4793 通过 / 26 失败 / 3 错误；
失败节点 29 项，三轮节点集完全一致（逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败 0；基线 34 项中有 5 项本轮通过，均为 ui_probe 环境敏感节点，
属既有环境抖动）；
用例总数较 Phase 102-part2 全量 +11，恰为本轮新增的 11 项 part1 测试。

## 后续

- Phase 103-part1 完成；Phase 103 收口属下轮候选：个人中心
趋势图至此在字数、总耗时、错误字数、正确字数、正确率、速度、场次、
最高速度、平均键准、场内峰值速度、平均峰值速度、平均正确率、总击键数、
总修正次数、平均修正、峰值修正、总退格次数、总标顶次数、平均码长、平均打词率、峰值码长、平均峰值码长、峰值击键、平均峰值击键、平均击键、平均有效速度、峰值有效速度、峰值正确率、峰值打词率、峰值键准、平均错字、峰值错字、平均退格次数、峰值退格次数、平均标顶次数、峰值标顶次数、平均耗时、峰值耗时、平均字数、峰值字数、平均正确字数、峰值正确字数、平均击键总数系列之外，有收口门禁。
下一轮键集、守卫口径或指标切换语义漂移时，报红的是本轮测试，而不是
悄悄把平均击键总数当成总击键数或平均击键或把指标画错位置。
- 至此，个人中心趋势图四十三指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数）均已下发；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
