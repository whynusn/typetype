# ADR-361: Phase 107-part1——个人中心最近成绩表回改列

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 补齐十一列
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数），趋势图已在 Phase 73 / 91 / 92-part1 下发逐周期总 /
平均 / 峰值修正次数（各场 correctionCount 原值的和 / 均值 / 最大值），
但最近成绩表仍没有单场回改次数：同速度同键准同字数同耗时同错字同
正确字同峰值速度同正确率同击键总数的两场在最近成绩表上完全同高（例如
两场各打 100 字、速度同为 60.0 字/分、键准同为 90.0%、耗时同为 60.0 秒、
错字同为 5、正确字同为 95、峰值速度同为 70.0、正确率同为 95.0%、击键
总数同为 300 次，一场单场回改 5 次、一场回改 0 次，十一列中除日期与段
外同高，单场回改了几次仍需逐场心算——前者一局回改 5 次，后者一局一次
未改）。单场回改次数是单场回改动作的次数（次，见 `SessionStat.correction_count`；
由历史记录直接落库的 `correctionCount` 派生，与趋势总修正次数同款
字段、不同聚合，见 ADR-293；与退格次数同款来源、不同语义，见 ADR-295）。
本轮：记录 correctionCount 经网关归一化已在最近 50 条记录里
（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“回改”列（表头末位、行末单元格），
单场 correctionCount 原值整显、单位“次”；缺失 / 非法 / 负值显示侧
以 "-" 兜底；不是退格次数 backspaceCount（键，见 ADR-295）——
backspaceCount 只计退格键，correctionCount 只计回改动作；
不是逐周期总修正次数 corrections——corrections 是各场 correctionCount
原值的和（见 ADR-293），回改列是单场原值本身；不是逐周期平均 /
峰值修正次数——二者是同一批单场原值的均值 / 最大值（见 ADR-329/331），
回改列是单场原值本身；缺失 / 非法 / 负值由 `_safe_int` 在落库归一时
钳制为 0（见 ADR-329），显示侧再对 undefined / null / 负值 / NaN 以 "-"
兜底，与击键总数列同款双层守卫（见 Phase 106 收口）；既有十一列顺序、
取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、
统计卡片、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把单场原值直显与显示侧兜底固化为
测试；收口属下轮候选。

## 决策

- `ProfileRecentResults` 新增“回改”列：表头末位（`hCorrectionCount`，
  宽 70、右对齐，与击键总数表头同款），行末单元格（击键总数单元格之后），
  单场 correctionCount 原值整显、单位“次”（`Math.trunc(n) + qsTr("次")`，
  与错字 / 正确字 / 击键总数列同款整显 + 单位，见 Phase 58/60/106 收口）；
  缺失 / 非法 / 负值显示侧以 "-" 兜底（`_formatCorrectionCount`：
  undefined / null / 负值直接返回 "-"，`Number()` 后 NaN / 负值亦
  返回 "-"；网关 `_normalize_record` 已把缺失 / 非法 / 负值钳制为 0，
  显示侧分支只防快照外注入的脏记录，与击键总数列同款，见 Phase 106 收口）；
  不是退格次数 backspaceCount——backspaceCount 只计退格键（见 ADR-295），
  correctionCount 只计回改动作（本轮鉴别例锁定：单场 backspaceCount 10 键、
  correctionCount 5 次，两值并存不互推）；不是逐周期总修正次数
  corrections——corrections 是各场 correctionCount 原值的和（见 ADR-293），
  回改列是单场 correctionCount 原值；不是逐周期平均 / 峰值修正次数——
  二者是同一批单场原值的均值 / 最大值（见 ADR-329/331），回改列是单场原值
  本身（本轮鉴别例锁定：单日两场 correctionCount 5 与 0，趋势总量
  5 = 5 + 0、均值 2.5、峰值 5.0，单场列为 5 次与 0 次）；既有十一列顺序、
  取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
  Bridge / 快照 / 页面链路原样不动（`typingHistoryRecords`
  仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的十一列表头顺序
  断言只覆盖既有十一列 id（子集仍有序），新增第十二列不破坏；Phase 106
  收口的表头注释精确列举断言（`test_header_comment_lists_eleven_columns`）
  随第十二列同步演进为十二列列举（击键总数列仍在正确率之后、回改之前，
  顺序不变），与 Phase 103–105 收口“四十四指标”演进为“四十五指标”
  同款做法；Phase 100–105 收口的“最近成绩表十列”仅为文档措辞，不作
  断言，本轮不回头补，与 Phase 104/105/106 既定做法一致；新 part1 文件
  按十二列表头写成。
- 不选击键速率 keyStroke 与码长 codeLength 作本轮列：二者是派生量
  （`SessionStat.keyStroke` = key_stroke_count / time，
  `SessionStat.codeLength` = key_stroke_count / char_count），由既有
  击键总数 / 耗时 / 字数三列完全决定，单场列加不进新信息；回改次数是
  独立落库计数，不由既有十一列反推。退格次数 backspaceCount、
  峰值击键 peakKeyStroke、最短码长 peakCodeLength、打词率
  wordTypingRate、标顶次数 biaoDingCount 仍为后续候选，由后续轮次
  在 part1 立项时定夺。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase107_part1_recent_results_correction_count.py`：11/11 通过
  （含判别例、非法值、单场钳制、退格区分、趋势总量交叉核对、十二列表头
  顺序与架构提及断言；架构提及断言在 ADR-361 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（Phase 50–107 part1 与收口共 115 个测试文件 + 网关，
  本轮实测口径）：1818/1818 通过（含 11 新测试；Phase 106 收口
  的表头注释精确列举断言已同步演进为十二列，见上）。
- 全量测试：4933 通过 / 26 失败 / 3 错误；失败节点 29 项按节点 ID
  逐项比对全部落在 34 项基线内（新增失败 0；另有 5 个基线节点本次通过，
  属 ui_probe 环境抖动）；失败原因均为既有环境性失败（httpx InvalidURL
  代理端口、QML 真机装配），与本轮表格改动无关。
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：本轮新增的 part1 文件 1 处偏差已由 `ruff format` 修掉。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与 Phase 106 相同）。
