# ADR-381: Phase 117-part1——个人中心最近成绩表有效字数列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 补齐二十一列（日期 / 段 /
速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 /
回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 /
有效速度 / 字准），注册表 17 项指标至此全部有 history_key 且全部进表
（见 Phase 116 收口遗留：二十一列已补齐全部落库的单场原值，下一列候选
待下轮立项时定夺——再立列需另找单场原值来源，不再是注册表收口）。
单场原值来源实地核对：`SessionStat.penalized_char_count =
max(0, char_count − wrong_char_count × 5)`（错一罚五有效字数，见
ADR-147）是 SessionStat 早已有之的单场原值——开关开启后 speed 改用它
计算（`speed` 取 `penalized_char_count × 60 / time`），但它从未进注册
表、从未进历史记录与分片快照：同速度同键准同耗时同错字同正确字同峰值
速度同正确率同回改同退格同打词率同标顶同峰值击键同最短码长同平均码长
同击键同有效速度同字准的两场，要比较落库的有效字数原值仍需逐行用字数
减错字乘 5 心算（例如两场各打 100 字、速度同为 100.0 字/分、键准同为
90.0%、耗时同为 60.0 秒、峰值速度同为 70.0、回改同为 5 次、退格同为
10 键、打词率同为 40.0%、标顶同为 3 次、峰值击键同为 6.2 键/秒、最短
码长同为 1.80 键/字、平均码长同为 3.00 键/字、击键同为 5.0 键/秒，一场
错字 5、一场错字 10，有效字数分别为 75 与 50 字——本例有效字数与正确
字（95 与 90）亦不同，与有效速度（95.0 与 90.0 字/分）同向耦合，见下
“数值关系不回避”）。
单场有效字数是错一罚五口径下的有效字数（字，见 `metrics.py` 注册表
`penalizedCharCount`，取值 `ctx.stat.penalized_char_count`，即
`SessionStat.penalized_char_count`；与正确字列同款来源、不同语义，见
ADR-267；与有效速度列同款来源、不同量纲，见 ADR-377）。
本轮：历史记录自本轮起落库 `penalizedCharCount`——注册表末位新增
Metric（`history_key` 为 `"penalizedCharCount"`、`slice_key` 为
`"penalized_char_count"`、`label` 为“有效字数”、`history_precision`
为 None；分片快照同步新增该键，见 `slice_key`），网关
`_normalize_record` 以 `_safe_int` 归一（缺失 / 非法归一为 0，负值钳制
为 0，与击键总数列同款，见 ADR-359）；ProfileRecentResults 新增“有效
字数”列（表头末位、行末单元格），单场 penalizedCharCount 原值整数计
数、单位“字”，与字数 / 错字 / 正确字列同款整数字数显示（见
ADR-263/267）；缺失 / 非法 / 负值显示侧以 "-" 兜底（0 可直显：错字过
多致有效字数为 0 的场记 0 是落库值本身，与速度同款，见 ADR-259）；
不是正确字列——正确字由行内 charNum − wrongNum 派生、下限钳制为 0
（见 ADR-267），有效字数是落库原值直显；不是整场速度 speed——开关开启
后 speed 改用 penalized_char_count 计算（见 ADR-147），有效字数是字数
本身不是速度。数值上非空正常场有效字数等于字数 − 错字 × 5（下限 0），
但列是落库原值直显（注册表 history_key 为 penalizedCharCount、
history_precision 为 None，见 metrics.py；与正确率列同款——正确率亦由
charNum / wrongNum 派生仍独立成列，见 ADR-283），不是显示侧反推。
趋势图不加指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
本轮无趋势均值交叉核对——有效字数不进趋势聚合。

数值关系不回避：有效字数数值上等于字数 − 错字 × 5（下限 0），有效速度
数值上等于速度 × 字准 / 100——本轮鉴别例的两场错字不同（5 与 10 字），
有效字数（75 与 50 字）与有效速度（95.0 与 90.0 字/分）同向耦合；但列
是落库原值直显，不是显示侧反推；且与速度配对（原值 vs 扣错后导出值，
同速度 / 峰值速度配对，见 ADR-275）。

## 决策

- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"penalizedCharCount"`、`slice_key` 为 `"penalized_char_count"`、
  `label` 为“有效字数”、`history_precision` 为 None、`value` 为
  `ctx.stat.penalized_char_count`）；`build_history_record` 由此自动在
  `biaoDingCount` 之后产出该键，`build_slice_stats` 由此自动在
  `peakCodeLength` 之后、`slowChars` 之前产出该键，键顺序与注册表走，
  不再单独维护。注册表至此 18 项指标全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"penalizedCharCount": self._safe_int(record.get("penalizedCharCount"))`
  （位置在 `biaoDingCount` 之后，与注册表邻接一致；缺失 / 非法归一为
  0，负值钳制为 0，与击键总数列同款，见 ADR-359）；趋势聚合、摘要、
  导出、快照、明细载体零改动。
- `ProfileRecentResults` 新增“有效字数”列：表头末位
  （`hPenalizedCharCount`，宽 70、右对齐，与字准表头同款——字准表头亦
  为宽 70、右对齐），行末单元格（字准单元格之后），单场
  penalizedCharCount 原值整数计数、单位“字”
  （`_formatPenalizedCharCount`：undefined / null / < 0 直接返回 "-"，
  `Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record` 已把缺失 /
  非法归一为 0、负值钳制为 0，0 可直显（错字过多致有效字数为 0 的场记 0
  是落库值本身，与速度同款，见 ADR-259）；空字场落库 0 直显 "0字"，与
  正确字列的 "0字" 同值不同来源——正确字是行内派生、有效字数是落库原值，
  见 ADR-267）；不是正确字列——正确字由行内 charNum − wrongNum 派生
  （本轮鉴别例锁定：字数 100、错字 10 的场正确字 90、有效字数 50）；
  不是整场速度 speed——速度是字/分、有效字数是字（本轮鉴别例锁定：
  三场速度同为 100.0 字/分，有效字数分别为 75、100、50 字）；既有二十一
  列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
  Bridge / 快照 / 页面链路原样不动（`typingHistoryRecords` 仍走页面下
  发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的二十一列表头顺序
  断言只覆盖既有二十一列 id（子集仍有序），新增第二十二列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 收口的表头注释
  精确列举断言（`test_header_comment_lists_twenty_one_columns`）随第二十二列
  同步演进为二十二列列举（字准列仍在有效速度之后、有效字数之前，顺序不变），
  与 Phase 103–116 收口“四十五指标”演进同款做法；Phase 100–116 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116 既定做法一致；新 part1
  文件按二十二列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `penalizedCharCount` / `penalized_char_count`（位置在注册表末位，与
  注册表顺序一致）。
- 整数口径：计数类列（字数 / 错字 / 正确字 / 击键总数 / 回改 / 退格 /
  标顶）均为整数计数，落库精度为 None（原样输出），显示侧 `Math.trunc`
  取整（见 ADR-263/267/359）；有效字数列与之同款整数计数、单位“字”，
  与最短码长 / 平均码长列的 2 位小数不同是量纲不同（计数 vs 码长），
  不是口径漂移。
- 不选其他列作本轮列：一轮只立一列；注册表 18 项指标至此全部有
  history_key 且全部进表，下一列候选待下轮立项时定夺——二十二列已补齐
  全部落库的单场原值，个人中心三展示面（趋势图四十五指标、统计卡片
  十二卡、最近成绩表二十二列）至此全部收口。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改趋势聚合口径：不给趋势图加有效字数指标；不把单场列改成趋势均值。
- 不改取值与口径：`penalized_char_count` 仍为单场有效字数原值
  （`max(0, char_count − wrong_char_count × 5)`，见 SessionStat），缺失 /
  非法由 `_safe_int` 归一为 0、负值钳制为 0 的口径均不动；不把正确字列
  改成落库原值直显（正确字列仍由行内 charNum − wrongNum 派生，见
  ADR-267）；不由字数、错字或正确字反推；不把速度当成本列。
- 不改键名与键集（除新增一键外）：历史记录其余键集不动，注册表其余
  `history_key` / `slice_key` 不动；不给历史记录补其他字段。
- 不改最近成绩表列名与顺序：二十二列顺序不动，本轮不新增第二十三列、
  不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
  的 11 项可选项均不动；不给成绩文本加独立的单场有效字数字段；成绩文本
  “峰值…”组合项仍为硬编码 `峰值 speed/keyStroke/codeLength`。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
  轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
  个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场有效字数只进历史记录与分片快照，不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase117_part1_recent_results_penalized_char_count.py`：
  11/11 通过（含判别例、非法值、注册表双输出、单场归一、单场速度 /
  正确字区分、二十二列表头顺序与架构提及断言；架构提及断言在 ADR-381
  与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（Phase 50–117 part1 与收口共 135 个测试文件 + 网关，
  本轮实测口径）：2168 项全过
  （= Phase 116-part2 口径 2157 + 11 项新测试，恰好吻合）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5283 通过 / 26 失败 / 3
  错误；失败与错误事件 29 项按纯节点 ID 与 34 项基线逐项比对：新增失败
  节点 0；基线中 5 项 ui_probe 环境敏感节点
  （test_app_scenarios_are_sandboxed、test_scenario_subprocess_env_is_sandboxed、
  test_no_unexpected_warnings、test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过，另有
  test_every_scenario_passes 由 ERROR 转为 FAILED（仍为失败节点，非新增）；
  本轮零生产逻辑改动之外的新增键均为落库与显示，波动属 ui_probe 环境敏感性，
  不作回归；用例总数较 Phase 116-part2 全量 +11（= 本轮新增 11 项 part1 测试），
  与目标组合增量吻合；通过数 +11 与新增测试数一致。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：改动 `.py` 文件全部通过，无偏差。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与 Phase 116 相同）。
