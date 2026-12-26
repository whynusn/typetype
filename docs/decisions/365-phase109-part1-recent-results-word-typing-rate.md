# ADR-365: Phase 109-part1——个人中心最近成绩表打词率列

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

个人中心最近成绩表已在 Phase 51 / 58 / 60 / 65 / 68 / 106-part1 /
107-part1 / 108-part1 补齐十三列（日期 / 段 / 速度 / 键准 / 字数 /
耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 / 退格），
趋势图已在 Phase 77 / 87-part1 下发逐周期平均 / 峰值打词率（各场
wordTypingRate 原值的均值 / 最大值），但最近成绩表仍没有单场打词率：
同速度同键准同字数同耗时同错字同正确字同峰值速度同正确率同击键总数
同回改同退格的两场在最近成绩表上完全同高（例如两场各打 100 字、速度
同为 60.0 字/分、键准同为 90.0%、耗时同为 60.0 秒、错字同为 5、正确字
同为 95、峰值速度同为 70.0、正确率同为 95.0%、击键总数同为 300 次、
回改同为 5 次、退格同为 10 键，一场单场打词率 40.0%、一场打词率
60.0%，十三列中除日期与段外同高，单场词组打了多少仍需逐场心算——
前者一局词组字符占已输入字符的 40.0%，后者占 60.0%）。单场打词率是
词组字符占总已输入字符的比率（%，见 `SessionStat.word_typing_rate`；
由历史记录直接落库的 `wordTypingRate` 派生，与趋势平均 / 峰值打词率
同款字段、不同聚合，见 ADR-301/321；与键准同款百分数量纲、不同语义，
见 ADR-273）。本轮：记录 wordTypingRate 经网关归一化已在最近 50 条
记录里（Bridge / 快照 / 页面链路原样不动，后端零改动），只补展示——
ProfileRecentResults 新增“打词率”列（表头末位、行末单元格），单场
wordTypingRate 原值 1 位小数、单位“%”；缺失 / 非法 / 负值显示侧以 "-"
兜底；不是键准 keyAccuracy（%，见 ADR-273）——keyAccuracy 只计按键
正确率，wordTypingRate 只计词组字符占总已输入字符的比率；不是逐周期
平均打词率 avgWordTypingRate——avgWordTypingRate 是各场 wordTypingRate
原值的均值（见 ADR-301），打词率列是单场原值本身；不是逐周期峰值打词率
peakWordTypingRate——peakWordTypingRate 是各场原值的最大值（见 ADR-321），
打词率列是单场原值本身；缺失 / 非法由 `_safe_float` 在落库归一时归一
为 0.0、负值不归零（见 ADR-275），显示侧再对 undefined / null / 负值 /
NaN 以 "-" 兜底，与峰值速度列同款双层守卫（见 Phase 65 收口）；既有
十三列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动。本轮不新增任何统计口径、
载体格式、合并语义与界面组件：实地审计 part1 既定范围全部落地，把单场
原值直显与显示侧兜底固化为测试；收口属下轮候选。

## 决策

- `ProfileRecentResults` 新增“打词率”列：表头末位（`hWordTypingRate`，
  宽 70、右对齐，与键准 / 正确率表头同款），行末单元格（退格单元格之后），
  单场 wordTypingRate 原值 1 位小数、单位“%”（`v.toFixed(1) + "%"`，
  与键准 / 正确率列同款百分数量纲，见 Phase 68 收口）；缺失 / 非法 /
  负值显示侧以 "-" 兜底（`_formatWordTypingRate`：undefined / null /
  负值直接返回 "-"，`Number()` 后 NaN / 负值亦返回 "-"；网关
  `_normalize_record` 已把缺失 / 非法归一为 0.0，负值不归零由显示侧
  兜底，与峰值速度列同款，见 Phase 65 收口；显示侧分支只防快照外注入的
  脏记录）；不是键准 keyAccuracy——keyAccuracy 只计按键正确率（见
  ADR-273），wordTypingRate 只计词组字符占总已输入字符的比率（本轮鉴别例
  锁定：单场 wordTypingRate 40.0%、keyAccuracy 90.0%，两值并存不互推）；
  不是逐周期平均打词率 avgWordTypingRate——avgWordTypingRate 是各场
  wordTypingRate 原值的均值（见 ADR-301），打词率列是单场原值；不是逐周期
  峰值打词率 peakWordTypingRate——peakWordTypingRate 是各场原值的最大值
  （见 ADR-321），打词率列是单场原值本身（本轮鉴别例锁定：单日两场
  wordTypingRate 40.0 与 60.0，平均 50.0、峰值 60.0，单场列为 40.0%
  与 60.0%）；既有十三列顺序、取值、行高、斑马纹、键准着色、右键复制、
  无记录占位均不动；Bridge / 快照 / 页面链路原样不动（`typingHistoryRecords`
  仍走页面下发的快照，组件不直绑桥接）。
- 既有断言同步演进：Phase 51 / 58 / 60 收口与 part1 的十三列表头顺序
  断言只覆盖既有十三列 id（子集仍有序），新增第十四列不破坏；Phase 106 /
  107 / 108 收口的表头注释精确列举断言（`test_header_comment_lists_thirteen_columns`）
  随第十四列同步演进为十四列列举（退格列仍在回改之后、打词率之前，顺序不变），
  与 Phase 103–108 收口“四十五指标”演进同款做法；Phase 100–108 收口的
  “最近成绩表十列”仅为文档措辞，不作断言，本轮不回头补，与 Phase 104/
  105/106/107/108 既定做法一致；新 part1 文件按十四列表头写成。
- 不选标顶次数 biaoDingCount 作本轮列：biaoDingCount 仍为后续候选，由后续
  轮次在 part1 立项时定夺；峰值击键 peakKeyStroke 与最短码长 peakCodeLength
  仍是派生量（见 ADR-363），不进新列。

## 实测验证（本轮逐项跑过，非推断）

- 新文件 `tests/test_phase109_part1_recent_results_word_typing_rate.py`：11/11 通过
  （含判别例、非法值、单场钳制、键准区分、趋势均值 / 峰值交叉核对、十四列表头
  顺序与架构提及断言；架构提及断言在 ADR-365 与 ARCHITECTURE.md 落地后转绿）。
- `tests/test_typing_history_gateway.py`：12/12 通过。
- 目标组合（Phase 50–109 part1 与收口共 119 个测试文件 + 网关，
  本轮实测口径）：1888/1888 通过（含 11 新测试；Phase 106/107/108 收口
  的表头注释精确列举断言已同步演进为十四列，见上）。
- 全量测试：4998 通过 / 28 失败 / 6 错误；非通过节点 29 项按节点 ID
  逐项比对，与 Phase 108-part1 全量失败节点集完全相同、全部落在 34 项
  基线内（新增失败 0；另有 5 个基线节点本次通过，属 ui_probe 环境抖动）；
  28 失败 + 6 错误 = 34 个事件对应 29 个节点，其中 5 个 ui_probe 节点
  在调用失败之外另有 teardown 错误事件，属同一既有环境性失败的不同上报
  形态；失败原因均为既有环境性失败（httpx InvalidURL 代理端口、QML
  真机装配），与本轮表格改动无关。
  （注：`test_scenario.py::test_every_scenario_passes` 本轮记为 FAILED，
  基线中同一节点记为 ERROR，属同一既有环境性失败的不同上报形态，
  非新增失败；用例总数较 Phase 108-part1 全量 +35，恰为 Phase 108-part2
  新增的 24 项收口测试与本轮新增的 11 项 part1 测试，且 35 项新测试全部
  通过——目标组合 1888/1888 已含其中。）
- `ruff check`：改动 `.py` 文件全部通过。
- `ruff format --check`：本轮新增的 part1 文件 1 处偏差已由 `ruff format` 修掉。
- `scripts/verify-framework.sh`：13 通过 / 14 警告 / 0 错误（与 Phase 108 相同）。
