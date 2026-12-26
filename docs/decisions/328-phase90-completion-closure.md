# ADR-328: Phase 90 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

Phase 90-part1（ADR-327）已落地个人中心趋势图峰值错误字数系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `peakErrorChars`——
周期内各场 wrongNum 原值的最大值，取整 1 位小数；无有效场的周期为 0.0，不由
字数、总错误字数或平均错误字数反推，不是逐周期错误字 `errorChars`——`errorChars`
是各场 wrongNum 原值的和（见 ADR-253），峰值错误字数是各场错误字数的
最坏水平；也不是平均错误字数本身——平均错误字数是周期内各场原值的均值，
峰值错误字数是周期内各场原值的最大值；与逐周期 `peakKeyStroke` 同款峰值口径
（见 ADR-307），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0，与总错误字数同款守卫，
见 ADR-253；0.0 不影响最大值——wrongNum 记 0 是落库值本身（未错字的场），与平均错误字数同款，
见 ADR-325；字数为 0 的场仍计入——错误字数收集无字数守卫，与总错误字数同款收集，
见 ADR-253，与打词率守卫不同，见 ADR-301；峰值恒不大于总量、恒不小于均值——
峰值、均值与总量由同一组原值算出；复用 Phase 89 已收集的各粒度 `error_counts`
收集列表，不新增收集、不新增 `_safe_int` 调用点（`self._safe_int(r.get("wrongNum"))`
仍为十三处，四粒度趋势各三处加 `get_summary` 一处）；
单场 wrongNum 由历史记录直接落库（注册表 `history_key` 为
`wrongNum` 的“错字”指标，见 `metrics.py`），网关内直接读原值，不由
`charNum` / `wrongNum` 派生比值；趋势项键集恰三十二项；`ProfileTrendChart` 指标切换
补第三十项“峰值错字”（轴上限 `max(5, ceil(max × 1.15))`、刻度一位
小数、柱色主色）；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 /
页面零改动；`get_trend` docstring 顺手补全峰值错误字数一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 90 完成：门禁覆盖 ADR-327/328 各一篇、网关四粒度
三十二键与峰值错误字数最大值口径（含鉴别例 50.0 vs 90.0、非总错误字数、
非平均错误字数、守卫与 0.0 不影响最大值与字数为 0 的场仍计入、峰值 ≤ 总量
且 ≥ 均值、复用 `error_counts` 不新增 `_safe_int` 调用点）、
单场错误字数落库历史记录与分片快照（与单场正确率不落库不同；与键准不同，
错字的 `slice_key` 为 `wrong_char_count`，故分片快照含该键而不含 `wrongNum`）、
趋势图三十指标顺序与峰值错字轴上限 / 刻度 / 柱标签 / 绘图值、其余二十九指标原样不动、
快照下发链路与统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩
文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表错字的 `history_key` 仍为 `wrongNum`，`slice_key`
仍为 `wrong_char_count`，本轮只读趋势展示，不给历史记录补字段；注册表 label
“错字”不动——单场错误字数不是新口径，本轮不重复改。

## 决策

- Phase 90 收口门禁（生产代码零改动）：新增
`tests/test_phase90_closure.py` 收口门禁——ADR-327/328 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、三十指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 90 已收口完成（ADR-328）；
网关四粒度趋势项键集仍恰三十二项且 `peakErrorChars` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天二十三柱同高
（字数 200、总耗时 200.0、周期正确率 50.0、周期速度 100.0、最高速度 100.0、
总错误字数 100、平均错误字数 50.0、平均码长 2.00、平均打词率 50.0、峰值码长 1.50、
平均峰值码长 1.50、峰值速度 120.0、峰值击键 12.0、平均峰值击键 12.0、平均击键 10.0、
平均正确率 50.0、平均有效速度 50.0、峰值有效速度 50.0、峰值正确率 50.0、
峰值打词率 50.0、平均键准 80.0、峰值键准 100.0、场次 2 与 2），`peakErrorChars`
50.0 与 90.0 不再同高；不是总错误字数
（两天总错误字数同为 100，峰值错误字数 50.0 与 90.0 不同；峰值恒 ≤ 总量）；
不是平均错误字数本身
（两天平均错误字数同为 50.0，峰值错误字数 50.0 与 90.0 不同；峰值恒 ≥ 均值）；
无记录周期 `peakErrorChars` 为 0.0；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0、0.0 不影响最大值、字数为 0 的场仍计入、
峰值取整 1 位小数；`_max_error_chars([])` 为 0.0、[50.0, 0.0, 10.0] 为 50.0、
[10.0, 10.0, 11.0] 为 11.0、[25.0, 25.0, 25.0, 25.0] 为 25.0；单场错误字数落库
历史记录（注册表 `history_key` 为 `wrongNum`、label“错字”、单位“”（计数无单位）、
`build_history_record` 键集里有 `wrongNum`，分片快照 `slice_key` 为
`wrong_char_count` 故 `build_slice_stats` 含该键而不含 `wrongNum`——与键准不同，
键准的 `slice_key` 为 `keyAccuracy`；逐周期峰值错误字数只进趋势图，
不进快照与明细载体）；趋势图三十指标
顺序与缺省字数原样不动（“峰值错字”仍为第三十项）、峰值错字
轴上限仍为末位 else 分支 `max(5, ceil(max × 1.15))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 29 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("峰值错字")`、绘图值仍读逐周期 `peakErrorChars`
原值、缺失以 0 兜底且在平均错字绘图值之后、无 `metricIndex === 29` 显式分支、
柱色仍用主色；其余二十九
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
峰值错误字数与平均错误字数与峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关各粒度复用
`error_counts` 收集列表，不新增收集、不新增 `_safe_int` 调用点
（`self._safe_int(r.get("wrongNum"))` 仍为十三处）；快照下发链路（组件不直绑
桥接趋势属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走趋势指标；统计卡片十二卡与
最近成绩表十列原样不动；设置页按日趋势（`build_daily_totals`）一行
不动、`peakErrorChars` 与 `wrongNum` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 90 的 ADR 是连续的——327（part1），本收口为 328。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakErrorChars` 仍为各场 wrongNum 原值的最大值，
取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0、0.0 不影响最大值、字数为 0 的场
仍计入口径均不动；不把总错误字数或平均错误字数当成本键，不由总字数 /
总击键数反推。
- 不改键名与键集：趋势项键集仍恰三十二项，`peakErrorChars` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `wrongNum`，`slice_key` 仍为 `wrong_char_count`。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第三十项仍为
“峰值错字”，三十指标顺序与三十二项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的峰值错字项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设峰值错字列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `peakErrorChars` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase90_closure.py` 23 项全过；目标组合
（Phase 90 part1 与收口 + Phase 89 part1 与收口 + `test_typing_history_gateway.py`）78 项全过；
更广目标组合（Phase 50–90 part1 与收口 + gateway，glob
`tests/test_phase[5-8]*.py` 加 `tests/test_phase90*.py`）1359 项全过
（注：`tests/test_phase[5-9]*.py` 会误含 Phase 9 的 5 个文件共 78 项，
本轮按与 ADR-326 同口径的 [5-8] 加 phase90 集合重数，1437 的那个
数字含 Phase 9 文件，不沿用）；
新文件 ruff check / format 通过；仓库级全量
`check` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py` 与
`src/backend/integration/ott_federation_provider.py` 与
`src/backend/integration/ott_rule_interpreter.py`，未改动文件，既有，与本轮无关）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4382 通过 / 26 失败 / 3 错误，失败与错误节点按节点 ID 去重
29 项全部落在基线 fail_after_ids_norm.txt 的 34 个节点之内，新增失败节点为 0（用例总数较
Phase 90-part1 全量 +23，恰为本轮新增的 23 项收口测试且全部通过）；
5 个基线节点本轮通过（`test_app_scenarios_are_sandboxed`、
`test_scenario_subprocess_env_is_sandboxed`、
`test_no_unexpected_warnings`、
`test_scenario_engine_reports_failures_selfcheck`、
`test_scenarios_are_free_of_qml_noise`），属既有环境性波动，与
ADR-326/327 记述的反向波动同类；`test_every_scenario_passes` 本轮为
FAILED（基线中为 ERROR，`no_proxy` 含 `[::1]` 触发
`httpx.InvalidURL`（`Invalid port: ':1]'`），既有环境性失败，见 ADR-315）。

## 后续

- Phase 90 收口完成；至此，个人中心趋势图三十指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
