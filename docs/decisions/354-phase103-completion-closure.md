# ADR-354: Phase 103 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 103-part1（ADR-353）已落地个人中心趋势图平均单场击键总数系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `avgKeyStrokeCount`——
周期内各场 `keyStrokeCount` 原值的均值，取整 1 位小数；无有效场的周期为 0.0，不由
总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场 `keyStroke` 速率原值的和（int，见 ADR-283），
平均单场击键总数是各场击键总数的典型水平；与逐周期 `avgCorrectChars` 同款均值口径（见 ADR-349），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值，与平均修正次数同款守卫，见 ADR-329；
0 计入均值——`keyStrokeCount` 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，与总量同款，见 ADR-253；
旧记录（Phase 103 前落库）无此键，归一为 0 计入均值，会拉低新旧记录混合周期的均值，见 ADR-353；
新增各粒度 `key_stroke_counts` 收集列表，不新增
`_safe_int(r.get("charNum"))` / `_safe_int(r.get("wrongNum"))` 之外的守卫种类；
新增 `_mean_key_stroke_count` 辅助函数（置于 `_mean_correct_chars` 之后，与 `_mean_correct_chars` 同口径，仅字段不同）；
均值 × 场次恒等于单场击键总数之和（取整 1 位小数后至多差 0.05 × 场次）；
单场击键总数由历史记录直接落库的 `keyStrokeCount` 原值直读——本轮先补数据缺口：
注册表“键数”指标 `history_key` 由 `None` 改为 `"keyStrokeCount"`（`slice_key` 仍为 `key_stroke_count`），
`_normalize_record` 白名单补 `keyStrokeCount`；
趋势项键集恰四十五项；`ProfileTrendChart` 指标切换
补第四十三项“平均击键总数”（轴上限 `max(5, ceil(max × 1.15))`、刻度一位小数、柱色主色）；
范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；`get_trend` docstring
顺手补全平均击键总数一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 103 完成：门禁覆盖 ADR-353/354 各一篇、网关四粒度
四十五键与平均单场击键总数均值口径（含鉴别例 200.0 vs 150.0、非总击键数、
非平均击键、非平均耗时、非平均修正次数、非峰值修正次数、守卫与 0 场拉低均值、
均值 ≤ 总量与均值 × 场次 = 单场击键总数之和、单场钳制均值 12.5 与未钳制均值 10.0 的区分、
新增 `key_stroke_counts` 收集与 `_mean_key_stroke_count` 调用点为五处、`_safe_int` keyStrokeCount 调用点为四处、`_safe_int` charNum 调用点仍为十七处、
wrongNum 守卫仍为十七处、backspaceCount 与 correctionCount 守卫仍为四处）、
单场击键总数落库历史记录与分片快照（注册表 `history_key` 为 `keyStrokeCount`、`slice_key` 为
`key_stroke_count`，`build_history_record` 含 `keyStrokeCount`、`build_slice_stats` 含
`key_stroke_count`——逐周期 `avgKeyStrokeCount` 只进趋势图，不进快照与明细载体，单场击键总数本身进分片快照与历史记录）、趋势图四十三指标顺序与平均击键总数轴上限 /
刻度 / 柱标签 / 绘图值、其余四十二指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表“键数”指标的 `history_key` 本轮由 `None` 改为 `keyStrokeCount`、`slice_key`
仍为 `key_stroke_count`，注册表 label
“键数”不动——单场击键总数不是新口径，本轮只补落库缺口；注册项无 unit
（Metric 默认空串），本收口不断言 unit。

编号说明：Phase 103 的 ADR 是连续的——353（part1），本收口为 354。

## 决策

- Phase 103 收口门禁（生产代码零改动）：新增
`tests/test_phase103_closure.py` 收口门禁——ADR-353/354 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、四十三指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 103 已收口完成（ADR-354）；
网关四粒度趋势项键集仍恰四十五项且 `avgKeyStrokeCount` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天四十二柱同高
（字数 200、周期正确率 50.0、周期速度 100.0、最高速度 100.0、
总错误字数 100、正确字数 100、平均码长 2.00、平均打词率 50.0、峰值码长 1.50、
平均峰值码长 1.50、峰值速度 120.0、平均峰值速度 120.0、峰值击键 12.0、
平均峰值击键 12.0、平均击键 10.0、平均正确率 50.0、平均有效速度 50.0、峰值打词率 50.0、平均键准 80.0、平均修正次数 7.0、峰值修正次数 7.0、平均退格次数 7.0、
峰值退格次数 7.0、平均标顶次数 7.0、峰值标顶次数 7.0、平均错字 50.0、峰值错字 50.0、平均字数 100.0、峰值字数 100.0、平均正确字数 50.0、峰值正确字数 50.0、峰值正确率 50.0、峰值键准 80.0、峰值有效速度 50.0），
场次 2 与 2、总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0 随之相同，
`avgKeyStrokeCount` 200.0 与 150.0 不再同高；不是总正确字数本身
（两天总正确字数同为 100，平均击键总数 200.0 与 150.0 不同）；
不是总击键数本身
（两天总击键数同为 20，平均击键总数 200.0 与 150.0 不同；均值 × 场次恒等于单场击键总数之和 400 与 300）；
不是平均耗时本身
（两天平均耗时同为 80.0，平均击键总数 200.0 与 150.0 不同；0 场拉低均值）；
不是平均击键本身
（两天平均击键同为 10.0，平均击键总数 200.0 与 150.0 不同）；不是平均修正次数本身
（两天平均击键总数 200.0 与 150.0、平均修正次数 7.0）；不是峰值修正次数本身
（两天平均击键总数 200.0 与 150.0、峰值修正次数 7.0）；
无记录周期 `avgKeyStrokeCount` 为 0.0；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值、0 场拉低均值、
均值取整 1 位小数；单场钳制例：两场 `keyStrokeCount` -5 与 25，
钳制后均值 12.5、不等于未钳制均值 10.0；`_mean_key_stroke_count([])` 为 0.0、[300.0, 100.0] 为 200.0、
[50.0, 50.0, 50.0] 为 50.0、[10.0, 10.0, 11.0] 为 10.3、[0.0, 5.0] 为 2.5；
单场击键总数落库历史记录（注册表 `history_key` 为 `keyStrokeCount`、label“键数”、无 unit、
`build_history_record` 键集里有 `keyStrokeCount` 且无 `avgKeyStrokeCount`——逐周期平均击键总数只进趋势图，
分片快照 `slice_key` 为 `key_stroke_count` 故 `build_slice_stats` 含 `key_stroke_count`——单场击键总数进分片快照与历史记录）；
趋势图四十三指标顺序与缺省字数原样不动（“平均击键总数”仍为第四十三项）、平均击键总数
轴上限仍为末位 else 分支 `max(5, ceil(max × 1.15))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 42 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("平均击键总数")`、绘图值仍读逐周期 `avgKeyStrokeCount`
原值、缺失以 0 兜底且在峰值正确字数绘图值之后、无 `metricIndex === 42` 显式分支、
柱色仍用主色；其余四十二
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
平均击键总数与峰值正确字数与平均正确字数与峰值字数与平均字数与峰值耗时与平均耗时与峰值标顶次数与平均标顶次数与平均退格次数与峰值退格次数与平均修正次数与峰值修正次数与峰值错误字数与平均错误字数与峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关新增
`key_stroke_counts` 收集列表与新增 `_mean_key_stroke_count` 辅助函数
（`self._safe_int(r.get("keyStrokeCount"))` 四处，四粒度各一处——收集；
`self._safe_int(r.get("charNum"))` 十七处，摘要五处加四粒度各三处——一处
`chars` 累加、一处 `char_counts` 收集、一处 `correct_char_counts` 收集；
`self._safe_int(r.get("wrongNum"))` 十七处，摘要五处加四粒度各三处——一处
`correct_char_counts` 收集、一处 `errors` 累加、一处 `error_counts` 收集；
`_mean_key_stroke_count(` 五处，定义一处加四粒度调用四处；
`"avgKeyStrokeCount": self._mean_key_stroke_count(` 四处；`_max_correct_chars(` 仍为五处，
`"peakCorrectChars": self._max_correct_chars(` 仍为四处；`_mean_correct_chars(` 仍为五处，
`"avgCorrectChars": self._mean_correct_chars(` 仍为四处；`_max_chars(` 仍为五处，
`"peakChars": self._max_chars(` 仍为四处；`_mean_chars(` 仍为五处，
`"avgChars": self._mean_chars(` 仍为四处；`_max_time(` 仍为五处，
`"peakTime": self._max_time(` 仍为四处；`_mean_time(` 仍为五处，
`"avgTime": self._mean_time(` 仍为四处；`_max_biao_dings(` 仍为五处，
`"peakBiaoDings": self._max_biao_dings(` 仍为四处；`_max_backspaces(` 仍为五处，
`_mean_backspaces(` 仍为五处），backspaceCount 守卫仍为四处，
correctionCount 守卫仍为四处，
`_safe_time_seconds` 守卫仍为八处；
快照下发链路（组件不直绑
桥接趋势属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走趋势指标；统计卡片十二卡与
最近成绩表十列原样不动；设置页按日趋势（`build_daily_totals`）一行
不动、`avgKeyStrokeCount` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 103 的 ADR 是连续的——353（part1），本收口为 354。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`avgKeyStrokeCount` 仍为各场 `keyStrokeCount` 原值的均值，
取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入均值、0 场拉低均值口径均不动；不把总击键数或平均击键或平均耗时或平均修正次数或峰值修正次数当成本键，不由总耗时 /
总击键数反推；不把单场级钳制后的均值改成总量。
- 不改键名与键集：趋势项键集仍恰四十五项，`avgKeyStrokeCount` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `keyStrokeCount`，`slice_key`
仍为 `key_stroke_count`。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第四十三项仍为
“平均击键总数”，四十三指标顺序与四十五项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的平均击键总数项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设平均击键总数列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `avgKeyStrokeCount` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase103_closure.py` 24 项全过；目标组合
（Phase 103 part1 与收口 + Phase 102 part1 与收口 + Phase 101 part1 与收口 + Phase 100 part1 与收口 +
Phase 99 part1 与收口 + Phase 98 part1 与收口 + Phase 97 part1 与收口 + Phase 96 part1 与收口 +
Phase 95 part1 与收口 + Phase 94 part1 与收口 + Phase 93 part1 与收口 + Phase 92 part1 与收口 + Phase 91 part1 与收口 +
`test_typing_history_gateway.py` + `test_metrics_registry.py`）452 项全过
（11 + 24 + 11 + 24 + 11 + 24 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 12 + 5）；
更广目标组合（Phase 50–103 part1 与收口 + `test_typing_history_gateway.py`，另因
`test_phase5*`–`test_phase10*` 通配附带扫入旧文件）1895 项全过
（注：Phase 103-part1 的更广组合 1871 项为同一口径；本轮 1871 + 24 项新收口 = 1895，口径一致）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项
比对：本轮 4817 通过 / 26 失败 / 3 错误；失败节点 29 项逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败节点为 0
（本轮基线 34 项中有 5 项通过——test_isolation.py::test_app_scenarios_are_sandboxed、
test_isolation.py::test_scenario_subprocess_env_is_sandboxed、
test_qml_smoke.py::test_no_unexpected_warnings、
test_scenario.py::test_scenario_engine_reports_failures_selfcheck、
test_scenario.py::test_scenarios_are_free_of_qml_noise，均为 ui_probe 环境敏感节点，属既有环境抖动）；
用例总数较 Phase 103-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。
part1 口径全量两轮均为 4793 通过 / 26 失败 / 3 错误，失败节点集与本轮一致。

## 后续

- Phase 103 收口完成；至此，个人中心趋势图四十三指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
