# ADR-363: Phase 108-part1——个人中心最近成绩表退格列

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 补齐十二列（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 /
正确字 / 峰值速度 / 正确率 / 击键总数 / 回改），趋势图已在 Phase 74 /
93 / 94-part1 下发逐周期总 / 平均 / 峰值退格次数（各场 backspaceCount
原值的和 / 均值 / 最大值），但最近成绩表仍没有单场退格次数：同速度同键准
同字数同耗时同错字同正确字同峰值速度同正确率同击键总数同回改的两场在
最近成绩表上完全同高（例如两场各打 100 字、速度同为 60.0 字/分、键准
同为 90.0%、耗时同为 60.0 秒、错字同为 5、正确字同为 95、峰值速度同为
70.0、正确率同为 95.0%、击键总数同为 300 次、回改同为 5 次，一场单场
退格 10 键、一场退格 0 键，十二列中除日期与段外同高，单场退了几次格仍需
逐场心算——前者一局退格 10 键，后者一局一次未退）。单场退格次数是单场
退格键的次数（键，见 `SessionStat.backspace_count`；由历史记录直接落库的
`backspaceCount` 派生，与趋势总退格次数同款字段、不同聚合，见 ADR-295；
与回改次数同款来源、不同语义，见 ADR-361）。本轮：记录 backspaceCount
经网关归一化已在最近 50 条记录里（Bridge / 快照 / 页面链路原样不动，
后端零改动），只补展示——ProfileRecentResults 新增“退格”列（表头末位、
行末单元格），单场 backspaceCount 原值整显、单位“键”；缺失 / 非法 /
负值显示侧以 "-" 兜底；不是回改次数 correctionCount（次，见 ADR-361）——
backspaceCount 只计退格键，correctionCount 只计回改动作；不是逐周期
总退格次数 backspaces——backspaces 是各场 backspaceCount 原值的和
（见 ADR-295），退格列是单场原值本身；不是逐周期平均 / 峰值退格次数——
二者是同一批单场原值的均值 / 最大值（见 ADR-333/335），退格列是单场原值
本身；缺失 / 非法 / 负值由 `_safe_int` 在落库归一时钳制为 0（见 ADR-295），
显示侧再对 undefined / null / 负值 / NaN 以 "-" 兜底，与回改列同款双层
守卫（见 Phase 107 收口）；既有十二列顺序、取值、行高、斑马纹、键准着色、
右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：实地审计 part1
既定范围全部落地，把单场原值直显与显示侧兜底固化为测试；收口属下轮候选。

## 决策

- `ProfileRecentResults` 新增“退格”列：表头末位（`hBackspaceCount`，
  宽 70、右对齐，与回改表头同款），行末单元格（回改单元格之后），
  单场 backspaceCount 原值整显、单位“键”（`Math.trunc(n) + qsTr("键")`，
  与错字 / 正确字 / 击键总数 / 回改列同款整显 + 单位，见 Phase 58/60/
  106/107 收口）；缺失 / 非法 / 负值显示侧以 "-" 兜底
  （`_formatBackspaceCount`：undefined / null / 负值直接返回 "-"，
  `Number()` 后 NaN / 负值亦返回 "-"；网关 `_normalize_record` 已把缺失 /
  非法 / 负值钳制为 0，显示侧分支只防快照外注入的脏记录，与回改列同款，
  见 Phase 107 收口）；不是回改次数 correctionCount——correctionCount
  只计回改动作（见 ADR-361），backspaceCount 只计退格键（本轮鉴别例锁定：
  单场 backspaceCount 10 键、correctionCount 5 次，两值并存不互推）；不是
  逐周期总退格次数 backspaces——backspaces 是各场 backspaceCount 原值的和
  （见 ADR-295），退格列是单场原值；不是逐周期平均 / 峰值退格次数——二者是
  同一批单场原值的均值 / 最大值（见 ADR-333/335），退格列是单场原值本身
  （本轮鉴别例锁定：单日两场 backspaceCount 10 与 0，趋势总量 10 = 10 + 0、
  均值 5.0、峰值 10.0，单场列为 10 键与 0 键）；既有十二列顺序、取值、行高、
  斑马纹、键准着色、右键复制、无记录占位均不动；Bridge / 快照 / 页面链路
  原样不动（`typingHistoryRecords` 仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的十二列表头顺序
  断言只覆盖既有十二列 id（子集仍有序），新增第十三列不破坏；Phase 106 /
  107 收口的表头注释精确列举断言（`test_header_comment_lists_twelve_columns`）
  随第十三列同步演进为十三列列举（回改列仍在击键总数之后、退格之前，顺序不变），
  与 Phase 103–107 收口“四十五指标”演进同款做法；Phase 100–107 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107 既定做法一致；新 part1 文件按十三列表头写成。
- 不选峰值击键 peakKeyStroke 与最短码长 peakCodeLength 作本轮列：二者是
  派生量（`SessionStat.peakKeyStroke` = key_stroke_count / time 的峰值，
  `SessionStat.peakCodeLength` = key_stroke_count / char_count 的峰值），
  由既有击键总数 / 耗时 / 字数三列完全决定，单场列加不进新信息；退格次数是
  独立落库计数，不由既有十二列反推。打词率 wordTypingRate、标顶次数
  biaoDingCount 仍为后续候选，由后续轮次在 part1 立项时定夺。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase108_part1_recent_results_backspace_count.py`：11/11 通过
  （含判别例、非法值、单场钳制、回改区分、趋势总量交叉核对、十三列表头
  顺序与架构提及断言；架构提及断言在 ADR-363 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（Phase 50–108 part1 与收口共 117 个测试文件 + 网关，
  本轮实测口径）：1853/1853 通过（含 11 新测试；Phase 106/107 收口
  的表头注释精确列举断言已同步演进为十三列，见上）。
- 全量测试：4968 通过 / 26 失败 / 3 错误；失败节点 29 项按节点 ID
  逐项比对全部落在 34 项基线内（新增失败 0；另有 5 个基线节点本次通过，
  属 ui_probe 环境抖动）；失败原因均为既有环境性失败（httpx InvalidURL
  代理端口、QML 真机装配），与本轮表格改动无关。
  （注：`test_scenario.py::test_every_scenario_passes` 本轮记为 FAILED，
  基线中同一节点记为 ERROR，属同一既有环境性失败的不同上报形态，
  非新增失败；用例总数较 Phase 107-part2 全量 +11，恰为本轮新增的 11 项
  part1 测试且全部通过。）
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：本轮新增的 part1 文件 1 处偏差已由 `ruff format` 修掉。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与 Phase 107 相同）。
