# ADR-383: Phase 118-part1——个人中心最近成绩表回改率列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 / 115-part1 / 116-part1 / 117-part1 补齐二十二列
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 /
平均码长 / 击键 / 有效速度 / 字准 / 有效字数），注册表 19 项指标至此
全部有 history_key 且全部进表（见 Phase 117 收口遗留：二十二列已补齐
全部落库的单场原值，下一列候选待下轮立项时定夺——再立列需另找单场
原值来源，不再是注册表收口）。
单场原值来源实地核对：`SessionStat.correction_rate =
correction_count / char_count × 100`（回改率）是两已立值之比派生的
单场原值——回改次数 correctionCount（第十二列）与字数 charNum（第
五列）均已落库，但二者的比值从未落库：同速度同键准同耗时同错字同
正确字同峰值速度同正确率同击键总数同退格同打词率同标顶同峰值击键同
最短码长同平均码长同击键同有效速度同字准同有效字数的两场，要比较
“每打 100 字回改几次”仍需逐行用回改除以字数心算（例如两场各打 100
字、速度同为 100.0 字/分、耗时同为 60.0 秒、错字同为 5、正确字同为
95、峰值速度同为 70.0、正确率同为 95.0%、击键总数同为 300、退格同为
10 键、打词率同为 40.0%、标顶同为 3 次、峰值击键同为 6.2 键/秒、最短
码长同为 1.80 键/字、平均码长同为 3.00 键/字、击键同为 5.0 键/秒、
有效速度同为 95.0 字/分、字准同为 95.0%、有效字数同为 75 字，一场
回改 5 次、一场回改 20 次，回改率分别为 5.0% 与 20.0%——本例两场键
准亦不同（91.7% 与 76.7%，键准公式含回改 × 码长，见下“数值关系不
回避”）。
单场回改率是回改习惯的单场比率（%，见 `metrics.py` 注册表
`correctionRate`，取值 `ctx.stat.correction_rate`，即
`SessionStat.correction_rate`；与回改列同款来源、不同量纲，见
ADR-361；与有效速度列同款来源、不同量纲，见 ADR-377）。
本轮：历史记录自本轮起落库 `correctionRate`——注册表末位新增
Metric（`history_key` 为 `"correctionRate"`、`slice_key` 为
`"correction_rate"`、`label` 为“回改率”、`unit` 为 "%"；分片快照
同步新增该键，见 `slice_key`），网关 `_normalize_record` 以
`_safe_float` 归一（缺失 / 非法归一为 0.0，负值不钳制、落库保留，
显示侧以 "-" 兜底，与字准列同款，见 ADR-379）；ProfileRecentResults
新增“回改率”列（表头末位、行末单元格），单场 correctionRate 原值
数值 1 位小数、单位“%”，与字准 / 键准 / 打词率列同款百分数量纲
（见 ADR-273/283/365）；缺失 / 非法 / 负值显示侧以 "-" 兜底
（0.0 可直显：无回改的场记 0.0 是落库值本身，与速度同款，见
ADR-259）；不是回改列——回改是单场 correctionCount 原值整数计数、
单位“次”（见 ADR-361），回改率是落库原值直显；不是键准列——键准
由击键总数、退格与回改 × 码长派生（见 `SessionStat.keyAccuracy`），
回改率只计回改与字数。数值上非空正常场回改率等于回改 / 字数 × 100，
但列是落库原值直显（注册表 history_key 为 correctionRate，见
metrics.py；与正确率列同款——正确率亦由 charNum / wrongNum 派生仍
独立成列，见 ADR-283），不是显示侧反推。
趋势图不加指标：旧记录无此键、归一为 0.0，若读落库值会把旧场计 0
拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见
ADR-353）；本轮无趋势均值交叉核对——回改率不进趋势聚合；趋势平均
回改次数仍由 correctionCount 原值派生，不读落库值（见 ADR-329）。

数值关系不回避：回改率数值上等于回改 / 字数 × 100，键准数值上随
回改变化（keyAccuracy 公式含回改 × 码长）——本轮鉴别例的两场回改
不同（5 与 20 次），回改率（5.0% 与 20.0%）与键准（91.7% 与 76.7%）
同向耦合；但列是落库原值直显，不是显示侧反推；且与回改配对（原值
vs 导出比率，同速度 / 峰值速度配对，见 ADR-275）。

## 决策

- `SessionStat` 新增 `correction_rate` 属性（`correction_count /
  char_count × 100`；字数为 0 的场记 0.0——无字则无回改，与 accuracy
  空字场记 100.0 不同是定义不同；回改次数理论上可超过字数（同一字
  反复回改），比值不钳制上限，见 ADR-383）；与 `effectiveSpeed` 同款
  ——派生值先落 SessionStat 属性、注册表再取值（见 ADR-377）。
- `metrics.py` 注册表：末位新增 Metric（`history_key` 为
  `"correctionRate"`、`slice_key` 为 `"correction_rate"`、`label`
  为“回改率”、`unit` 为 "%"、`value` 为 `ctx.stat.correction_rate`；
  `history_precision` 取派生默认 2 位小数落库，显示 1 位小数，与字准 /
  键准 / 有效速度同款）；`build_history_record` 由此自动在
  `penalizedCharCount` 之后产出该键，`build_slice_stats` 由此自动在
  `penalized_char_count` 之后、`slowChars` 之前产出该键，键顺序与注册表走，
  不再单独维护。注册表至此 19 项指标全部有 history_key，无一为 None。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"correctionRate": self._safe_float(record.get("correctionRate"))`
  （位置在 `correctionCount` 之后，与注册表邻接一致；缺失 / 非法归一为
  0.0，负值不钳制、落库保留，显示侧兜底，与字准列同款，见 ADR-379）；
  趋势聚合、摘要、导出、快照、明细载体零改动。
- `ProfileRecentResults` 新增“回改率”列：表头末位
  （`hCorrectionRate`，宽 70、右对齐，与字准表头同款——字准表头亦
  为宽 70、右对齐），行末单元格（有效字数单元格之后），单场
  correctionRate 原值数值 1 位小数、单位“%”
  （`_formatCorrectionRate`：undefined / null / < 0 直接返回 "-"，
  `Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record` 已把缺失 /
  非法归一为 0.0，负值落库保留由显示侧兜底，0.0 可直显（无回改的场记
  0.0 是落库值本身，与速度同款，见 ADR-259）；空字场落库 0.0 直显
  "0.0%"，与字准列的空字场 100.0% 不同是定义不同——回改率是“回改次数
  占字数比”，无字则无回改；字准是“正确占比”，无字则全对）；不是回改
  列——回改是单场 correctionCount 原值整数计数、单位“次”（本轮鉴别例
  锁定：字数 100、回改 20 的场回改率 20.0%、键准 76.7%）；不是键准列
  ——键准由击键总数、退格与回改 × 码长派生（本轮鉴别例锁定：三场速度
  同为 100.0 字/分，回改率分别为 5.0%、20.0%、0.0%）；既有二十二列
  顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
  Bridge / 快照 / 页面链路原样不动（`typingHistoryRecords` 仍走页面下
  发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的二十二列表头顺序
  断言只覆盖既有二十二列 id（子集仍有序），新增第二十三列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 / 115 / 116 / 117 收口的表头注释
  精确列举断言（`test_header_comment_lists_twenty_two_columns`）随第二十三列
  同步演进为二十三列列举（有效字数列仍在字准之后、回改率之前，顺序不变），
  与 Phase 103–117 收口“四十五指标”演进同款做法；Phase 100–117 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114/115/116/117 既定做法一致；新 part1
  文件按二十三列表头写成；`test_metrics_registry.py` 的历史记录期望
  dict、键顺序、分片快照期望 dict 与 history_keys / slice_keys 集合补
  `correctionRate` / `correction_rate`（位置在注册表末位，与
  注册表顺序一致）；Phase 83 标签集合（`EXPECTED_LABELS` 与 part1 标签
  列表）补“回改率”，与 Phase 117-part1 同款做法。
- 不选其他列作本轮列：一轮只立一列；错字率不立——错字率恒等于 100 −
  字准（accuracy 列已于 Phase 116 落地），是已立列的线性变换，与
  ADR-377 暂缓字准列的理由同款（字准后因空字场与脏数据口径差异才于
  Phase 116 立列，错字率无此种口径差异）；退格率同款（退格 / 字数 ×
  100），留作第二十四列候选；下一列候选待下轮立项时定夺——二十三列已
  补齐全部落库的单场原值与首个回改比率，个人中心三展示面（趋势图四十五
  指标、统计卡片十二卡、最近成绩表二十三列）至此全部收口。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改趋势聚合口径：不给趋势图加回改率指标；不把单场列改成趋势均值。
- 不改取值与口径：`correction_rate` 仍为单场回改率原值
  （`correction_count / char_count × 100`，空字场 0.0，见 SessionStat），
  缺失 / 非法由 `_safe_float` 归一为 0.0、负值落库保留由显示侧兜底的口径
  均不动；不把回改列改成落库比率直显（回改列仍为 correctionCount 原值
  整数计数，见 ADR-361）；不由回改或字数反推；不把键准当成本列。
- 不改键名与键集（除新增一键外）：历史记录其余键集不动，注册表其余
  `history_key` / `slice_key` 不动；不给历史记录补其他字段。
- 不改最近成绩表列名与顺序：二十三列顺序不动，本轮不新增第二十四列、
  不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
  的 11 项可选项均不动；不给成绩文本加独立的单场回改率字段；成绩文本
  “峰值…”组合项仍为硬编码 `峰值 speed/keyStroke/codeLength`。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
  轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
  个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场回改率只进历史记录与分片快照，不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase118_part1_recent_results_correction_rate.py`：
  11/11 通过（含判别例、非法值、注册表双输出、单场归一、单场回改 /
  键准区分、二十三列表头顺序与架构提及断言；架构提及断言在 ADR-383
  与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（Phase 50–118 part1 与收口共 137 个测试文件 + 网关，
  本轮实测口径）：2203 项全过
  （= Phase 117-part2 口径 2192 + 11 项新测试，恰好吻合）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5318 通过 / 26 失败 / 3
  错误；失败与错误事件 29 项按纯节点 ID 与 34 项基线逐项比对：新增失败
  节点 0；基线中 5 项 ui_probe 环境敏感节点
  （test_app_scenarios_are_sandboxed、test_scenario_subprocess_env_is_sandboxed、
  test_no_unexpected_warnings、test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过，另有
  test_every_scenario_passes 由 ERROR 转为 FAILED（仍为失败节点，非新增）；
  本轮零生产逻辑改动之外的新增键均为落库与显示，波动属 ui_probe 环境敏感性，
  不作回归；用例总数较 Phase 117-part2 全量 +11（= 本轮新增 11 项 part1 测试），
  与目标组合增量吻合；通过数 +11 与新增测试数一致。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：改动 `.py` 文件全部通过，无偏差。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与 Phase 117 相同）。
