# ADR-407: Phase 130-part1——个人中心最近成绩表平均连错列

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 / 118-part1 /
119-part1 / 120-part1 / 121-part1 / 122-part1 / 123-part1 / 124-part1 /
125-part1 / 126-part1 / 128-part1 / 129-part1 补齐三十三列（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 /
峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 /
回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字
耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对），注册表 30 项指标至此全部有 history_key 且全部进
表（见 Phase 129 收口：三十三列已补齐全部落库的单场原值、三个比率、
一个慢字极值、一个慢字广度、一个慢字总和、一个开局耗时、一个单字流畅
极值、一对正确性分布极值与一个正确性分布均值，再立列需另找单场原值
来源，不再是注册表收口）。
新单场原值来源实地核对：平均连续错误字数——本场已打文本中各段连续
错误字（maximal wrong runs）的长度均值（字，1 位小数）。它不是既有
三十三列的派生：错字数只给总数不给位置分布，最长连错只给最大段长，
平均连对只给正确段分布，均值无法由既有三十三列反推（例如两场各打 100 字、速度同为 100.0 字/分、耗时同为 60.0 秒、错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率
同为 95.0%、击键总数同为 300、回改同为 5 次、回改率同为 5.0%、退格同
为 10 键、退格率同为 10.0%、打词率同为 40.0%、标顶同为 3 次、标顶率同
为 3.0%、峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均码长同
为 3.00 键/字、击键同为 5.0 键/秒、有效速度同为 95.0 字/分、字准同为
95.0%、有效字数同为 75 字、键准同为 91.67%、最慢字耗时同为 1.2 秒、
慢字个数同为 2 个、慢字总耗时同为 2.3 秒、首字耗时同为 0.8 秒、最快字
耗时同为 0.1 秒、最长连对同为 38 字、最长连错同为 2 字、平均连对同为
23.8 字，一场连错段为 2、2、1（平均连错 1.7 字）、另一场连错段为
2、1、1、1（平均连错 1.2 字），平均连错分别为 1.7 字与 1.2 字——本例两
场错字总数相同、最长连对相同、最长连错相同、平均连对相同，因平均连
错计逐字正确性序列里各错误段长度的均值，不是总数或最大值的函数，见下“数值关系不回避”）。
数据源核对：逐字正确性在事件流内已有——`_apply_text_committed` 对每次
提交的每个字算 `is_error = text[i] != char`（见 `typing_events.py`），
并以 `wrong_char_prefix_sum` 按位置累计错字前缀和；平均连错是该事件流
的纯函数，无需新增事件类型、无需 CharStatsService 会话缓存（与最快字
耗时需 `get_fastest_char_time` 读会话缓存不同，见 ADR-397），live 与
回放走同一事件流，`verify_replay` 逐项比对覆盖该字段。
计量口径实地核对：按提交顺序，连续提交且与原文不一致的字成段，一个正确
字打断、段闭合；删除 / 替换操作后，各错误段按删除后的已打文本全量重算
（从 `wrong_char_prefix_sum` 逐位倒推错误段）；平均连错无“历史最大值
不回退”语义——它是当前已打文本的函数，删除 / 覆盖后按新文本重算，与
最长连错的峰值语义不同（峰值只取会话内最大值，删除不回退，
见 `PeaksUpdated`）；例如 5 字全对后连错 2 字再删 2 字回到 5 字全对，平均连错由
2.0 变为 0.0，而最长连错仍为 2。实现分两路：纯追加路径（`begin_pos
== 提交前 char_count`，即本次提交的字全部落在未提交位置，常规逐字输入）
逐字增量维护已闭合段累计（正确字闭合当前错误段、计入累计，错字延续
当前连续），提交结束时同步一次；覆盖路径（本次提交改写了已提交位置的
正确性，如输入法联想提交覆盖）与替换 / 删除路径（`grow_length <= 0`）
按已打文本全量重算（`_recompute_correct_streak`：逐位读前缀和，无条目
的位置按打断计，同时重算已闭合段累计，末尾同步平均连错）。增量路径的
正确性：纯追加时新提交的字按位置升序访问，当前连续即已打文本末尾的
连续错误段，逐字闭合与全量重算等价；覆盖路径若仍增量更新会漏掉被改写
位置对旧连续段的打断（旧段划分可能已失效），故必须重算。
单场平均连错是单场稳定性的单场原值（字，1 位小数，见 `metrics.py`
注册表 `avgWrongStreak`，取值 `ctx.stat.avg_wrong_streak`，即
`SessionStat.avg_wrong_streak`；与速度列同款 1 位小数显示，见 ADR-259）。
本轮：历史记录自本轮起落库 `avgWrongStreak`——注册表末位新增
Metric（`history_key` 为 `"avgWrongStreak"`、`slice_key` 为
`"avg_wrong_streak"`、`label` 为“平均连错”、`unit` 为 "字"、
`history_precision` 为 1（数值 1 位小数，与速度列同款，见 ADR-259；
值已在事件流同步时 `round(..., 1)`，落库即 1 位小数）；分片快照同步
新增该键，见 `slice_key`），网关 `_normalize_record` 以 `_safe_float`
归一（缺失 / 非法归 0.0，负值落库保留、显示侧兜底，与首字耗时列同款，
见 ADR-395）；ProfileRecentResults 新增“平均连错”列（表头末位、行末
单元格），单场 avgWrongStreak 原值数值 1 位小数、单位“字”（与速度
列同款 1 位小数显示，见 ADR-259）；0.0 是合法值（无错误字场记 0.0 是
落库值本身），显示侧直接显示 0.0，不设“-”哨兵，与错字 / 回改 / 退格
等计数列同款（见 ADR-363）；不是最长连错列——最长连错是连续打错的最大
段长，平均连错是各错误段长度的均值；不是字准列——字准是正确字占比，
平均连错是位置分布的均值；不是错字列——错字是单场错误字总数，平均连
错是错误段长度的均值；不是平均连对列——平均连对是各正确段长度的均值，
平均连错是各错误段长度的均值。
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
本轮无趋势均值交叉核对——平均连错不进趋势聚合。

数值关系不回避：平均连错数值上不大于最长连错（均值不大于最大值），
但两场最长连错相同平均连错仍可不同（段长分布与最大值无关）；平均连
错与错字数无关（错字数只给总数，段划分由错字位置决定）；平均连错与
最慢字耗时无关（慢字是耗时分布，平均连错是正确性分布）；平均连错与
字准无关（字准是正确字占比，平均连错是错误段长度的均值；两场字准相
同、平均连错仍可不同，见上鉴别例）；平均连错与平均连对无关（平均连
对是正确段长度的均值，平均连错是错误段长度的均值；两场平均连对相同、
平均连错仍可不同，见上鉴别例——A 场错误段在文首之外、B 场错误段含
文首段，正确段数同为 4 而错误段数分别为 3 与 4）；列是落库原值直显，不是显示侧反
推；且与最长连错列配对（最大值与均值，同速度 / 峰值速度配对，见
ADR-275），与错字列配对（总数与分布，同速度 / 峰值速度配对，见
ADR-275），与平均连对列配对（正向均值与反向均值）。

## 决策

- `SessionStat` 新增 `avg_wrong_streak: float = 0.0` 字段（实测状态，
  非派生属性；`__post_init__` 负值钳制为 0.0，与 first_char_time /
  fastest_char_time 同款，`max()` 写法，见 ADR-403；0.0 为合法值（无错
  误字场：全对或未打字），不是哨兵，见上“背景”）；`SessionCleared`
  与 `TotalCharsSet` 事件均将其归零（与 first_char_time /
  fastest_char_time 同款；SessionCleared 亦清 `char_stats` 会话缓存与
  `wrong_char_prefix_sum`，平均连错锚点既已清，值须同步清，否则旧值配
  新会话）。
- 事件溯源计量（`typing_events.py`，无新增事件类型）：`_apply_text_committed`
  内折叠——纯追加路径逐字增量维护已闭合段累计（正确字闭合当前错误段、计
  入累计，错字延续当前连续），提交结束时 `_sync_avg_wrong_streak`
  同步一次；覆盖 / 替换 / 删除路径调 `_recompute_correct_streak` 按已
  打文本全量重算（逐位读 `wrong_char_prefix_sum`，无条目位置按打断计，
  同时重算已闭合段累计，末尾同步平均连错）；`TypingState` 新增
  `closed_wrong_streak_chars: int = 0` 与 `closed_wrong_streak_runs:
  int = 0` 暂存已闭合错误段的累计字数与段数（计算中间态，不直接落库；
  `SessionCleared` 与 `TotalCharsSet` 均归零；`states_equal` 的
  state_fields 补这两个字段，score_fields 补 `avg_wrong_streak`），
  计量发生在事件流内，live 与回放走同一事件流，`verify_replay` 逐项比
  对覆盖 `avg_wrong_streak`（`states_equal` 的 score_fields 补该字
  段），无需服务侧时钟草稿、无需 `get_history_record` 回退路径（与
  ADR-397 的最快字耗时需回退路径不同——平均连错的数据已在事件流内，
  未走捕获即无此值，不存在“未捕获需现算”的第二来源）。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"avgWrongStreak"`、`slice_key` 为 `"avg_wrong_streak"`、
  `label` 为“平均连错”、`unit` 为 "字"、`history_precision` 为 1（数
  值 1 位小数，与速度列同款，见 ADR-259；值已在事件流同步时
  `round(..., 1)`，落库即 1 位小数）、`value` 为
  `ctx.stat.avg_wrong_streak`）；`build_history_record` 由此自动
  在 `avgCorrectStreak` 之后产出该键，`build_slice_stats` 由此自动在
  `avg_correct_streak` 之后、`slowChars` 之前产出该键，键顺序与注册表走，
  不再单独维护。注册表至此 31 项指标全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"avgWrongStreak": self._safe_float(record.get("avgWrongStreak"))`
  （位置在 `avgCorrectStreak` 之后，与注册表邻接一致；缺失 / 非法
  归 0.0，负值落库保留、显示侧兜底，与首字耗时列同款，见 ADR-395）；
  趋势聚合、摘要、导出、快照、明细载体零改动。
- `ProfileRecentResults` 新增“平均连错”列：表头末位
  （`hAvgWrongStreak`，宽 70、右对齐，与平均连对表头同款），行末单元
  格（平均连对单元格之后），单场 avgWrongStreak 原值数值 1 位小数、
  单位“字”（`_formatAvgWrongStreak`：undefined / null / < 0 直接返
  回 "-"，`Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record`
  已把缺失 / 非法归 0.0，负值落库保留、显示侧兜底；`toFixed(1)` + "字"，
  0.0 可直显（无错误字场记 0.0 是落库值本身，与速度同款，见 ADR-259）；
  不是最长连错列——最长连错是连续打错的最大段长，平均连错是各错误段长
  度的均值（本轮鉴别例锁定：两场错字同为 5 个、最长连对同为 38 字、最长
  连错同为 2 字、平均连对同为 23.8 字，平均连错分别为 1.7 字与 1.2 字）；不是字准列；不是错
  字列；不是平均连对列；既有三十三列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录
  占位均不动；Bridge / 快照 / 页面链路原样不动（`typingHistoryRecords` 仍走
  页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的三十三列表头顺序
  断言只覆盖既有三十三列 id（子集仍有序），新增第三十四列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 / 118 / 119 / 120 / 121 / 122 / 123 / 124 / 125 / 126 / 128 / 129 收口的表头注释
  精确列举断言（`test_header_comment_lists_thirty_three_columns`）随第三十四列
  同步演进为三十四列列举（平均连对列仍在最长连错列之后、平均连错之前，顺序不变），
  与 Phase 103–129 收口“四十六指标”演进同款做法；Phase 121 / 122 / 123 /
  124 / 125 / 126 / 127 / 128 / 129 收口的注册表末键断言（`[-1]` / `[-2]` / `[-3]` / `[-4]` / `[-5]` / `[-6]` / `[-7]` / `[-8]`）随注册表末位
  演进为 avgWrongStreak / avgCorrectStreak / longestWrongStreak / longestCorrectStreak / fastestCharTime /
  firstCharTime / slowCharTotalTime / slowCharCount / slowestCharTime，并同步修正“倒数第 N 键”措辞（slowestCharTime 由倒数第八键变为倒数第九键，
  slowCharCount 由倒数第七键变为倒数第八键，slowCharTotalTime 由倒数第六键变为倒数第七键，
  firstCharTime 由倒数第五键变为倒数第六键，fastestCharTime 由倒数第四键变为倒数第五键，
  longestCorrectStreak 由倒数第三键变为倒数第四键，longestWrongStreak 由倒数第二键变为倒数第三键，
  avgCorrectStreak 由末键变为倒数第二键）；Phase 100–129 收口的“最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117/118/119/120/121/122/123/124/125/126/127/128/129 既定做法一致；新 part1
  文件按三十四列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `avgWrongStreak` / `avg_wrong_streak`（位置在注册表末位，与
  注册表顺序一致；夹具未走提交路径，`avg_wrong_streak` 取默认 0.0）；
  Phase 83 标签集合（`EXPECTED_LABELS` 与 part1 标签列表）补“平均连错”，与 Phase 129-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；平均连错是单场正确性分布的反向均值原
  值，与最长连错配对（最大值与均值），与错字总数配对（总数与分布），与平均连对配对（正向均值与反向均值），慢
  字三维度、首字耗时、最快字耗时、最长连对、最长连错、平均连对与平均连错至此齐备；
  下一列候选待下轮立项时定夺——三十四列已补齐全部落库的单场原值、三个
  比率、一个慢字极值、一个慢字广度、一个慢字总和、一个开局耗时、一个单
  字流畅极值、一对正确性分布极值与一对正确性分布均值，个人中心三展示面
  （趋势图四十六指标、统计卡片十二卡、最近成绩表三十四列）至此全部收口；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase130_part1_recent_results_avg_wrong_streak.py` 20 项全过；目标组合（新 part1 +
  Phase 128/129 收口与 part1 + 网关 + 注册表）137/137；更广组合
  （Phase 50–130 测试 + 网关，161 文件）2698/2698，单数字 Phase 5–9 另 1722/1722；verify-framework 13 通过 /
  14 警告既有 / 0 错误；ruff check：改动文件全过；ruff format：新测试文件 1 处长行已格式化；全量（项目 venv，
  QT_QPA_PLATFORM=offscreen，LD_LIBRARY_PATH 指 hidden_files/qtlibs）两轮均为：
  5808 通过 / 26 失败 / 3 错误，失败 / 错误节点 29 项与 Phase 129-part2 全量失败集逐项相同，
  全部为 34 项基线节点的子集，新增失败 0（5 个 ui_probe 环境敏感节点翻转为通过，与 Phase 129-part2 同款；
  test_every_scenario_passes 由基线 ERROR 变 FAILED，原因与 129-part1 相同——13 个场景装配失败 InvalidURL
  Invalid port ':1]'，属既有环境性失败；通过数较 Phase 129-part2 全量 +20，恰为本轮 20 项新测试）。
- 全量输出存 hidden_files/full_run_part1_phase130.txt（第一轮）与
  hidden_files/full_run_part1_phase130_run2.txt（第二轮），均为 -rFE 口径，含错误节点。
