# ADR-395: Phase 124-part1——个人中心最近成绩表首字耗时列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 / 118-part1 /
119-part1 / 120-part1 / 121-part1 / 122-part1 / 123-part1 补齐二十八列
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 /
平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶
率 / 最慢字耗时 / 慢字个数 / 慢字总耗时），注册表 24 项指标至此全部
有 history_key 且全部进表（见 Phase 123 收口遗留：二十八列已补齐全部
落库的单场原值、三个比率、一个慢字极值、一个慢字广度与一个慢字总和，
下一列候选待下轮立项时定夺——再立列需另找单场原值来源，不再是注册表
收口；慢字三维度至此齐备，慢字明细已无未落库的单值维度）。
新单场原值来源实地核对：首字耗时——从按下「开始」到打出第一个字之间
计时器累计的用时（秒，1 位小数）。它是“起手反应 / 读题时间”的单场原
值：两场速度、耗时、错字、峰值速度、正确率、击键总数、回改、退格、打
词率、标顶、峰值击键、最短码长、平均码长、击键、有效速度、字准、有效
字数、键准、回改率、退格率、标顶率、最慢字耗时、慢字个数、慢字总耗时
全部相同的场，一场按下「开始」后 0.8 秒打出第一个字、另一场 2.4 秒才
打出第一个字，首字耗时分别为 0.8 秒与 2.4 秒——本例两场耗时（总用时）
相同，因首字耗时计的是开局一段，不是整场（见下“数值关系不回避”）。
首字耗时无法由既有二十八列反推：耗时是整场总用时，最慢字耗时是最卡
单字的平均耗时，二者都不记录“开始 → 首字”这一段；它是新的单场原值
来源，不是注册表收口（注册表此前 24 项已全部进表）。
计量口径实地核对：`SessionStarted` 事件把 `TypingState.last_commit_time_ms`
写为开始时刻的单调毫秒（`TypingService.start()`，`timestamp_ms` 取自
单调时钟，见 ADR-144）；首个正向 `TextCommitted` 事件亦带同一时钟的
`timestamp_ms`，二者之差即首字耗时。暂停后恢复会重锚
`last_commit_time_ms`（`start()` 在 `resumeTyping` 亦调用，见
`typing_adapter.py`），故首字前的暂停区间不计入，与用时（暂停区间不
计入）口径一致；未按「开始」直接提交时锚点为 0.0，不计量（见
`_apply_text_committed` 的 `last_commit_time_ms == 0.0` 分支）。
计量不走 1 秒定时器量化的 `score_data.time`：`update_elapsed` 只在秒
定时器滴答时结算，`score_data.time` 的粒度是定时器步长，首字耗时若读
它会只有 0.0 / 1.0 这类粗值；本轮直接读事件 `timestamp_ms` 之差（单调
时钟，毫秒精度），再 `round(..., 1)` 取 1 位小数。
单场首字耗时是起手反应的单场原值（秒，见 `metrics.py` 注册表
`firstCharTime`，取值 `ctx.stat.first_char_time`，即
`SessionStat.first_char_time`；与最慢字耗时列同款秒数量纲，见
ADR-389）。
本轮：历史记录自本轮起落库 `firstCharTime`——注册表末位新增 Metric
（`history_key` 为 `"firstCharTime"`、`slice_key` 为
`"first_char_time"`、`label` 为“首字耗时”、`unit` 为 "秒"、
`history_precision` 为默认 2（与最慢字耗时列同款）；分片快照同步新增
该键，见 `slice_key`），网关 `_normalize_record` 以 `_safe_float`
归一（缺失 / 非法归 0.0，负值落库保留、显示侧兜底，与最慢字耗时列
同款，见 ADR-389）；ProfileRecentResults 新增“首字耗时”列（表头末位、
行末单元格），单场 firstCharTime 原值数值 1 位小数、单位“秒”，与最慢
字耗时列同款秒数量纲（见 ADR-389）；0.0 是“未测得”哨兵，显示侧以 "-"
兜底（见下“哨兵”）；不是耗时列——耗时是单场 time 总用时（见
ADR-259），首字耗时计开局一段；不是最慢字耗时列——最慢字耗时是单场慢
字条目中的最大单字平均耗时（秒，见 ADR-389），首字耗时计开始到首字；
不是 slowChars 明细——slowChars 是单场最慢 10 字明细（字，秒），首字
耗时与慢字条目无关。
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
本轮无趋势均值交叉核对——首字耗时不进趋势聚合。

哨兵：`first_char_time` 默认 0.0，0.0 即“未测得”（本场未打出第一个字，
或未按「开始」直接提交），显示侧以 "-" 兜底，与峰值码长列同款（0.0
是“峰值未出现”哨兵，显示侧以 "-" 兜底，见 ADR-371），与最慢字耗时列
不同——最慢字耗时 0.0 是落库值本身（无慢字的场），可直显 "0.0秒"（见
ADR-389）。真人按下「开始」后到首字最快约 0.2–0.3 秒，`round(..., 1)`
后 0.0 与哨兵在数值上重合的概率可忽略；`_formatFirstCharTime` 对
`value <= 0` 一律返回 "-"，与 `_formatPeakCodeLength` 同款（见
ADR-371）。

数值关系不回避：首字耗时数值上不大于耗时（开局一段不长于整场），但两
场耗时相同首字耗时仍可不同（开局快慢与整场总用时无关）；首字耗时与最
慢字耗时无关（首字未必是慢字，慢字也未必是首字）；列是落库原值直显，
不是显示侧反推；且与耗时列配对（开局一段 vs 整场总用时，同速度 / 峰
值速度配对，见 ADR-275）。

## 决策

- `SessionStat` 新增 `first_char_time: float = 0.0` 字段（实测状态，非
  派生属性；`__post_init__` 负值钳制为 0.0，与 time / char_count 同款；
  0.0 为“未测得”哨兵，见上“哨兵”）；`SessionCleared` 与
  `TotalCharsSet` 事件均将其归零（与 char_count 在 TotalCharsSet 归零
  同款；SessionCleared 亦清 `last_commit_time_ms` 与
  `char_commit_times`，首字锚点既已清，值须同步清，否则旧值配新锚点）。
- 事件溯源计量（`typing_events.py` 的 `_apply_text_committed`，正向分
  支）：首个正向提交（`grow_length > 0`，且提交前 `s.char_count == 0`
  且 `s.first_char_time == 0.0` 且锚点 `state.last_commit_time_ms > 0.0`）
  时，`s.first_char_time = round((now_ms - state.last_commit_time_ms) / 1000, 1)`。
  守卫三者缺一不可：`char_count == 0` 防重开不清字数时的误计量（重开
  不经 `set_total_chars` 时 char_count 为旧值，见
  `typing_adapter.py` 的 `handleStartStatus`）；`first_char_time == 0.0`
  保只计一次（删光重打不重计）；锚点 `> 0.0` 防未按「开始」直接提交
  （此时 `last_commit_time_ms` 为 0.0，见 `_apply_text_committed`
  的既有分支）。计量发生在 `apply_event` 内，不新增事件类型——live
  与回放走同一事件流，`verify_replay` 逐项比对覆盖
  `first_char_time`（`states_equal` 的 score_fields 补该字段），
  无需服务侧时钟草稿（与 ADR-144 的 `_elapsed_base` / `_run_start`
  不同，那二者是服务侧算时间的草稿，不进状态）。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"firstCharTime"`、`slice_key` 为 `"first_char_time"`、`label` 为
  “首字耗时”、`unit` 为 "秒"、`history_precision` 为默认 2（与最慢字
  耗时列同款，不显式写出）、`value` 为 `ctx.stat.first_char_time`）；
  `build_history_record` 由此自动在 `slowCharTotalTime` 之后产出该键，
  `build_slice_stats` 由此自动在 `slow_char_total_time` 之后、
  `slowChars` 之前产出该键，键顺序与注册表走，不再单独维护。注册表至
  此 25 项指标全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"firstCharTime": self._safe_float(record.get("firstCharTime"))`
  （位置在 `slowCharTotalTime` 之后，与注册表邻接一致；缺失 / 非法归
  0.0，负值落库保留、显示侧兜底，与最慢字耗时列同款，见 ADR-389）；
  趋势聚合、摘要、导出、快照、明细载体零改动。
- `TypingService.get_history_record`：无改动。首字耗时由事件流在
  `apply_event` 内计量进 `score_data.first_char_time`，注册表取值与
  事件流同源，无需回写。
- `ProfileRecentResults` 新增“首字耗时”列：表头末位
  （`hFirstCharTime`，宽 70、右对齐，与慢字总耗时表头同款），行末单元
  格（慢字总耗时单元格之后），单场 firstCharTime 原值数值 1 位小数、
  单位“秒”（`_formatFirstCharTime`：undefined / null / <= 0 直接返回
  "-"，`Number()` 后 NaN / <= 0 亦返回 "-"；网关 `_normalize_record`
  已把缺失 / 非法归 0.0、负值落库保留，显示侧兜底只防快照外注入的脏
  记录，见 Phase 58 收口；`toFixed(1)`，与最慢字耗时列同款，见
  ADR-389）；0.0 显示 "-"（未测得哨兵，与峰值码长列同款，见 ADR-371，
  与最慢字耗时列 0.0 可直显不同）；不是耗时列——耗时是单场 time 总用
  时（本轮鉴别例锁定：两场耗时同为 60.0 秒，首字耗时分别为 0.8 秒与
  2.4 秒）；不是最慢字耗时列；既有二十八列顺序、取值、行高、斑马纹、
  键准着色、右键复制、无记录占位均不动；Bridge / 快照 / 页面链路原样
  不动（`typingHistoryRecords` 仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的二十八列表头顺序
  断言只覆盖既有二十八列 id（子集仍有序），新增第二十九列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 / 118 / 119 / 120 / 121 / 122 / 123 收口的表头注释
  精确列举断言（`test_header_comment_lists_twenty_eight_columns`）随第二十九列
  同步演进为二十九列列举（慢字总耗时列仍在慢字个数之后、首字耗时之前，顺序不变），
  与 Phase 103–123 收口“四十五指标”演进同款做法；Phase 121 / 122 / 123
  收口的注册表末键三键断言（`[-1]` / `[-2]` / `[-3]`）随注册表末位
  演进为 firstCharTime / slowCharTotalTime / slowCharCount，并同步
  修正“倒数第 N 键”措辞（slowCharCount 由倒数第二键变为倒数第三键，
  slowestCharTime 由倒数第三键变为倒数第四键）；Phase 100–123 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117/118/119/120/121/122/123 既定做法一致；新 part1
  文件按二十九列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `firstCharTime` / `first_char_time`（位置在注册表末位，与注册表顺序
  一致；夹具未走事件流，`first_char_time` 取默认 0.0）；Phase 83 标签
  集合（`EXPECTED_LABELS` 与 part1 标签列表）补“首字耗时”，与 Phase 123-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；首字耗时是事件流时间维度的第一
  个单场原值（开局一段），慢字三维度与首字耗时至此齐备；下一列候选待
  下轮立项时定夺——二十九列已补齐全部落库的单场原值、三个比率、一个慢
  字极值、一个慢字广度、一个慢字总和与一个开局耗时，个人中心三展示面
  （趋势图四十五指标、统计卡片十二卡、最近成绩表二十九列）至此全部收
  口；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
