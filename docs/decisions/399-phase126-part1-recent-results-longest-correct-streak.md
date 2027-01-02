# ADR-399: Phase 126-part1——个人中心最近成绩表最长连对列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 / 118-part1 /
119-part1 / 120-part1 / 121-part1 / 122-part1 / 123-part1 / 124-part1 /
125-part1 补齐三十列（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 /
回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字
耗时 / 最快字耗时），注册表 26 项指标至此全部有 history_key 且全部进
表（见 Phase 125 收口遗留：三十列已补齐全部落库的单场原值、三个比率、
一个慢字极值、一个慢字广度、一个慢字总和、一个开局耗时与一个单字流畅
极值，再立列需另找单场原值来源，不再是注册表收口）。
新单场原值来源实地核对：最长连续正确字数——本场连续打对的字数的最大
值（字）。它不是既有三十列的派生：错字数只给总数不给位置分布，无法由
既有三十列反推（例如两场各打 100 字、速度同为 100.0 字/分、耗时同为
60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为
95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、退格同为 10
键、退格率同为 10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同为
3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为
3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 字/分、字准同为
95.0%、有效字数同为 75 字、键准同为 91.67%、最慢字耗时同为 1.2 秒、
慢字个数同为 2 个、慢字总耗时同为 2.3 秒、首字耗时同为 0.8 秒、最快字
耗时同为 0.1 秒，一场错字均匀分散（最长连对 19 字）、另一场错字集中在
开头 5 字（最长连对 95 字），最长连对分别为 19 字与 95 字——本例两场
错字总数相同，因最长连对计逐字正确性序列里的最长连续正确段，不是总数
的函数，见下“数值关系不回避”）。
数据源核对：逐字正确性在事件流内已有——`_apply_text_committed` 对每次
提交的每个字算 `is_error = text[i] != char`（见 `typing_events.py`），
并以 `wrong_char_prefix_sum` 按位置累计错字前缀和；最长连对是该事件流
的纯函数，无需新增事件类型、无需 CharStatsService 会话缓存（与最快字
耗时需 `get_fastest_char_time` 读会话缓存不同，见 ADR-397），live 与
回放走同一事件流，`verify_replay` 逐项比对覆盖该字段。
计量口径实地核对：按提交顺序，连续提交且与原文一致的字计入当前连续；
一个错字打断，当前连续清零；删除 / 替换操作后，当前连续按删除后的已
打文本末尾重算（从 `wrong_char_prefix_sum` 倒推末尾连续正确段）；历史
最大值不回退——已达成的最长纪录保留，与峰值速度“峰值不回退”同款语义
（峰值只取会话内最大值，删除不回退，见 `PeaksUpdated`）。实现分两路：
纯追加路径（`begin_pos == 提交前 char_count`，即本次提交的字全部落在
未提交位置，常规逐字输入）逐字增量更新；覆盖路径（本次提交改写了已提交
位置的正确性，如输入法联想提交覆盖）与替换 / 删除路径（`grow_length
<= 0`）按已打文本全量重算（`_recompute_correct_streak`：逐位读前缀和，
无条目的位置按打断计；取 `max(旧最长, 现算最大)` 保证不回退）。增量路
径的正确性：纯追加时新提交的字按位置升序访问，当前连续即已打文本末尾
的连续正确段，逐字更新与全量重算等价；覆盖路径若仍增量更新会漏掉被改
写位置对旧连续段的打断（旧最长可能已失效），故必须重算。
单场最长连对是单场稳定性的单场原值（字，见 `metrics.py` 注册表
`longestCorrectStreak`，取值 `ctx.stat.longest_correct_streak`，即
`SessionStat.longest_correct_streak`；与慢字个数列同款整数计数、单位
“字”，见 ADR-391）。
本轮：历史记录自本轮起落库 `longestCorrectStreak`——注册表末位新增
Metric（`history_key` 为 `"longestCorrectStreak"`、`slice_key` 为
`"longest_correct_streak"`、`label` 为“最长连对”、`unit` 为 "字"、
`history_precision` 为 None（计数原样输出，与慢字个数列同款，见
ADR-391）；分片快照同步新增该键，见 `slice_key`），网关
`_normalize_record` 以 `_safe_int` 归一（缺失 / 非法 / 负值钳制为 0，
与慢字个数列同款，见 ADR-391）；ProfileRecentResults 新增“最长连对”
列（表头末位、行末单元格），单场 longestCorrectStreak 原值整数计数、
单位“字”，与慢字个数列同款整数量纲（见 ADR-391）；0 是合法值（未打出
连续正确字的场记 0 是落库值本身），显示侧直接显示 0，不设“-”哨兵，
与错字 / 回改 / 退格等计数列同款（见 ADR-363）；不是错字列——错字是单
场错误字总数，最长连对是连续打对的最大段长；不是正确字列——正确字是单
场正确字总数，最长连对是其中最长的一段；不是字准列——字准是正确字占
比，最长连对是位置分布。
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
本轮无趋势均值交叉核对——最长连对不进趋势聚合。

数值关系不回避：最长连对数值上不大于正确字数（最长连续正确段不大于
正确字总数），但两场正确字数相同最长连对仍可不同（位置分布与总数无
关）；最长连对与最慢字耗时无关（慢字是耗时分布，连对是正确性分布）；
最长连对与首字耗时无关（首字耗时计开局等待，连对计全场正确段）；列是
落库原值直显，不是显示侧反推；且与错字列配对（总数与分布，同速度 /
峰值速度配对，见 ADR-275）。

## 决策

- `SessionStat` 新增 `longest_correct_streak: int = 0` 字段（实测状态，
  非派生属性；`__post_init__` 负值钳制为 0，与 first_char_time /
  fastest_char_time 同款；0 为合法值（未打出连续正确字，或未打字），
  不是哨兵，见上“背景”）；`SessionCleared` 与 `TotalCharsSet` 事件均
  将其归零（与 first_char_time / fastest_char_time 同款；SessionCleared
  亦清 `char_stats` 会话缓存与 `wrong_char_prefix_sum`，最长连对锚点既
  已清，值须同步清，否则旧值配新会话）。
- 事件溯源计量（`typing_events.py`，无新增事件类型）：`_apply_text_committed`
  内折叠——纯追加路径逐字增量更新当前连续与历史最大值（正确字延续、错
  字打断清零），覆盖 / 替换 / 删除路径调 `_recompute_correct_streak`
  按已打文本全量重算（逐位读 `wrong_char_prefix_sum`，无条目位置按打
  断计，历史最大值取 `max(旧最长, 现算最大)` 不回退）；`TypingState`
  新增 `current_correct_streak: int = 0` 暂存当前连续（计算中间态，不直
  接落库；`SessionCleared` 与 `TotalCharsSet` 均归零；`states_equal`
  的 state_fields 补该字段，score_fields 补 `longest_correct_streak`），
  计量发生在事件流内，live 与回放走同一事件流，`verify_replay` 逐项比
  对覆盖 `longest_correct_streak`（`states_equal` 的 score_fields 补该
  字段），无需服务侧时钟草稿、无需 `get_history_record` 回退路径（与
  ADR-397 的最快字耗时需回退路径不同——最长连对的数据已在事件流内，
  未走捕获即无此值，不存在“未捕获需现算”的第二来源）。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"longestCorrectStreak"`、`slice_key` 为 `"longest_correct_streak"`、
  `label` 为“最长连对”、`unit` 为 "字"、`history_precision` 为 None（计
  数原样输出，与慢字个数列同款，见 ADR-391）、`value` 为
  `ctx.stat.longest_correct_streak`）；`build_history_record` 由此自动
  在 `fastestCharTime` 之后产出该键，`build_slice_stats` 由此自动在
  `fastest_char_time` 之后、`slowChars` 之前产出该键，键顺序与注册表走，
  不再单独维护。注册表至此 27 项指标全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"longestCorrectStreak": self._safe_int(record.get("longestCorrectStreak"))`
  （位置在 `fastestCharTime` 之后，与注册表邻接一致；缺失 / 非法 / 负值
  钳制为 0，与慢字个数列同款，见 ADR-391）；趋势聚合、摘要、导出、快照、
  明细载体零改动。
- `ProfileRecentResults` 新增“最长连对”列：表头末位
  （`hLongestCorrectStreak`，宽 70、右对齐，与慢字个数表头同款），行末单元
  格（最快字耗时单元格之后），单场 longestCorrectStreak 原值整数计数、
  单位“字”（`_formatLongestCorrectStreak`：undefined / null / < 0 直接返
  回 "-"，`Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record`
  已把缺失 / 非法 / 负值钳制为 0，负值不落库；`Math.trunc` + "字"，0 可
  直显（未打出连续正确字的场记 0 是落库值本身，与速度同款，见 ADR-259）；
  不是错字列——错字是单场错误字总数（本轮鉴别例锁定：两场错字同为 5 个，
  最长连对分别为 19 字与 95 字）；不是正确字列；不是字准列；既有三十列顺
  序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；Bridge /
  快照 / 页面链路原样不动（`typingHistoryRecords` 仍走页面下发的快照，组
  件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的三十列表头顺序
  断言只覆盖既有三十列 id（子集仍有序），新增第三十一列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 / 118 / 119 / 120 / 121 / 122 / 123 / 124 / 125 收口的表头注释
  精确列举断言（`test_header_comment_lists_thirty_columns`）随第三十一列
  同步演进为三十一列列举（最快字耗时列仍在首字耗时之后、最长连对之前，顺序不变），
  与 Phase 103–125 收口“四十五指标”演进同款做法；Phase 121 / 122 / 123 /
  124 收口的注册表末键三键断言（`[-1]` / `[-2]` / `[-3]`）随注册表末位
  演进为 longestCorrectStreak / fastestCharTime / firstCharTime，并同步
  修正“倒数第 N 键”措辞（slowCharTotalTime 由倒数第三键变为倒数第四键，
  slowCharCount 由倒数第四键变为倒数第五键，slowestCharTime 由倒数第五键
  变为倒数第六键）；Phase 100–125 收口的“最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117/118/119/120/121/122/123/124/125 既定做法一致；新 part1
  文件按三十一列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `longestCorrectStreak` / `longest_correct_streak`（位置在注册表末位，与
  注册表顺序一致；夹具未走提交路径，`longest_correct_streak` 取默认 0）；
  Phase 83 标签集合（`EXPECTED_LABELS` 与 part1 标签列表）补“最长连对”，与 Phase 125-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；最长连对是单场正确性分布的稳定性
  原值，与错字总数配对（总数与分布），慢字三维度、首字耗时、最快字耗时
  与最长连对至此齐备；下一列候选待下轮立项时定夺——三十一列已补齐全部落
  库的单场原值、三个比率、一个慢字极值、一个慢字广度、一个慢字总和、一
  个开局耗时、一个单字流畅极值与一个正确性分布极值，个人中心三展示面
  （趋势图四十五指标、统计卡片十二卡、最近成绩表三十一列）至此全部收口；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
