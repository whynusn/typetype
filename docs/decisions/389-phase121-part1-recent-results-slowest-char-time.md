# ADR-389: Phase 121-part1——个人中心最近成绩表最慢字耗时列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 / 118-part1 /
119-part1 / 120-part1 补齐二十五列（日期 / 段 / 速度 / 键准 / 字数 /
耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 /
打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率 / 标顶率），注册表 21 项指标至此全部
有 history_key 且全部进表（见 Phase 120 收口遗留：二十五列已补齐全部
落库的单场原值与三个比率，下一列候选待下轮立项时定夺——再立列需另找
单场原值来源，不再是注册表收口）。
新单场原值来源实地核对：单场慢字条目 `slowChars` 的最大秒数。`slowChars`
每场已落库（`build_history_record` 插在 peakCodeLength 之后、网关
`_normalize_record` 归一为 list、分片快照末位亦有 slowChars），但其
最大值从未落库为单值：要比较两场“本场最卡的一字拖了多久”仍需逐行翻
slowChars 取最大值心算（例如两场各打 100 字、速度同为 100.0 字/分、
耗时同为 60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率
同为 95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为
10 键、退格率同为 10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同为
3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为
3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 字/分、字准同为
95.0%、有效字数同为 75 字、键准同为 91.67%，一场最慢字 1.2 秒、一场
最慢字 3.5 秒，最慢字耗时分别为 1.2 秒与 3.5 秒——本例两场耗时与峰值
速度相同，因耗时计单场总用时、峰值速度计单场内峰值速度，均与单字卡顿
无关，见下“数值关系不回避”）。
慢字条目语义：`CharStatsService.get_slow_entries` 产出（单字平均耗时
≥ 500ms 才算慢字，按耗时降序、至多 10 条，秒数 1 位小数；连续慢字成词
时合并为词条，秒数为组内单字耗时之和，见 test_slow_entries.py），故
最大值仍是本场最卡的单字 / 词组耗时。单场最慢字耗时是单字卡顿极值的
单场原值（秒，见 `metrics.py` 注册表 `slowestCharTime`，取值
`ctx.stat.slowest_char_time`，即 `SessionStat.slowest_char_time`；与
耗时列同款秒量纲、不同口径，见 ADR-259）。本轮：历史记录自本轮起落库
`slowestCharTime`——注册表末位新增 Metric（`history_key` 为
`"slowestCharTime"`、`slice_key` 为 `"slowest_char_time"`、`label`
为“最慢字耗时”、`unit` 为 "秒"；分片快照同步新增该键，见 `slice_key`），
网关 `_normalize_record` 以 `_safe_float` 归一（缺失 / 非法归一为 0.0，
负值不钳制、落库保留，显示侧以 "-" 兜底，与字准列同款，见 ADR-379）；
ProfileRecentResults 新增“最慢字耗时”列（表头末位、行末单元格），单场
slowestCharTime 原值数值 1 位小数、单位“秒”，与耗时列同款秒量纲
（见 ADR-259）；缺失 / 非法 / 负值显示侧以 "-" 兜底（0.0 可直显：
无慢字的场记 0.0 是落库值本身，与速度同款，见 ADR-259）；不是耗时列
——耗时是单场 time 总用时（见 ADR-259），最慢字耗时是单场慢字条目中的
最大单字平均耗时；不是峰值速度列——峰值速度是单场内峰值速度（字/分，
见 ADR-275），最慢字耗时计单字卡顿极值（秒）；不是 slowChars 明细——
slowChars 是单场最慢 10 字明细（字，秒），最慢字耗时是其最大秒数单值。
趋势图不加指标：旧记录无此键、归一为 0.0，若读落库值会把旧场计 0
拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见
ADR-353）；旧记录虽有 slowChars 可派生，但趋势侧是否读 slowChars
派生另议，不在本轮；本轮无趋势均值交叉核对——最慢字耗时不进趋势聚合。

数值关系不回避：最慢字耗时数值上等于 slowChars 各条秒数的最大值，
耗时数值上与慢字无关（time 只计单场总用时）、峰值速度数值上与单字耗时
无关（peakSpeed 只计单场内峰值速度）——本轮鉴别例的两场耗时同为
60.0 秒、峰值速度同为 70.0 字/分，最慢字耗时（1.2 秒与 3.5 秒）不同；
但列是落库原值直显，不是显示侧反推；且与 slowChars 明细配对（单值 vs
明细，同速度 / 峰值速度配对，见 ADR-275）。

## 决策

- `SessionStat` 新增 `slowest_char_time` 属性（`max(slow_chars 各条秒数)`；
  无慢字场记 0.0——无慢字则无最大值，与 accuracy 空字场记 100.0 不同是
  定义不同；慢字条目秒数 1 位小数，最慢字耗时不钳制上限，见 ADR-389）；
  与 `effectiveSpeed` 同款——派生值先落 SessionStat 属性、注册表再取值
  （见 ADR-377）。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"slowestCharTime"`、`slice_key` 为 `"slowest_char_time"`、`label`
  为“最慢字耗时”、`unit` 为 "秒"、`value` 为
  `ctx.stat.slowest_char_time`；`history_precision` 取派生默认 2 位小数
  落库，显示 1 位小数，与字准 / 键准 / 有效速度同款）；
  `build_history_record` 由此自动在 `biaoDingRate` 之后产出该键，
  `build_slice_stats` 由此自动在 `biao_ding_rate` 之后、`slowChars`
  之前产出该键，键顺序与注册表走，不再单独维护。注册表至此 22 项指标
  全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"slowestCharTime": self._safe_float(record.get("slowestCharTime"))`
  （位置在 `biaoDingRate` 之后，与注册表邻接一致；缺失 / 非法归一为
  0.0，负值不钳制、落库保留，显示侧兜底，与字准列同款，见 ADR-379）；
  趋势聚合、摘要、导出、快照、明细载体零改动。
- `TypingService.get_history_record`：回写慢字条目进 score_data
  （`self._state.score_data.slow_chars = slow_chars`，位置在
  `build_history_record` 之前）。原因：正常流
  `TypingAdapter._check_typing_complete` 先调 `capture_slow_chars`
  再调 `get_history_record`，score_data.slow_chars 已有值；但未走捕获
  的回退路径（`get_history_record` 内现算 slow_chars）此前只把条目传给
  `build_history_record` 作 slowChars 参数，不回写状态——注册表取值
  `ctx.stat.slowest_char_time` 读 score_data.slow_chars，会与记录
  slowChars 读到不同份数据（回退路径下 slowestCharTime 恒 0.0 而
  slowChars 非空）。一行业务状态同步，不改捕获时序、不改 flush 顺序、
  不改事件流。
- `ProfileRecentResults` 新增“最慢字耗时”列：表头末位
  （`hSlowestCharTime`，宽 70、右对齐，与字准表头同款——字准表头亦
  为宽 70、右对齐），行末单元格（标顶率单元格之后），单场
  slowestCharTime 原值数值 1 位小数、单位“秒”
  （`_formatSlowestCharTime`：undefined / null / < 0 直接返回 "-"，
  `Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record` 已把缺失 /
  非法归一为 0.0，负值落库保留由显示侧兜底，0.0 可直显（无慢字的场记
  0.0 是落库值本身，与速度同款，见 ADR-259）；无慢字场落库 0.0 直显
  "0.0秒"，与字准列的空字场 100.0% 不同是定义不同——最慢字耗时是“最卡
  单字耗时”，无慢字则无卡顿）；不是耗时列——耗时是单场 time 总用时
  （本轮鉴别例锁定：两场耗时同为 60.0 秒，最慢字耗时分别为 1.2 秒与
  3.5 秒）；不是峰值速度列——峰值速度是单场内峰值速度（字/分）；既有
  二十五列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均
  不动；Bridge / 快照 / 页面链路原样不动（`typingHistoryRecords` 仍走
  页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的二十五列表头顺序
  断言只覆盖既有二十五列 id（子集仍有序），新增第二十六列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 / 118 / 119 / 120 收口的表头注释
  精确列举断言（`test_header_comment_lists_twenty_five_columns`）随第二十六列
  同步演进为二十六列列举（标顶率列仍在退格率之后、最慢字耗时之前，顺序不变），
  与 Phase 103–120 收口“四十五指标”演进同款做法；Phase 100–120 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117/118/119/120 既定做法一致；新 part1
  文件按二十六列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `slowestCharTime` / `slowest_char_time`（位置在注册表末位，与
  注册表顺序一致）；Phase 83 标签集合（`EXPECTED_LABELS` 与 part1 标签
  列表）补“最慢字耗时”，与 Phase 120-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；错字率不立——错字率恒等于 100 −
  字准（accuracy 列已于 Phase 116 落地），是已立列的线性变换，与
  ADR-377 暂缓字准列的理由同款（字准后因空字场与脏数据口径差异才于
  Phase 116 立列，错字率无此种口径差异）；下一列候选待下轮立项时定夺——
  二十六列已补齐全部落库的单场原值、三个比率与一个慢字极值，个人中心
  三展示面（趋势图四十五指标、统计卡片十二卡、最近成绩表二十六列）至此
  全部收口；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
