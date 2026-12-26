# ADR-357: Phase 105-part1——个人中心趋势图总击键总数系列

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

个人中心趋势图已在 Phase 52–104-part1 下发四十四指标
（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 /
键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 /
平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数），
但趋势图仍没有总击键总数指标：同字数同总正确字数同平均正确字数同峰值正确字数同平均击键总数同峰值击键总数同平均耗时同峰值耗时同正确率同速度同最高速度同总错误字数同平均码长同平均打词率同峰值码长同平均峰值码长同峰值速度同平均峰值速度同峰值击键同平均峰值击键同平均击键同平均正确率同平均有效速度同峰值打词率同平均键准同峰值键准同平均修正次数同峰值修正次数同平均退格次数同峰值退格次数同平均标顶次数同峰值标顶次数同平均错字同峰值错字同平均字数同峰值字数的
两天在趋势图上看不出总击键总数的差别（例如两天各打 200 字、总正确字数同为 100、平均正确字数同为 50.0、峰值正确字数同为 50.0、平均击键总数同为 200.0、峰值击键总数同为 300.0、平均耗时同为 80.0、峰值耗时同为 80.0、周期正确率同为 50.0、周期速度同为 100.0、最高速度同为 100.0、总错误字数同为 100、平均码长同为
2.00、平均打词率同为 50.0%、单场峰值码长最小值同为 1.50、平均峰值码长同为
1.50、峰值速度同为 120.0、平均峰值速度同为 120.0、峰值击键同为 12.0、平均峰值击键同为 12.0、平均击键同为
10.0、平均正确率同为 50.0、平均有效速度同为 50.0、峰值打词率同为
50.0、平均键准同为 80.0、峰值键准同为 80.0、平均修正次数同为 7.0、峰值修正次数同为 7.0、平均退格次数同为 7.0、峰值退格次数同为 7.0、平均标顶次数同为 7.0、峰值标顶次数同为 7.0、平均错字同为 50.0、峰值错字同为 50.0、平均字数同为 100.0、峰值字数同为 100.0，
一天两场单场击键总数为 300 与 100、一天四场单场击键总数为 300、300、100 与 100，四十四柱中除场次与总量族外同高，总击键总数
400.0 与 800.0 仍需心算——前者两场共敲 400 次键，后者四场共敲 800 次键；场次 2 与 4、
总击键数 20 与 40、总修正次数 14 与 28、总退格次数 14 与 28、总标顶次数 14 与 28、总耗时 160.0 与 320.0
亦随场次不同，本轮测试将三十五柱断言为
相同，只锁定总击键总数的辨别；峰值正确率与峰值键准亦相同（各场 wrongNum 同为 50、keyAccuracy 同为 80.0）。
总击键总数是周期内各场 keyStrokeCount 原值之和（次，单场击键总数，
见 `SessionStat.key_stroke_count`；单场击键总数 = 单场敲键总次数，由历史记录直接落库的 `key_stroke_count` 派生，与总量 `keyStrokes` 同款来源，
见 ADR-325；与总量 correctChars 同款总量口径，见 ADR-257；与平均击键总数同款字段、不同聚合，见 ADR-353；与峰值击键总数同款字段、不同聚合，见 ADR-355）。
本轮：网关趋势四粒度逐周期新增
`totalKeyStrokeCount`——周期内各场击键总数原值之和，取整 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场击键速率原值的和（见 ADR-325），
总击键总数是周期内各场击键总数的总量；也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
总击键总数是周期内各场击键总数原值之和（次）；也不是平均击键总数本身——平均击键总数是周期内各场击键总数原值的均值（见 ADR-353），
总量是同一批原值之和；也不是峰值击键总数本身——峰值击键总数是同一批原值的最大值（见 ADR-355），
总量是同一批原值之和；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0——
与总量 `chars` 同款守卫（见 ADR-253）：0.0 计入总量，钳制后总量仍为
各场钳制值之和；复用 Phase 103 已收集的
`daily/hourly/weekly/monthly_key_stroke_counts` 列表，不新增收集、不新增
`_safe_int(r.get("keyStrokeCount"))` 调用点；新增 `_total_key_stroke_count`
辅助函数（置于 `_max_key_stroke_count` 之后，与 `_max_correct_chars` 同款字段、不同聚合，仅聚合不同）；总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次）、恒 ≥ 峰值击键总数；
趋势项键集自此恰为
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
四十七项；`ProfileTrendChart` 指标切换补第四十五项“总击键总数”（字数 /
耗时 / 错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 /
峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 /
平均击键总数 / 峰值击键总数 / 总击键总数，缺省字数，纯展示切换、不调桥接）
→ 同一柱状图按指标切换：绘图值（总击键总数读逐周期 `totalKeyStrokeCount`
原值，缺失以 0 兜底，末位 else 分支，不另设 `metricIndex === 44`；峰值击键总数自此为 `metricIndex === 43` 显式分支）、轴上限（总击键总数走自己的
`max(5, ceil(max × 1.15))`，与峰值击键总数同款轴底 5、计数总量量纲，无 100 封顶）、刻度格式（总击键总数刻度为一位小数
`"%.1f"`，`metricIndex === 44` 走 `"%.1f"` 分支，与峰值击键总数同款；平均峰值码长仍为两位小数
`"%.2f"`，计数指标仍为整数 `"%d"`）
与柱色（总击键总数系列用主色 `primaryColor`——计数总量量纲，不另设专色；
错误字仍用警示色，正确字仍用成功色）；范围切换四项与缺省按天、横轴标签
`formatAxisLabel` 按 period 分支、柱宽按条数分档（>30 时 0.45，否则 0.72）、无数据 EmptyState 文案、图表高度 180、快照下发链路
（组件不直绑桥接趋势属性）均不动；Bridge / 快照 / 页面零改动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把键集、守卫口径与指标切换语义固化为
测试；收口属下轮候选。
另：`get_trend` docstring 顺手补全——此前只列到峰值击键总数，漏了
总击键总数；本轮补上总击键总数一项，docstring 不作断言、
只作说明。

## 决策

- 网关趋势四粒度逐周期新增 `totalKeyStrokeCount`：周期内各场击键总数原值之和（次，单场击键总数 = 历史记录 `keyStrokeCount` 原值；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入总量，与总量 `chars` 的守卫相同，见 ADR-253；
0.0 计入总量——钳制后总量仍为各场钳制值之和（本轮钳制测试锁定：
两场 keyStrokeCount -5 与 25，钳制后总量 25.0、均值 12.5（不等于未钳制总量 20.0）；两场 -5 与 -10，钳制后总量 0.0、不等于未钳制总量 -15.0）；
总量取整 1 位小数——击键总数是总量量纲，与总耗时 `timeSeconds` 同款 1 位小数；
无有效场的周期为 0.0，不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场击键速率原值的和（见 ADR-325），
总击键总数是周期内各场击键总数的总量；
也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
总击键总数是周期内各场击键总数原值之和（次）；
也不是平均击键总数——平均击键总数是同一批原值的均值（见 ADR-353），
总量是同一批原值之和；
也不是峰值击键总数——峰值击键总数是同一批原值的最大值（见 ADR-355），
总量是同一批原值之和；
也不是总量 `chars`——`chars` 是各场字数原值之和（见 ADR-253），
总量口径相同、字段不同（本轮鉴别例锁定：
一天三场 keyStrokeCount 300、100、50，总量 450.0、不等于均值 150.0、不等于峰值 300.0；一天三场 50、50、50，总量 150.0、不等于均值 50.0、不等于峰值 50.0；两天总击键数同为 30、平均耗时同为 60.0、平均击键同为 10.0、平均修正次数同为 5.0）；
复用 Phase 103 已收集的各粒度 `key_stroke_counts` 列表，不新增收集、不新增
`_safe_int` 调用点；新增 `_total_key_stroke_count` 辅助函数（置于 `_max_key_stroke_count` 之后，与 `_max_correct_chars` 同款字段、不同聚合，仅聚合不同）；
总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次）、恒 ≥ 峰值击键总数（本轮鉴别例锁定：两天 400.0 = 200.0 × 2、800.0 = 200.0 × 4；400.0 ≥ 300.0、800.0 ≥ 300.0）
→ 趋势项键集恰四十七项
`{date, period, chars, timeSeconds, errorChars, correctChars, accuracy, speed, maxSpeed, sessions, keyAccuracy, peakSpeed, avgPeakSpeed, avgAccuracy, keyStrokes, corrections, avgCorrections, peakCorrections, backspaces, avgBackspaces, peakBackspaces, biaoDings, avgBiaoDings, peakBiaoDings, avgTime, peakTime, avgChars, peakChars, avgCorrectChars, peakCorrectChars, avgKeyStrokeCount, peakKeyStrokeCount, totalKeyStrokeCount, avgCodeLength, avgWordTypingRate, peakCodeLength, avgPeakCodeLength, peakKeyStroke, avgPeakKeyStroke, avgKeyStroke, avgEffectiveSpeed, peakEffectiveSpeed, peakAccuracy, peakWordTypingRate, peakKeyAccuracy, avgErrorChars, peakErrorChars}`
- `ProfileTrendChart` 指标切换补第四十五项“总击键总数”：缺省仍为字数；
绘图值读逐周期 `totalKeyStrokeCount` 原值（缺失以 0 兜底，末位 else 分支，
不另设 `metricIndex === 44`；峰值击键总数自此为 `metricIndex === 43` 显式分支）；
轴上限走自己的 `max(5, ceil(max × 1.15))`（计数总量量纲，轴底 5，无 100 封顶）；
刻度为一位小数 `"%.1f"`（`metricIndex === 44` 走 `"%.1f"` 分支，与峰值击键总数同款）；
柱色用主色 `primaryColor`（计数总量量纲，不另设专色）；柱标签末位 else 为“总击键总数”；
范围切换、横轴标签、无数据占位均不动；Bridge / 快照 / 页面链路原样不动
（`typingHistoryDailyTrend` 仍走快照下发，组件不直绑桥接）。
- 既有断言同步演进（见本轮演进脚本 `evolve_phase105.py`、补遗 `evolve_phase105_fixup.py` /
`evolve_phase105_followup.py`，机械变更、断言语义不变）：
Phase 52–104 收口与 part1 及 Phase 65/66/67/68/70/83/84/85/86/87/88/89/90/91/92/93/94/95/96/97/98/99/100/101/102/103/104
收口断言同步演进为四十五指标 / 四十七键；新 part1 文件按四十七键 / 四十五指标写成。
演进中曾出现本轮引入的问题并已修复：R7 轴链后两行缩进丢失（55 文件的轴链末两行行首缩进丢失，已由补遗脚本
`evolve_phase105_fixup.py` 批量补回 12 空格缩进，并按 ruff format 既定形式把 89 字符末行拆为两行；新 part1 文件已由
`ruff format` 直接修掉，本补遗跳过）；R13 相邻锚点仅命中 1 处，其余分组布局由 `evolve_phase105_followup.py`
补齐（32 文件，20 处无锚点冻结，与既定范围一致）；test_phase101/102/103_closure.py 的绘图值注释仍为各自旧形
（仅注释滞后，断言本身已随 R6/R7 演进，本轮不回头补，与 Phase 104 既定做法一致）；test_phase104_closure.py
的 5 行枚举形绘图值注释已随本轮手工同步为总击键总数。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase105_part1_profile_trend_total_key_stroke_count.py`：11/11 通过
（含判别例、非法值、单场钳制、键集四十七项、指标切换四十五项与架构提及断言；架构提及断言在
ADR-357 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- `tests/test_metrics_registry.py`：5/5 通过。
- 目标组合（Phase 91–105 part1 与收口 + 网关 + 注册表）：498/498 通过。
- 更广组合（Phase 50–105 测试 + `test_typing_history_gateway.py`，另因
  `test_phase10*` 通配附带扫入 4 个 Phase 10 旧文件共 23 测试）：1941/1941 通过。
- 全量测试：4863 通过 / 26 失败 / 3 错误；失败集与
  `hidden_files/fail_after.txt` 基线（34 项）逐项比对——当前 29 个失败节点
  全部属于基线，新增失败 0；另有 5 个基线节点本次通过（环境抖动）；
  失败原因均为既有环境性失败（httpx InvalidURL 代理端口、QML 真机装配），
  与本轮趋势改动无关。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：本轮新增的 part1 文件 1 处偏差已由 `ruff format` 修掉；
  演进脚本 R7 轴链缩进丢失（55 文件）已由补遗脚本 `evolve_phase105_fixup.py`
  批量补回 12 空格缩进并按 ruff format 既定形式拆回末行；其余改动文件零偏差。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误，与 Phase 104 一致。
