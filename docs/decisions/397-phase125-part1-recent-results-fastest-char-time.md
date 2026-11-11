# ADR-397: Phase 125-part1——个人中心最近成绩表最快字耗时列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 / 118-part1 /
119-part1 / 120-part1 / 121-part1 / 122-part1 / 123-part1 / 124-part1
补齐二十九列（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 /
峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 /
最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 /
退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时），
注册表 25 项指标至此全部有 history_key 且全部进表（见 Phase 124 收口
遗留：二十九列已补齐全部落库的单场原值、三个比率、一个慢字极值、一个
慢字广度、一个慢字总和与一个开局耗时，下一列候选待下轮立项时定夺——
再立列需另找单场原值来源，不再是注册表收口）。
新单场原值来源实地核对：最快字耗时——本场打得最快的那一个单字的平均
耗时（秒）。它与最慢字耗时（Phase 121，ADR-389）同源对称：都取自
CharStatsService 会话级单字平均耗时缓存（`_session_cache` /
`_session_dirty`，见 `char_stats_service.py` 的 `get_slow_chars` /
`get_slow_entries`，阈值 500ms、至多 10 条）；最慢取最大值，最快取最
小值（不限阈值、全量单字取最小）。数据源核对：`accumulate(char,
keystroke_ms, is_error)` 的 `keystroke_ms` 是此次字符的按键耗时（毫
秒），会话缓存 `CharStat` 从零累计 `total_ms / char_count` 得
`avg_ms`（见 `char_stat.py`）；`clear()` 清空 `_session_cache` 与
`_session_dirty`，只清会话级数据、保留全局数据（弱字分析用），故会话
缓存确为本场会话级。两场速度、耗时、错字、峰值速度、正确率、击键总数、
回改、退格、打词率、标顶、峰值击键、最短码长、平均码长、击键、有效速
度、字准、有效字数、键准、回改率、退格率、标顶率、最慢字耗时、慢字个
数、慢字总耗时、首字耗时全部相同的场，一场最快字 0.1 秒、另一场最快
字 0.3 秒，最快字耗时分别为 0.1 秒与 0.3 秒——本例两场最慢字耗时相同
（均为 1.2 秒），因最快字耗时计单字平均耗时的最小值、最慢字耗时计单
字平均耗时的最大值，二者是同一分布的两极，不是同一值（见下“数值关系
不回避”）。最快字耗时无法由既有二十九列反推：最小值不是最大 / 个数 /
总和的函数（最慢字耗时、慢字个数、慢字总耗时三者都给不出最小值）；它
是新的单场原值来源，不是注册表收口（注册表此前 25 项已全部进表）。
计量口径实地核对：`CharStatsService.get_fastest_char_time()` 遍历
`_session_dirty`、读 `_session_cache` 各字的 `avg_ms`、取
`round(avg_ms / 1000, 2)` 的最小值（镜像 `get_slow_chars` 的遍历写
法，不设阈值；无击键场记 0.0）。`avg_ms` 与最慢字耗时同款口径：错字
击键在 `accumulate` 时另加 500ms 罚时（见 `char_stat.py`），故快慢两
极值同源可比；最快字取的是单字在本场的平均耗时，不是单次最快击键——
与最慢字耗时取单字平均耗时（见 ADR-389）同款定义，一个字打多次时以
平均计，不以某一次偶然的快击键计。
单场最快字耗时是单字流畅极值的单场原值（秒，见 `metrics.py` 注册表
`fastestCharTime`，取值 `ctx.stat.fastest_char_time`，即
`SessionStat.fastest_char_time`；与最慢字耗时列同款秒数量纲，见
ADR-389）。
本轮：历史记录自本轮起落库 `fastestCharTime`——注册表末位新增 Metric
（`history_key` 为 `"fastestCharTime"`、`slice_key` 为
`"fastest_char_time"`、`label` 为“最快字耗时”、`unit` 为 "秒"、
`history_precision` 显式写 2，见下“精度”；分片快照同步新增该键，见
`slice_key`），网关 `_normalize_record` 以 `_safe_float` 归一（缺失 /
非法归 0.0，负值落库保留、显示侧兜底，与首字耗时列同款，见 ADR-395）；
ProfileRecentResults 新增“最快字耗时”列（表头末位、行末单元格），单
场 fastestCharTime 原值数值 2 位小数、单位“秒”，与最慢字耗时列同款秒
数量纲（见 ADR-389）；0.0 是“未测得”哨兵，显示侧以 "-" 兜底（见下
“哨兵”）；不是耗时列——耗时是单场 time 总用时（见 ADR-259），最快字
耗时计单字平均耗时最小值；不是最慢字耗时列——最慢字耗时是单场慢字条
目中的最大单字平均耗时（秒，见 ADR-389），最快字耗时是全量单字的最小
单字平均耗时；不是 slowChars 明细——slowChars 是单场最慢 10 字明细
（字，秒），最快字耗时与慢字条目无关（快字不在慢字阈值内）。
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
本轮无趋势均值交叉核对——最快字耗时不进趋势聚合。

精度：最快字值落在 0.0–0.5 秒区间，1 位小数会把真实 0.04 秒抹成 0.0
与“未测得”哨兵重合（0.04 → round(..., 1) = 0.0），故服务侧
`round(..., 2)`、注册表 `history_precision` 显式写 2（默认亦为 2，
但本轮精度是关键口径，显式写出防后人误改为 1）、显示侧 `toFixed(2)`。
最慢字耗时 ≥ 0.5 秒用 1 位小数无此风险（见 ADR-389），故两列精度不同
是量纲区间不同，不是口径漂移；分片快照取未取整原值（`slice_precision`
为 None，与全部指标同款）。

哨兵：`fastest_char_time` 默认 0.0，0.0 即“未测得”（本场未打字），
显示侧以 "-" 兜底，与首字耗时列同款（见 ADR-395），与最慢字耗时列
0.0 可直显不同（见 ADR-389）。真人单字平均耗时最快约 0.04–0.1 秒，
2 位小数下 0.04 与哨兵 0.0 不重合；`_formatFastestCharTime` 对
`value <= 0` 一律返回 "-"，与 `_formatFirstCharTime` 同款（见
ADR-395）。

数值关系不回避：最快字耗时数值上不大于最慢字耗时（同一分布的最小值
不大于最大值），但两场最慢字耗时相同最快字耗时仍可不同（分布的下极值
与上极值无关）；最快字耗时与首字耗时无关（首字未必是最快字，最快字
也未必是首字）；列是落库原值直显，不是显示侧反推；且与最慢字耗时列
配对（单字耗时分布的两极，同速度 / 峰值速度配对，见 ADR-275）。

## 决策

- `SessionStat` 新增 `fastest_char_time: float = 0.0` 字段（实测状态，
  非派生属性；`__post_init__` 负值钳制为 0.0，与 first_char_time 同款；
  0.0 为“未测得”哨兵，见上“哨兵”）；`SessionCleared` 与
  `TotalCharsSet` 事件均将其归零（与 first_char_time 同款；SessionCleared
  亦清 `char_stats` 会话缓存，最快字锚点既已清，值须同步清，否则旧值配
  新会话）。
- 事件溯源计量（`typing_events.py` 新增 `FastestCharCaptured`
  事件，`time_seconds` 字段）：`TypingService.capture_slow_chars`
  同调用点随慢字条目一并捕获——先 `_record(SlowCharsCaptured(...))`，
  再 `get_fastest_char_time()` 取最小值并 `_record(FastestCharCaptured
  (time_seconds=...))`，`apply_event` 内落值进 `score_data.
  fastest_char_time`。捕获时序与慢字条目一致（须在 `flush_char_stats`
  之前调用，否则 `_dirty` 被清空后无法获取，见 `capture_slow_chars`
  文档）；`getattr` 守卫兼容只有 `get_slow_entries` 的旧测试桩（无
  `get_fastest_char_time` 时跳过捕获，不抛异常）。计量发生在事件流内，
  live 与回放走同一事件流，`verify_replay` 逐项比对覆盖
  `fastest_char_time`（`states_equal` 的 score_fields 补该字段），
  无需服务侧时钟草稿（与 ADR-395 的首字耗时同款事件流计量）。
- `TypingService.get_history_record` 回退路径：未走捕获时（
  `fastest_char_time == 0.0`）现算最快字耗时并回写进 score_data，
  镜像 slow_chars 回退写法（见 ADR-389），注册表取值与记录同源；
  已捕获场 `fastest_char_time` 非 0 不重算（只计一次）；`getattr`
  守卫兼容旧测试桩。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"fastestCharTime"`、`slice_key` 为 `"fastest_char_time"`、`label`
  为“最快字耗时”、`unit` 为 "秒"、`history_precision` 显式写 2（见上
  “精度”）、`value` 为 `ctx.stat.fastest_char_time`）；
  `build_history_record` 由此自动在 `firstCharTime` 之后产出该键，
  `build_slice_stats` 由此自动在 `first_char_time` 之后、
  `slowChars` 之前产出该键，键顺序与注册表走，不再单独维护。注册表至
  此 26 项指标全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"fastestCharTime": self._safe_float(record.get("fastestCharTime"))`
  （位置在 `firstCharTime` 之后，与注册表邻接一致；缺失 / 非法归
  0.0，负值不钳制、落库保留，显示侧兜底，与首字耗时列同款，见
  ADR-395）；趋势聚合、摘要、导出、快照、明细载体零改动。
- `ProfileRecentResults` 新增“最快字耗时”列：表头末位
  （`hFastestCharTime`，宽 70、右对齐，与首字耗时表头同款），行末单元
  格（首字耗时单元格之后），单场 fastestCharTime 原值数值 2 位小数、
  单位“秒”（`_formatFastestCharTime`：undefined / null / <= 0 直接返回
  "-"，`Number()` 后 NaN / <= 0 亦返回 "-"；网关 `_normalize_record`
  已把缺失 / 非法归 0.0，负值落库保留由显示侧兜底，0.0 显示 "-"（未测
  得哨兵，与首字耗时列同款，见 ADR-395，与最慢字耗时列 0.0 可直显不
  同）；`toFixed(2)`，见上“精度”）；不是耗时列——耗时是单场 time 总用
  时（本轮鉴别例锁定：两场耗时同为 60.0 秒，最快字耗时分别为 0.1 秒与
  0.3 秒）；不是最慢字耗时列；既有二十九列顺序、取值、行高、斑马纹、
  键准着色、右键复制、无记录占位均不动；Bridge / 快照 / 页面链路原样
  不动（`typingHistoryRecords` 仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的二十九列表头顺序
  断言只覆盖既有二十九列 id（子集仍有序），新增第三十列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 / 118 / 119 / 120 / 121 / 122 / 123 / 124 收口的表头注释
  精确列举断言（`test_header_comment_lists_twenty_nine_columns`）随第三十列
  同步演进为三十列列举（首字耗时列仍在慢字总耗时之后、最快字耗时之前，顺序不变），
  与 Phase 103–124 收口“四十五指标”演进同款做法；Phase 121 / 122 / 123
  收口的注册表末键三键断言（`[-1]` / `[-2]` / `[-3]`）随注册表末位
  演进为 fastestCharTime / firstCharTime / slowCharTotalTime，并同步
  修正“倒数第 N 键”措辞（slowCharCount 由倒数第三键变为倒数第四键，
  slowestCharTime 由倒数第四键变为倒数第五键）；Phase 100–124 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117/118/119/120/121/122/123/124 既定做法一致；新 part1
  文件按三十列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `fastestCharTime` / `fastest_char_time`（位置在注册表末位，与
  注册表顺序一致；夹具未走捕获路径，`fastest_char_time` 取默认 0.0）；Phase 83 标签
  集合（`EXPECTED_LABELS` 与 part1 标签列表）补“最快字耗时”，与 Phase 124-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；最快字耗时是单字耗时分布的下极值，
  与最慢字耗时（上极值）配对，慢字三维度、首字耗时与最快字耗时至此齐备；
  下一列候选待下轮立项时定夺——三十列已补齐全部落库的单场原值、三个比率、
  一个慢字极值、一个慢字广度、一个慢字总和、一个开局耗时与一个单字流畅
  极值，个人中心三展示面（趋势图四十五指标、统计卡片十二卡、最近成绩表
  三十列）至此全部收口；多设备水位同步与 52dazi 官方格式仍为后续候选，
  仍待用户决策。
