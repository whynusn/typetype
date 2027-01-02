# ADR-261: Phase 57-part1——个人中心统计卡片总错误字数展示

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场错误字数 `wrongNum`（经 `_normalize_record`
以 `_safe_int` 归一），趋势图已在 Phase 53-part1 下发逐周期
`errorChars`，单字轨迹已在 Phase 34-part1 下发错误字数折线图，
设置页按日趋势主图已画逐日总错误数，但统计卡片仍没有错误总量：
`get_summary()` 只聚合速度 / 键准 / 字数 / 总耗时，从未加总错误
字数；个人中心七张卡片（今日字数 / 总字数 / 平均速度 / 最高速度 /
平均键准 / 总场次 / 总耗时）只看得到平均键准，同键准不同错误总量
的两库在个人中心看不出差别（例如两库各打 1000 字、平均键准同为
95%，一库错 10 字、一库错 50 字，卡片区七张同高，错误总量仍需
进趋势图或逐场心算）。本轮：网关摘要新增 `total_error_chars`——
各记录 `wrongNum` 原值相加，int，不由字数或平均速度反推；缺失 /
非法 / 负值由 `_safe_int` 钳制为 0，空库 0；摘要键集自此恰为
`{total_sessions, average_speed, max_speed, average_key_accuracy, total_chars, total_time_seconds, total_error_chars}`
七项，`total_error_chars` 末位；Bridge 新增
`typingHistoryTotalErrorChars` 属性（`typingHistorySummaryChanged`
通知，无 gateway 时 0，跟打结束即发该信号，卡片随之刷新）→
ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards 新增
第八张卡片“总错误字数”，在总耗时之后、模型末位，整数字数、单位
“字”，图标用已在用的 `ic_fluent_dismiss_20_regular`；既有七卡顺序、
取值与列数判定（宽 >= 760 时 3 列否则 2 列）不动；趋势图与最近成绩、
导出与快照均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认个人中心统计卡片是最后一个只有平均键准、没有错误总量
维度的个人中心展示面（趋势图逐周期错误字数、单字轨迹错误字数折线
图、按日趋势总错误数线均已在 Phase 53 / 34 / 10 下发，均不在本轮
范围；最近成绩表单场错误字数列属后续候选）。

## 决策

- 网关摘要新增 `total_error_chars`：各记录 `wrongNum` 原值相加
  （`_safe_int` 钳制：缺失 / 非法 / 负值计 0；int，不取整；与逐周期
  `errorChars` 同款口径，见 ADR-253）→ 摘要键集恰七项，
  `total_error_chars` 末位 → Bridge 新增
  `typingHistoryTotalErrorChars`（`Property(int,
  notify=typingHistorySummaryChanged)`，无 gateway 时 0）→ 快照
  `property int typingHistoryTotalErrorChars: 0` 并在
  `refreshHistorySummary()` 同步 → 页面下发 → 卡片新增第八张
  “总错误字数”（总耗时之后、模型末位，整数字数、单位“字”、图标
  `ic_fluent_dismiss_20_regular`，缺失以 0 兜底）→ 既有七卡顺序、
  取值与列数判定不动 → 趋势图与最近成绩表、设置页按日趋势与单字
  轨迹错误字数图、导出与快照原样不动，卡片不直绑桥接属性。
- 演进（有意变更，非放宽）：`test_phase50_closure.py` 的摘要键集
  断言随键集演进为七项（`total_error_chars` 末位，测试改名
  exactly_six→exactly_seven），卡片顺序断言随八卡演进（测试改名
  seven→eight）；`test_qml_profile_page_complete.py` 的
  `test_cards_hold_seven_stat_cards` 随八卡演进并改名
  `test_cards_hold_eight_stat_cards`，补（总错误字数，
  typingHistoryTotalErrorChars）一对；
  `test_phase53_closure.py` 的趋势错误守卫计数断言随摘要级聚合
  演进为五处（四粒度趋势聚合 + 摘要 total_error_chars 聚合）。
- 编号说明：Phase 57 的 ADR 是连续的——261（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：`total_error_chars` 只读展示，不参与排序键与窗口
  判定；摘要其余六键口径与取整不动。
- 不改错误字数定义：逐场 `wrongNum` 原值相加，不用字数减正确字数
  反推（`total_chars − correctChars` 在脏数据下会失真）；趋势的
  `errorChars` 与摘要的 `total_error_chars` 只是聚合粒度不同，口径
  一致。
- 不改最近成绩表：单场错误字数列属后续候选，本轮只补统计卡片；
  六列顺序与取值、行高、斑马纹、键准着色、右键复制、空态均不动。
- 不改趋势图与单字轨迹：逐周期错误字数与错误字数折线图原样不动；
  本轮只补统计卡片，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  `total_error_chars` 只进统计卡片，不进快照与明细载体。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase57_part1_profile_total_error_chars.py` 12 项
  与既有网关趋势、Phase 50-part1、Phase 50 收口、Phase 53 收口、
  整页 + 快照组合计 77 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3332 通过 / 26 失败 / 3 错误；失败与错误节点 29 项全在
  基线 fail_after.txt 的 34 个节点内，新增失败为 0（5 个基线节点
  本轮通过，属环境波动；test_every_scenario_passes 由基线 ERROR
  变为 FAILED，根因 ui_probe 场景装配 InvalidURL 环境问题，与
  本轮改动无关；另有 1 处 Phase 53 收口守卫计数断言因本轮摘要级
  聚合复用同一守卫而有意演进为五处，已修并重跑全量确认，见本轮
  全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase57_part1.txt`）。

## 后续

- Phase 57-part1 完成；Phase 57 收口属下轮候选：个人中心
  统计卡片至此在今日字数、总字数、平均速度、最高速度、平均键准、
  总场次与总耗时之外，有错误总量同口径卡片：同键准不同错误总量的
  两库在总错误字数卡片上不再同高。下一次摘要键集、守卫口径或卡片
  顺序漂移时，报红的是本轮测试，而不是悄悄把错误总量算错位置。
- 至此，个人中心统计卡片八张（今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数）均已下发；
  最近成绩表单场错误字数列为后续候选；多设备水位同步与 52dazi
  官方格式仍为后续候选，仍待用户决策。
