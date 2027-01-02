# ADR-377: Phase 115-part1——个人中心最近成绩表有效速度列

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 / 109-part1 / 110-part1 / 111-part1 / 112-part1 /
113-part1 / 114-part1 补齐十九列（日期 / 段 / 速度 / 键准 / 字数 / 耗时 /
错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格 / 打词率 /
标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键），趋势图已在 Phase 84-part1 /
85-part1 下发逐周期平均有效速度与峰值有效速度（各场有效速度派生值的均值 /
最大值，见 ADR-315/317），但最近成绩表仍没有单场有效速度：同速度同键准
同耗时同错字同正确字同峰值速度同正确率同回改同退格同打词率同标顶同峰值击键
同最短码长同平均码长同击键的两场，要比较扣错后的实际有效速度仍需逐行用
速度乘正确率心算（例如两场各打 100 字、速度同为 100.0 字/分、键准同为
90.0%、耗时同为 60.0 秒、正确字同为 95、峰值速度同为 70.0、正确率同为
95.0%、回改同为 5 次、退格同为 10 键、打词率同为 40.0%、标顶同为 3 次、
峰值击键同为 6.2 键/秒、最短码长同为 1.80 键/字、平均码长同为 3.00 键/字、
击键同为 5.0 键/秒，一场错字 5、一场错字 10，有效速度分别为 95.0 与 90.0
字/分，十九列中除错字外同高，有效速度仍需逐行相乘）。
单场有效速度是扣错后有效速度（字/分，见 `metrics.py` 注册表
`effectiveSpeed`，取值 `ctx.stat.effectiveSpeed`，即
`SessionStat.effectiveSpeed = speed * (accuracy / 100)`；由历史记录直接
落库的 `effectiveSpeed` 派生，与趋势平均 / 峰值有效速度同款字段、不同聚合，
见 ADR-315/317；与整场速度 `speed` 同款来源、不同语义，见 ADR-259）。
本轮：历史记录自本轮起落库 `effectiveSpeed`——注册表 `history_key` 由
`None` 改为 `"effectiveSpeed"`（分片快照早已有此键，见 `slice_key`；
`history_precision` 为 2），网关 `_normalize_record` 以 `_safe_float`
归一（缺失 / 非法归一为 0.0，负值不归零、由显示侧兜底，与峰值速度列同款，
见 ADR-275）；ProfileRecentResults 新增“有效速度”列（表头末位、行末单元
格），单场 effectiveSpeed 原值 1 位小数、与速度列同款无单位裸数显示；
缺失 / 非法 / 负值显示侧以 "-" 兜底（0.0 可直显：speed 为 0 的场记 0.0
是落库值本身，与速度同款，见 ADR-259）；不是整场速度 speed（字/分，见
ADR-259）——speed 是整场速度原值，effectiveSpeed 是扣错后有效速度；不是
逐周期平均有效速度 avgEffectiveSpeed（各场有效速度派生值的均值，见
ADR-315）或逐周期峰值有效速度 peakEffectiveSpeed（各场有效速度派生值的
最大值，见 ADR-317）。数值上 effectiveSpeed 等于速度 × 正确率 / 100，
但列是落库原值直显（注册表 history_key 为 effectiveSpeed、
history_precision 为 2，见 metrics.py；与正确率列同款——正确率亦由
charNum / wrongNum 派生仍独立成列，见 ADR-283），不是显示侧反推；且与
速度配对（原值 vs 扣错后有效值，同速度 / 峰值速度配对，见 ADR-275）。

与 Phase 106–114 不同，本轮有后端改动：此前十三列均为“记录自带字段、
后端零改动”，而 effectiveSpeed 与 accuracy 是注册表仅有的两项
history_key 为 None 的指标（只进分片快照、不进历史记录，见 Phase 114
收口遗留）。立项时在二者之间取舍：字准 accuracy 与既有“正确率”列是同一
量（同为 (charNum − wrongNum) / charNum × 100，显示亦同为 1 位小数 +
"%"，字数为 0 的场同以 "-" 兜底），立列只会得到一列与正确率逐行完全相同
的数字；有效速度是未进表的独立量（速度 × 字准 / 100，单位字/分），与速度
配对、有趋势均值 / 峰值交叉核对，故立有效速度列，字准仍不立列。趋势图
平均 / 峰值有效速度仍由 speed 与 charNum / wrongNum 派生，不改读落库值：
Phase 115 前落库的旧记录无此键、归一为 0.0，若读落库值会把旧场计 0 拉低
周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；
新记录的派生值与落库值一致（本轮鉴别例锁定：单日两场派生 95.0 与 90.0、
落库原值 95.0 与 90.0、趋势均值 92.5，三方交叉核对）。

## 决策

- `metrics.py` 注册表：`effectiveSpeed` 的 `history_key` 由 `None` 改为
  `"effectiveSpeed"`（`slice_key` 仍为 `"effectiveSpeed"`，`label` 仍为
  “有效速度”，`unit` 仍为“字/分”，`value` 仍为 `ctx.stat.effectiveSpeed`，
  `history_precision` 仍为默认 2）；`build_history_record` 由此自动在
  `keyAccuracy` 之后、`charNum` 之前产出该键，键顺序与注册表走，不再单独
  维护；`build_slice_stats` 不变（该键早已在分片快照中）。
- `typing_history_gateway.py`：`_normalize_record` 补
  `"effectiveSpeed": self._safe_float(record.get("effectiveSpeed"))`
  （位置在 `keyAccuracy` 之后，与注册表邻接一致；缺失 / 非法归一为
  0.0，负值原样保留、由显示侧兜底，与峰值速度列同款，见 ADR-275）；
  趋势四粒度注释“历史记录不落库 effectiveSpeed”同步更新为落库事实，并
  写明趋势仍由 speed 与 charNum / wrongNum 派生（旧记录兼容，见上）；
  趋势聚合、摘要、导出、快照、明细载体零改动。
- `ProfileRecentResults` 新增“有效速度”列：表头末位（`hEffectiveSpeed`，
  宽 70、右对齐，与速度表头同款），行末单元格（击键单元格之后），单场
  effectiveSpeed 原值 1 位小数、与速度列同款无单位裸数显示
  （`_formatEffectiveSpeed`：undefined / null / < 0 直接返回 "-"，
  `Number()` 后 NaN / < 0 亦返回 "-"；网关 `_normalize_record` 已把
  缺失 / 非法归一为 0.0，0.0 可直显（speed 为 0 的场记 0.0 是落库值本身，
  与速度同款，见 ADR-259；与平均码长列不同：码长 0.0 是“无字场”哨兵，
  见 ADR-299）；与速度列同款：速度 0.0 亦可直显）；不是整场速度 speed
  ——speed 是整场速度原值（本轮鉴别例锁定：速度 100.0 字/分、错字 10 的
  场与速度 90.0 字/分、错字 0 的场，有效速度同为 90.0 字/分；速度 80.0
  字/分、错字 5 的场，有效速度 76.0 字/分、不等于正确率 95.0%，三值并存
  不互推）；不是逐周期平均有效速度 avgEffectiveSpeed——逐周期平均有效
  速度是各场有效速度派生值的均值（见 ADR-315），有效速度列是单场原值
  （本轮鉴别例锁定：单日两场 effectiveSpeed 95.0 与 90.0，趋势均值
  92.5，单场列为 95.0 字/分与 90.0 字/分）；既有十九列顺序、取值、行高、
  斑马纹、键准着色、右键复制、无记录占位均不动；Bridge / 快照 / 页面链路
  原样不动（`typingHistoryRecords` 仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的十九列表头顺序
  断言只覆盖既有十九列 id（子集仍有序），新增第二十列不破坏；Phase 106 /
  107 / 108 / 109 / 110 / 111 / 112 / 113 / 114 收口的表头注释精确列举
  断言（`test_header_comment_lists_nineteen_columns`）随第二十列同步演进
  为二十列列举（击键列仍在平均码长之后、有效速度之前，顺序不变），与
  Phase 103–114 收口“四十五指标”演进同款做法；Phase 100–114 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108/109/110/111/112/113/114 既定做法一致；新 part1 文件按
  二十列表头写成；`test_metrics_registry.py` 的历史记录期望 dict、键顺序
  与 history_keys 集合补 `effectiveSpeed`（位置在 `keyAccuracy` 之后，
  与注册表顺序一致）。
- 1 位小数口径：速率量纲列（速度 / 峰值速度 / 峰值击键 / 击键）均为 1 位
  小数，趋势逐周期平均有效速度同样取整 1 位小数（见 ADR-315，趋势图
  “平均有效速度最大值”分支：字/分，1 位小数）；单场列与之一致取 1 位小
  数，与最短码长 / 平均码长列的 2 位小数不同是量级不同（速率以 0.1
  字/分为可读步长，码长为个位数、落库精度 2 位），不是口径漂移。
- 不选其他列作本轮列：一轮只立一列；下一列候选待下轮立项时定夺——字准
  accuracy 仍不立列（与正确率列逐行相同，见上）；注册表至此仅剩 accuracy
  一项 history_key 为 None（只进分片快照、不进历史记录）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改趋势聚合口径：`avgEffectiveSpeed` / `peakEffectiveSpeed` 仍由
  speed 与 charNum / wrongNum 派生，不改读落库 `effectiveSpeed`；不把
  单场列改成趋势均值；不给趋势图加指标。
- 不改取值与口径：`effectiveSpeed` 仍为单场有效速度原值
  （`speed * (accuracy / 100)`，见 SessionStat），缺失 / 非法由
  `_safe_float` 归一为 0.0、负值显示侧以 "-" 兜底的口径均不动；不把整场
  速度或逐周期平均 / 峰值有效速度当成本列，不由速度、字数或正确率反推；
  不把字准 accuracy 当成本列。
- 不改键名与键集（除新增一键外）：历史记录其余键集不动，注册表其余
  `history_key` / `slice_key` 不动；不给分片快照补字段（effectiveSpeed
  早已在快照中）；不给历史记录补 accuracy 字段。
- 不改最近成绩表列名与顺序：二十列顺序不动，本轮不新增第二十一列、
  不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
  的 11 项可选项均不动；不给成绩文本加独立的单场有效速度列；成绩文本
  “峰值…”组合项仍为硬编码 `峰值 speed/keyStroke/codeLength`。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
  轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
  个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场有效速度只进历史记录与分片快照，不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase115_part1_recent_results_effective_speed.py`：
  11/11 通过（含判别例、非法值、单场归一、单场速度 / 正确率区分、
  趋势均值交叉核对、二十列表头顺序与架构提及断言；
  架构提及断言在 ADR-377 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（Phase 50–115 part1 与收口共 131 个测试文件 + 网关，
  本轮实测口径）：2098 项全过
  （= Phase 114-part2 口径 2087 + 11 项新测试，恰好吻合）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5208 通过 / 28 失败 / 6
  错误；失败与错误事件 34 项按节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对逐项相同（diff 为空），新增失败节点为 0；用例总数较
  Phase 114-part2 全量 +11（= 本轮新增 11 项 part1 测试），与目标组合
  增量吻合；5 项 ui_probe 环境敏感节点（Phase 114-part2 曾转过）
  本轮复归失败，属已知环境敏感波动（见 Phase 114-part2 小结），
  不作回归。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：改动 `.py` 文件全部通过，无偏差。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与 Phase 114 相同）。
