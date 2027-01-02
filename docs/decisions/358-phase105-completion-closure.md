# ADR-358: Phase 105 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 105-part1（ADR-357）已落地个人中心趋势图总击键总数系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `totalKeyStrokeCount`——
周期内各场 `keyStrokeCount` 原值之和，取整 1 位小数；无有效场的周期为 0.0，不由
总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总击键数
`keyStrokes`——`keyStrokes` 是各场 `keyStroke` 速率原值的和（int，见 ADR-283），
总击键总数是周期内各场击键总数的总量；与逐周期 `correctChars` 同款总量口径（见 ADR-257），仅字段不同；也不是平均击键本身——平均击键是周期内各场击键速率原值的均值（键/秒，见 ADR-336），
总击键总数是周期内各场击键总数原值之和（次）；也不是平均击键总数本身——平均击键总数是同一批原值的均值（见 ADR-353），
总量是同一批原值之和；也不是峰值击键总数本身——峰值击键总数是同一批原值的最大值（见 ADR-355），
总量是同一批原值之和；也不是总量 `chars`——`chars` 是各场字数原值之和（见 ADR-253），
总量口径相同、字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入总量，与总量 `chars` 同款守卫，见 ADR-253；
0.0 计入总量——`keyStrokeCount` 记 0 是落库值本身（无击键场）与旧记录缺失的归一值，与总量同款，见 ADR-253；
旧记录（Phase 105 前落库）无此键，归一为 0 不影响总量，见 ADR-357；
复用 Phase 103 已收集的各粒度 `key_stroke_counts` 列表，不新增收集、不新增
`_safe_int(r.get("keyStrokeCount"))` 调用点；
新增 `_total_key_stroke_count` 辅助函数（置于 `_max_key_stroke_count` 之后，与 `_max_correct_chars` 同款字段、不同聚合，仅聚合不同）；
总量恒 = 平均击键总数 × 场次（取整 1 位小数后至多差 0.05 × 场次）、恒 ≥ 峰值击键总数；
单场击键总数由历史记录直接落库的 `keyStrokeCount` 原值直读——Phase 103 已补数据缺口：
注册表“键数”指标 `history_key` 为 `"keyStrokeCount"`（`slice_key` 仍为 `key_stroke_count`），
`_normalize_record` 白名单已补 `keyStrokeCount`；
趋势项键集恰四十七项；`ProfileTrendChart` 指标切换
补第四十五项“总击键总数”（轴上限 `max(5, ceil(max × 1.15))`、刻度一位小数、柱色主色）；
范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；`get_trend` docstring
顺手补全总击键总数一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 105 完成：门禁覆盖 ADR-357/358 各一篇、网关四粒度
四十七键与总击键总数总量口径（含鉴别例 400.0 vs 800.0、非总击键数、
非平均击键、非平均耗时、非平均修正次数、非平均击键总数、非峰值击键总数、守卫与 0 场计入总量、
总量 = 平均击键总数 × 场次与总量 ≥ 峰值、单场钳制总量 25.0 与全负场总量 0.0（≠ 未钳制总量 -15.0）的区分、
新增 `_total_key_stroke_count` 调用点为五处、复用 `key_stroke_counts` 收集与 `_mean_key_stroke_count` 与 `_max_key_stroke_count` 调用点仍为五处、`_safe_int` keyStrokeCount 调用点仍为四处、`_safe_int` charNum 调用点仍为十七处、
wrongNum 守卫仍为十七处、backspaceCount 与 correctionCount 守卫仍为四处）、
单场击键总数落库历史记录与分片快照（注册表 `history_key` 为 `keyStrokeCount`、`slice_key` 为
`key_stroke_count`，`build_history_record` 含 `keyStrokeCount`、`build_slice_stats` 含
`key_stroke_count`——逐周期 `avgKeyStrokeCount` 与 `peakKeyStrokeCount` 与 `totalKeyStrokeCount` 只进趋势图，不进快照与明细载体，单场击键总数本身进分片快照与历史记录）、趋势图四十五指标顺序与总击键总数轴上限 /
刻度 / 柱标签 / 绘图值、其余四十四指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表“键数”指标的 `history_key` 在 Phase 103 已由 `None` 改为 `keyStrokeCount`、`slice_key`
仍为 `key_stroke_count`，注册表 label
“键数”不动——单场击键总数不是新口径，Phase 103 只补落库缺口，本收口只断言落库口径不变；注册项无 unit
（Metric 默认空串），本收口不断言 unit。

编号说明：Phase 105 的 ADR 是连续的——357（part1），本收口为 358。

## 决策

- Phase 105 收口门禁（生产代码零改动）：新增
`tests/test_phase105_closure.py` 收口门禁——ADR-357/358 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、四十五指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 105 已收口完成（ADR-358）；
网关四粒度趋势项键集仍恰四十七项且 `totalKeyStrokeCount` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天三十五柱同高
（周期正确率 50.0、周期速度 100.0、最高速度 100.0、
平均码长 2.00、平均打词率 50.0、峰值码长 1.50、
平均峰值码长 1.50、峰值速度 120.0、平均峰值速度 120.0、峰值击键 12.0、
平均峰值击键 12.0、平均击键 10.0、平均正确率 50.0、平均有效速度 50.0、峰值打词率 50.0、平均键准 80.0、平均修正次数 7.0、峰值修正次数 7.0、平均退格次数 7.0、
峰值退格次数 7.0、平均标顶次数 7.0、峰值标顶次数 7.0、平均错字 50.0、峰值错字 50.0、平均字数 100.0、峰值字数 100.0、平均正确字数 50.0、峰值正确字数 50.0、平均击键总数 200.0、峰值击键总数 300.0、峰值正确率 50.0、峰值键准 80.0、峰值有效速度 50.0），
场次 2 与 4、字数 200 与 400、总错误字数 100 与 200、总正确字数 100 与 200、总耗时 160.0 与 320.0、总击键数 20 与 40、总修正次数 14 与 28、总退格次数 14 与 28、总标顶次数 14 与 28 随场次不同而不同，
`totalKeyStrokeCount` 400.0 与 800.0 不再同高；不是总击键数本身
（两天总击键数 20 与 40，总击键总数 400.0 与 800.0 不同；总量恒 = 平均击键总数 × 场次、总量恒 ≥ 峰值击键总数）；
不是平均耗时本身
（两天平均耗时同为 80.0，总击键总数 400.0 与 800.0 不同；0 场计入总量）；
不是平均击键本身
（两天平均击键同为 10.0，总击键总数 400.0 与 800.0 不同）；不是平均修正次数本身
（两天总击键总数 400.0 与 800.0、平均修正次数 7.0）；不是平均击键总数本身
（两天平均击键总数同为 200.0，总击键总数 400.0 与 800.0 不同）；不是峰值击键总数本身
（两天峰值击键总数同为 300.0，总击键总数 400.0 与 800.0 不同）；
无记录周期 `totalKeyStrokeCount` 为 0.0；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入总量、0 场计入总量、
总量取整 1 位小数；单场钳制例：两场 `keyStrokeCount` -5 与 25，
钳制后总量 25.0、不等于未钳制总量 20.0；两场 -5 与 -10，钳制后总量 0.0、不等于未钳制总量 -15.0；`_total_key_stroke_count([])` 为 0.0、[300.0, 100.0] 为 400.0、
[50.0, 50.0, 50.0] 为 150.0、[10.0, 10.0, 11.0] 为 31.0、[0.0, 5.0] 为 5.0；
单场击键总数落库历史记录（注册表 `history_key` 为 `keyStrokeCount`、label“键数”、无 unit、
`build_history_record` 键集里有 `keyStrokeCount` 且无 `avgKeyStrokeCount` 与 `peakKeyStrokeCount` 与 `totalKeyStrokeCount`——逐周期总击键总数只进趋势图，
分片快照 `slice_key` 为 `key_stroke_count` 故 `build_slice_stats` 含 `key_stroke_count`——单场击键总数进分片快照与历史记录）；
趋势图四十五指标顺序与缺省字数原样不动（“总击键总数”仍为第四十五项）、总击键总数
轴上限仍为末位 else 分支 `max(5, ceil(max × 1.15))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 44 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("总击键总数")`、绘图值仍读逐周期 `totalKeyStrokeCount`
原值、缺失以 0 兜底且在峰值击键总数绘图值之后、无 `metricIndex === 44` 显式分支、
柱色仍用主色；其余四十四
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
总击键总数与峰值击键总数与平均击键总数与峰值正确字数与平均正确字数与峰值字数与平均字数与峰值耗时与平均耗时与峰值标顶次数与平均标顶次数与平均退格次数与峰值退格次数与平均修正次数与峰值修正次数与峰值错误字数与平均错误字数与峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关复用
`key_stroke_counts` 收集列表与新增 `_total_key_stroke_count` 辅助函数
（`self._safe_int(r.get("keyStrokeCount"))` 四处，四粒度各一处——收集；
`self._safe_int(r.get("charNum"))` 十七处，摘要五处加四粒度各三处——一处
`chars` 累加、一处 `char_counts` 收集、一处 `correct_char_counts` 收集；
`self._safe_int(r.get("wrongNum"))` 十七处，摘要五处加四粒度各三处——一处
`correct_char_counts` 收集、一处 `errors` 累加、一处 `error_counts` 收集；
`_total_key_stroke_count(` 五处，定义一处加四粒度调用四处；
`"totalKeyStrokeCount": self._total_key_stroke_count(` 四处；`_max_key_stroke_count(` 仍为五处，
`"peakKeyStrokeCount": self._max_key_stroke_count(` 仍为四处；`_mean_key_stroke_count(` 仍为五处，
`"avgKeyStrokeCount": self._mean_key_stroke_count(` 仍为四处；`_max_correct_chars(` 仍为五处，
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
不动、`avgKeyStrokeCount` 与 `peakKeyStrokeCount` 与 `totalKeyStrokeCount` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 105 的 ADR 是连续的——357（part1），本收口为 358。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`totalKeyStrokeCount` 仍为各场 `keyStrokeCount` 原值之和，
取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入总量、0 场计入总量口径均不动；不把总击键数或平均击键或平均耗时或平均修正次数或平均击键总数或峰值击键总数当成本键，不由总耗时 /
总击键数反推；不把单场级钳制后的总量改成峰值。
- 不改键名与键集：趋势项键集仍恰四十七项，`totalKeyStrokeCount` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `keyStrokeCount`，`slice_key`
仍为 `key_stroke_count`。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第四十五项仍为
“总击键总数”，四十五指标顺序与四十七项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的总击键总数项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设总击键总数列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `totalKeyStrokeCount` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase105_closure.py` 24 项全过；目标组合
（Phase 91–105 part1 与收口 + `test_typing_history_gateway.py` +
`test_metrics_registry.py`，另因 `test_phase10*` 通配附带扫入 4 个 Phase 10
旧文件共 23 测试）545 项全过
（纯目标口径 522 = Phase 105-part1 目标组合 498 + 24 项新收口）；
更广目标组合（Phase 50–105 part1 与收口 + `test_typing_history_gateway.py`，同口径附带扫入 Phase 10
旧文件）1965 项全过
（注：Phase 105-part1 的更广组合 1941 项为同一口径；本轮 1941 + 24 项新收口 = 1965，口径一致）；
新文件 ruff check / format 通过（format 由 `ruff format` 修掉 1 处新文件格式偏差）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项
比对：本轮 4882 通过 / 28 失败 / 6 错误；失败节点 34 项逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败节点为 0
（本轮基线 34 项全部失败——与 Phase 105-part1 全量 29 个失败节点相比无新增，
失败原因均为既有环境性失败 httpx InvalidURL 代理端口与 QML 真机装配；
part1 口径全量（收口测试 deselected）为 4858 通过 / 28 失败 / 6 错误，
与含收口轮次的失败节点集逐项相同）；
用例总数较 Phase 105-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 105 收口完成；至此，个人中心趋势图四十五指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
