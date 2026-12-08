# ADR-391: Phase 122-part1——个人中心最近成绩表慢字个数列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 / 118-part1 /
119-part1 / 120-part1 / 121-part1 补齐二十六列（日期 / 段 / 速度 / 键准 /
字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 /
打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时），注册表 22 项
指标至此全部有 history_key 且全部进表（见 Phase 121 收口遗留：二十六列
已补齐全部落库的单场原值、三个比率与一个慢字极值，下一列候选待下轮立项
时定夺——再立列需另找单场原值来源，不再是注册表收口）。
新单场原值来源实地核对：单场慢字条目 `slowChars` 的条目数。`slowChars`
每场已落库（`build_history_record` 插在 peakCodeLength 之后、网关
`_normalize_record` 归一为 list、分片快照末位亦有 slowChars），但其条目
数从未落库为单值：要比较两场“本场有多少字打得慢”仍需逐行数 slowChars
条目心算（例如两场各打 100 字、速度同为 100.0 字/分、耗时同为 60.0 秒、
错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为 95.0%、击键总
数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为 10 键、退格率同为
10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同为 3.0%、峰值击键同为
6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为 3.00 键/字、击键同为
5.0 键/秒、有效速度同为 95.0 字/分、字准同为 95.0%、有效字数同为 75 字、
键准同为 91.67%、最慢字耗时同为 1.2 秒，一场慢字 1 条、一场慢字 8 条，
慢字个数分别为 1 个与 8 个——本例两场最慢字耗时相同，因最慢字耗时只计
最大单字耗时、与条目数无关，见下“数值关系不回避”）。
慢字条目语义：`CharStatsService.get_slow_entries` 产出（单字平均耗时
≥ 500ms 才算慢字，按耗时降序、至多 10 条，秒数 1 位小数；连续慢字成词
时合并为词条，计 1 条，见 test_slow_entries.py），故慢字个数是慢字条目
数（上限 10），不是全场慢字总字数——条目合并与 10 条上限是既有口径，
本轮不改，只如实落库。单场慢字个数是慢字广度的单场原值（个，见
`metrics.py` 注册表 `slowCharCount`，取值 `ctx.stat.slow_char_count`，
即 `SessionStat.slow_char_count`；与标顶列同款整数量纲，见 ADR-367）。
本轮：历史记录自本轮起落库 `slowCharCount`——注册表末位新增 Metric
（`history_key` 为 `"slowCharCount"`、`slice_key` 为
`"slow_char_count"`、`label` 为“慢字个数”、`unit` 为 "个"、
`history_precision` 为 None（计数类原样输出，与回改 / 退格 / 标顶计数
同款）；分片快照同步新增该键，见 `slice_key`），网关
`_normalize_record` 以 `_safe_int` 归一（缺失 / 非法 / 负值钳制为 0，
与退格次数列同款，见 ADR-363）；ProfileRecentResults 新增“慢字个数”
列（表头末位、行末单元格），单场 slowCharCount 原值整数计数、单位
“个”，与标顶列同款整数量纲（见 ADR-367）；缺失 / 非法 / 负值显示侧
以 "-" 兜底（0 可直显：无慢字的场记 0 是落库值本身，与速度同款，见
ADR-259）；不是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字
平均耗时（秒，见 ADR-389），慢字个数是其条目数；不是 slowChars 明细
——slowChars 是单场最慢 10 字明细（字，秒），慢字个数是其条目数单值。
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
旧记录虽有 slowChars 可派生，但趋势侧是否读 slowChars 派生另议，不在
本轮；本轮无趋势均值交叉核对——慢字个数不进趋势聚合。

数值关系不回避：慢字个数数值上等于 slowChars 的条目数，最慢字耗时数
值上等于 slowChars 各条秒数的最大值——本轮鉴别例的两场最慢字耗时同
为 1.2 秒，慢字个数（1 个与 8 个）不同；但列是落库原值直显，不是显示
侧反推；且与 slowChars 明细配对（单值 vs 明细，同速度 / 峰值速度配对，
见 ADR-275）。

## 决策

- `SessionStat` 新增 `slow_char_count` 属性（`len(self.slow_chars)`；
  无慢字场记 0——无慢字则无条目，与 accuracy 空字场记 100.0 不同是
  定义不同；个数上限为 10（慢字条目至多 10 条，连续慢字成词合并计 1
  条），见 ADR-391）；与 `effectiveSpeed` 同款——派生值先落 SessionStat
  属性、注册表再取值（见 ADR-377）。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"slowCharCount"`、`slice_key` 为 `"slow_char_count"`、`label`
  为“慢字个数”、`unit` 为 "个"、`history_precision` 为 None（计数类
  原样输出，与回改 / 退格 / 标顶计数同款）、`value` 为
  `ctx.stat.slow_char_count`）；`build_history_record` 由此自动在
  `slowestCharTime` 之后产出该键，`build_slice_stats` 由此自动在
  `slowest_char_time` 之后、`slowChars` 之前产出该键，键顺序与注册表
  走，不再单独维护。注册表至此 23 项指标全部有 history_key，无一为
  None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"slowCharCount": self._safe_int(record.get("slowCharCount"))`
  （位置在 `slowestCharTime` 之后，与注册表邻接一致；缺失 / 非法 /
  负值钳制为 0，与退格次数列同款，见 ADR-363）；趋势聚合、摘要、导出、
  快照、明细载体零改动。
- `TypingService.get_history_record`：无改动。Phase 121 已在
  `get_history_record` 回写慢字条目进 score_data（见 ADR-389），注册
  表取值（`ctx.stat.slow_char_count`）与记录 slowChars 读同一份慢字
  条目，无需再改。
- `ProfileRecentResults` 新增“慢字个数”列：表头末位
  （`hSlowCharCount`，宽 70、右对齐，与标顶表头同款——标顶表头亦
  为宽 70、右对齐），行末单元格（最慢字耗时单元格之后），单场
  slowCharCount 原值整数计数、单位“个”
  （`_formatSlowCharCount`：undefined / null / < 0 直接返回 "-"，
  `Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record` 已把
  缺失 / 非法 / 负值钳制为 0，显示侧兜底只防快照外注入的脏记录，见
  Phase 58 收口；`Math.trunc` 取整，与标顶列同款，见 ADR-367）；0 可
  直显（无慢字的场记 0 是落库值本身，与速度同款，见 ADR-259）；不是
  最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字平均耗时（本轮
  鉴别例锁定：两场最慢字耗时同为 1.2 秒，慢字个数分别为 1 个与 8 个）；
  不是 slowChars 明细；既有二十六列顺序、取值、行高、斑马纹、键准着
  色、右键复制、无记录占位均不动；Bridge / 快照 / 页面链路原样不动
  （`typingHistoryRecords` 仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的二十六列表头顺序
  断言只覆盖既有二十六列 id（子集仍有序），新增第二十七列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 / 118 / 119 / 120 / 121 收口的表头注释
  精确列举断言（`test_header_comment_lists_twenty_six_columns`）随第二十七列
  同步演进为二十七列列举（最慢字耗时列仍在标顶率之后、慢字个数之前，顺序不变），
  与 Phase 103–121 收口“四十五指标”演进同款做法；Phase 100–121 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117/118/119/120/121 既定做法一致；新 part1
  文件按二十七列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `slowCharCount` / `slow_char_count`（位置在注册表末位，与
  注册表顺序一致）；Phase 83 标签集合（`EXPECTED_LABELS` 与 part1 标签
  列表）补“慢字个数”，与 Phase 121-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；慢字总耗时不立——慢字总耗时是
  slowChars 各条秒数之和，与最慢字耗时同源同量纲（秒），本轮先立更能
  区分“卡得广还是卡得深”的条目数，慢字总耗时留作后续候选；下一列候
  选待下轮立项时定夺——二十七列已补齐全部落库的单场原值、三个比率、
  一个慢字极值与一个慢字广度，个人中心三展示面（趋势图四十五指标、
  统计卡片十二卡、最近成绩表二十七列）至此全部收口；多设备水位同步
  与 52dazi 官方格式仍为后续候选，仍待用户决策。
