# ADR-352: Phase 102 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

Phase 102-part1（ADR-351）已落地个人中心趋势图峰值正确字数系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `peakCorrectChars`——
周期内各场正确字数原值的最大值，取整 1 位小数；无有效场的周期为 0.0，不由
总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期正确字数
`correctChars`——`correctChars` 是各场正确字数原值的和（int，见 ADR-257），
峰值正确字数是各场正确字数的最高水平；与逐周期 `peakChars` 同款峰值口径（见 ADR-347），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值，与总量 `chars` 的守卫相同——总量亦用 `_safe_int` 累加（见 ADR-253），
0.0 不影响最大值——正确字数记 0 是派生值本身（单场全错或无字），与总量同款，见 ADR-257；
复用 Phase 101 已收集的各粒度 `correct_char_counts` 列表
（`daily_correct_char_counts` / `hourly_correct_char_counts` / `weekly_correct_char_counts` / `monthly_correct_char_counts`），
不新增收集、不新增 `_safe_int(r.get("charNum"))` / `_safe_int(r.get("wrongNum"))` 调用点（网关内两守卫调用仍各为十七处）；
新增 `_max_correct_chars` 辅助函数（置于 `_mean_correct_chars` 之后，与 `_max_chars` 同口径，仅字段不同）；
峰值恒 ≥ 平均正确字数、恒 ≤ 周期字数总量，
但不恒 ≤ 周期总量 `correctChars`——周期总量在周期级钳制一次
（max(总字数 − 总错字, 0)，见 ADR-257），峰值在单场级钳制后取最大；
脏数据（某场 wrongNum > charNum）下峰值可以大于总量（钳制测试锁定：
两场 charNum 5 / wrongNum 10 与 charNum 20 / wrongNum 5，单场正确字数 0 与 15，
峰值 15.0、周期总量 = 10）；干净数据
（每场 wrongNum ≤ charNum）下峰值恒 ≤ 总量（鉴别例锁定：
两天总正确字数同为 100，峰值 100.0 与 50.0 均 ≤ 100）；
趋势项键集恰四十四项；`ProfileTrendChart` 指标切换
补第四十二项“峰值正确字数”（轴上限 `max(5, ceil(max × 1.15))`、刻度一位小数、柱色主色）；
范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；`get_trend` docstring
顺手补全峰值正确字数一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 102 完成：门禁覆盖 ADR-351/352 各一篇、网关四粒度
四十四键与峰值正确字数最大值口径（含鉴别例 100.0 vs 50.0、非总正确字数、
非平均正确字数、非平均字数、非总耗时、非平均耗时、非平均击键、非平均修正次数、非峰值修正次数、守卫与 0 场不影响峰值、
峰值 ≥ 均值与峰值 ≤ 周期字数总量、单场钳制与周期总量钳制口径差异、
复用 `correct_char_counts` 收集与 `_max_correct_chars` 调用点为五处、`_safe_int` charNum 调用点仍为十七处、
wrongNum 守卫仍为十七处、backspaceCount 与 correctionCount 守卫仍为四处）、
单场正确字数派生源落库历史记录与分片快照（注册表 `history_key` 为 `charNum` 与 `wrongNum`、`slice_key` 为
`char_count` 与 `wrong_char_count`，`build_history_record` 含 `charNum` 与 `wrongNum`、`build_slice_stats` 含
`char_count` 与 `wrong_char_count`——逐周期 `peakCorrectChars` 只进趋势图，不进快照与明细载体，单场正确字数本身不落库，由
`charNum` 与 `wrongNum` 派生）、趋势图四十二指标顺序与峰值正确字数轴上限 /
刻度 / 柱标签 / 绘图值、其余四十一指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表单场字数的 `history_key` 仍为 `charNum`，`slice_key`
仍为 `char_count`，单场错字的 `history_key` 仍为 `wrongNum`，`slice_key`
仍为 `wrong_char_count`，本轮只读趋势展示，不给历史记录补字段；注册表 label
“字数”与“错字”不动——单场正确字数不是新口径，本轮不重复改；注册项无 unit
（Metric 默认空串），本收口不断言 unit。

编号说明：Phase 102 的 ADR 是连续的——351（part1），本收口为 352。

## 决策

- Phase 102 收口门禁（生产代码零改动）：新增
`tests/test_phase102_closure.py` 收口门禁——ADR-351/352 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、四十二指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 102 已收口完成（ADR-352）；
网关四粒度趋势项键集仍恰四十四项且 `peakCorrectChars` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天二十八柱同高
（字数 200、周期正确率 50.0、周期速度 100.0、最高速度 100.0、
总错误字数 100、正确字数 100、平均码长 2.00、平均打词率 50.0、峰值码长 1.50、
平均峰值码长 1.50、峰值速度 120.0、平均峰值速度 120.0、峰值击键 12.0、
平均峰值击键 12.0、平均击键 10.0、平均正确率 50.0、平均有效速度 50.0、峰值打词率 50.0、平均键准 80.0、平均修正次数 7.0、峰值修正次数 7.0、平均退格次数 7.0、
峰值退格次数 7.0、平均标顶次数 7.0、峰值标顶次数 7.0、平均错字 50.0、平均字数 100.0、峰值字数 100.0、平均正确字数 50.0），
场次 2 与 2、总击键数 20 与 20、总修正次数 14 与 14、总退格次数 14 与 14、总标顶次数 14 与 14、总耗时 160.0 与 160.0 随之相同，
`peakCorrectChars` 100.0 与 50.0 不再同高；不是总正确字数本身
（两天总正确字数同为 100，峰值正确字数 100.0 与 50.0 不同；第二天峰值 50.0 ≠ 总量 100，第一天峰值 100.0 恰好等于总量 100）；
不是平均正确字数本身
（两天平均正确字数同为 50.0，峰值正确字数 100.0 与 50.0 不同；峰值 ≥ 均值、峰值 ≤ 周期字数总量）；
不是平均耗时本身
（两天平均耗时同为 80.0，峰值正确字数 100.0 与 50.0 不同；0 场不影响峰值）；
不是平均击键本身
（两天平均击键同为 10.0，峰值正确字数 100.0 与 50.0 不同）；不是平均修正次数本身
（两天峰值正确字数 100.0 与 50.0、平均修正次数 7.0）；不是峰值修正次数本身
（两天峰值正确字数 100.0 与 50.0、峰值修正次数 7.0）；
无记录周期 `peakCorrectChars` 为 0.0；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值、0 场不影响峰值、
峰值取整 1 位小数；`_max_correct_chars([])` 为 0.0、[100.0, 100.0] 为 100.0、
[50.0, 50.0, 50.0, 50.0] 为 50.0、[10.0, 10.0, 11.0] 为 11.0、[0.0, 5.0] 为 5.0；
单场正确字数派生源落库历史记录（注册表 `history_key` 为 `charNum` 与 `wrongNum`、label“字数”与“错字”、无 unit、
`build_history_record` 键集里有 `charNum` 与 `wrongNum` 且无 `correctChars`——单场正确字数不落库，由
`charNum` 与 `wrongNum` 派生，分片快照 `slice_key` 为
`char_count` 与 `wrong_char_count` 故 `build_slice_stats` 含 `char_count` 与 `wrong_char_count`——逐周期峰值正确字数只进趋势图，
不进快照与明细载体，单场正确字数本身不进分片快照）；
趋势图四十二指标顺序与缺省字数原样不动（“峰值正确字数”仍为第四十二项）、峰值正确字数
轴上限仍为末位 else 分支 `max(5, ceil(max × 1.15))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 41 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("峰值正确字数")`、绘图值仍读逐周期 `peakCorrectChars`
原值、缺失以 0 兜底且在平均正确字数绘图值之后、无 `metricIndex === 41` 显式分支、
柱色仍用主色；其余四十一
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
峰值正确字数与平均正确字数与峰值字数与平均字数与峰值耗时与平均耗时与峰值标顶次数与平均标顶次数与平均退格次数与峰值退格次数与平均修正次数与峰值修正次数与峰值错误字数与平均错误字数与峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关复用
`correct_char_counts` 收集列表与新增 `_max_correct_chars` 辅助函数
（`self._safe_int(r.get("charNum"))` 十七处，摘要五处加四粒度各三处——一处
`chars` 累加、一处 `char_counts` 收集、一处 `correct_char_counts` 收集；
`self._safe_int(r.get("wrongNum"))` 十七处，摘要五处加四粒度各三处——一处
`correct_char_counts` 收集、一处 `errors` 累加、一处 `error_counts` 收集；
`_max_correct_chars(` 五处，定义一处加四粒度调用四处；
`"peakCorrectChars": self._max_correct_chars(` 四处；`_mean_correct_chars(` 仍为五处，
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
不动、`peakCorrectChars` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 102 的 ADR 是连续的——351（part1），本收口为 352。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakCorrectChars` 仍为各场正确字数原值的最大值，
取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入峰值、0 场不影响峰值口径均不动；不把总正确字数或平均正确字数或平均耗时或平均击键或平均修正次数或峰值修正次数当成本键，不由总耗时 /
总击键数反推；不把单场级钳制后的峰值改成周期级钳制后的总量。
- 不改键名与键集：趋势项键集仍恰四十四项，`peakCorrectChars` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `charNum` 与 `wrongNum`，`slice_key`
仍为 `char_count` 与 `wrong_char_count`。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第四十二项仍为
“峰值正确字数”，四十二指标顺序与四十四项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的峰值正确字数项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设峰值正确字数列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `peakCorrectChars` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase102_closure.py` 24 项全过；目标组合
（Phase 102 part1 与收口 + Phase 101 part1 与收口 + Phase 100 part1 与收口 + Phase 99 part1 与收口 +
Phase 98 part1 与收口 + Phase 97 part1 与收口 + Phase 96 part1 与收口 + Phase 95 part1 与收口 +
Phase 94 part1 与收口 + Phase 93 part1 与收口 + Phase 92 part1 与收口 + Phase 91 part1 与收口 +
`test_typing_history_gateway.py`）412 项全过
（11 + 24 + 11 + 24 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 12）；
更广目标组合（Phase 50–102 part1 与收口 + `test_typing_history_gateway.py`，另因
`test_phase10*` 通配附带扫入 4 个 Phase 10 旧文件共 23 测试）1860 项全过
（注：Phase 102-part1 的更广组合 1836 项为同一口径；本轮 1836 + 24 项新收口 = 1860，口径一致）；
新文件 ruff check / format 通过；仓库级全量 `ruff check . --select E402` 仍为 4 处既有
（docs/examples/ott-sdk-mini-client/main.py 1 处与
src/backend/integration/ott_federation_provider.py 1 处与
src/backend/integration/ott_rule_interpreter.py 2 处，均为 sys.path 插入后导入，未改动文件，HEAD 同数，与本轮无关；
本轮新文件在仓库级全量 ruff check 输出中 0 命中）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：第一轮 4782 通过 / 26 失败 / 3 错误；第二轮 4782 通过 / 26 失败 / 3 错误；第三轮复核亦为 4782 通过 / 26 失败 / 3 错误，
三轮计数与失败节点集完全一致；失败节点 29 项逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败节点为 0
（本轮基线 34 项中有 5 项通过——test_isolation.py::test_app_scenarios_are_sandboxed、
test_isolation.py::test_scenario_subprocess_env_is_sandboxed、
test_qml_smoke.py::test_no_unexpected_warnings、
test_scenario.py::test_scenario_engine_reports_failures_selfcheck、
test_scenario.py::test_scenarios_are_free_of_qml_noise，均为 ui_probe 环境敏感节点，属既有环境抖动）；
用例总数较 Phase 102-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 102 收口完成；至此，个人中心趋势图四十二指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
