# ADR-336: Phase 94 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

Phase 94-part1（ADR-335）已落地个人中心趋势图峰值退格次数系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `peakBackspaces`——
周期内各场 backspaceCount 原值的最大值，取整 1 位小数；无有效场的周期为 0.0，不由
字数、总击键数、总修正次数、总退格次数或平均退格次数反推，不是逐周期总退格次数 `backspaces`——`backspaces`
是各场 backspaceCount 原值的和（见 ADR-295），
峰值退格次数是各场退格次数的最坏水平；也不是平均退格次数本身——
平均退格次数是周期内各场 backspaceCount 原值的均值，
峰值退格次数是周期内各场 backspaceCount 原值的最大值；与逐周期 `peakCorrections`
同款峰值口径（见 ADR-331），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0
不影响最大值，与总量 `backspaces` 的 `isinstance ≥ 0` 守卫不同——总量跳过非法场，
峰值计入钳制后的 0；0 不影响最大值——backspaceCount 记 0 是落库值本身（未按退格键的场），
与峰值修正同款，见 ADR-331；与平均退格次数守卫同款，见 ADR-333；
与平均退格次数守卫有一处不同：0 场拉低均值（见 ADR-333），
不拉低峰值；峰值 ≥ 均值、峰值 ≤ 总量（单场全为 0 的周期除外，峰值 0.0 ≤ 总量 0）；
复用 Phase 93 已收集的各粒度 `*_backspace_counts` 收集列表，
不新增收集、不新增 `_safe_int` 调用点；新增 `_max_backspaces` 辅助函数；
单场 backspaceCount 由历史记录直接落库（注册表 `history_key` 为
`backspaceCount` 的“退格”指标，见 `metrics.py`），网关内直接读原值，不由
`charNum` / `wrongNum` 派生比值；趋势项键集恰三十六项；`ProfileTrendChart` 指标切换
补第三十四项“峰值退格”（轴上限 `max(5, ceil(max × 1.15))`、刻度一位小数、柱色主色）；
范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；`get_trend` docstring
顺手补全峰值退格次数一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 94 完成：门禁覆盖 ADR-335/336 各一篇、网关四粒度
三十六键与峰值退格次数峰值口径（含鉴别例 7.0 vs 14.0、非总退格次数、
非平均退格次数、非峰值修正次数、非峰值错误字数、非平均击键、守卫与 0 不拉低峰值与
字数为 0 的场仍计入、峰值 ≥ 均值且峰值 ≤ 总量、复用 `backspace_counts`
收集与 `_safe_int` 调用点仍为四处、wrongNum 守卫仍为十三处）、
单场退格次数落库历史记录与分片快照（与单场正确率不落库不同；与错字不同，
退格次数的 `slice_key` 为 `backspace_count`，故分片快照含该键而不含 `backspaceCount`）、
趋势图三十四指标顺序与峰值退格轴上限 / 刻度 / 柱标签 / 绘图值、其余三十三指标原样不动、
快照下发链路与统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩
文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表退格次数的 `history_key` 仍为 `backspaceCount`，`slice_key`
仍为 `backspace_count`，本轮只读趋势展示，不给历史记录补字段；注册表 label
“退格”不动——单场退格次数不是新口径，本轮不重复改。

## 决策

- Phase 94 收口门禁（生产代码零改动）：新增
`tests/test_phase94_closure.py` 收口门禁——ADR-335/336 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、三十四指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 94 已收口完成（ADR-336）；
网关四粒度趋势项键集仍恰三十六项且 `peakBackspaces` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天二十八柱同高
（字数 200、总耗时 200.0、周期正确率 50.0、周期速度 100.0、最高速度 100.0、
总错误字数 100、正确字数 100、平均码长 2.00、平均打词率 50.0、峰值码长 1.50、
平均峰值码长 1.50、峰值速度 120.0、平均峰值速度 120.0、峰值击键 12.0、
平均峰值击键 12.0、平均击键 10.0、平均正确率 50.0、平均有效速度 50.0、
峰值有效速度 50.0、峰值正确率 50.0、峰值打词率 50.0、平均键准 80.0、
峰值键准 100.0、平均修正次数 7.0、峰值修正次数 7.0、总退格次数 14、平均退格次数 7.0、
总标顶次数 24），`peakBackspaces` 7.0 与 14.0 不再同高；不是总退格次数
（两天总退格次数同为 14，峰值退格次数 7.0 与 14.0 不同；峰值 ≥ 均值、峰值 ≤ 总量）；
不是平均退格次数本身
（两天平均退格次数同为 7.0，峰值退格次数 7.0 与 14.0 不同；0 场拉低均值，不拉低峰值）；
不是峰值错误字数本身
（两天峰值退格次数 9.0、峰值错误字数 50.0）；不是平均击键本身
（两天峰值退格次数 9.0、平均击键 10.0）；
无记录周期 `peakBackspaces` 为 0.0；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 不影响最大值、0 不拉低峰值、字数为 0 的场仍计入、
峰值取整 1 位小数；`_max_backspaces([])` 为 0.0、[7.0, 7.0] 为 7.0、
[14.0, 0.0] 为 14.0、[10.0, 10.0, 11.0] 为 11.0、[25.0, 25.0, 25.0, 25.0]
为 25.0；单场退格次数落库
历史记录（注册表 `history_key` 为 `backspaceCount`、label“退格”、单位“”（计数无单位）、
`build_history_record` 键集里有 `backspaceCount`，分片快照 `slice_key` 为
`backspace_count` 故 `build_slice_stats` 含该键而不含 `backspaceCount`——与错字不同，
错字的 `slice_key` 为 `wrong_char_count`；逐周期峰值退格次数只进趋势图，
不进快照与明细载体）；趋势图三十四指标
顺序与缺省字数原样不动（“峰值退格”仍为第三十四项）、峰值退格
轴上限仍为末位 else 分支 `max(5, ceil(max × 1.15))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 33 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("峰值退格")`、绘图值仍读逐周期 `peakBackspaces`
原值、缺失以 0 兜底且在平均退格绘图值之后、无 `metricIndex === 33` 显式分支、
柱色仍用主色；其余三十三
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
峰值退格次数与平均退格次数与平均修正次数与峰值修正次数与峰值错误字数与平均错误字数与峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关复用
`backspace_counts` 收集列表与 `_max_backspaces` 辅助函数
（`self._safe_int(r.get("backspaceCount"))` 四处，四粒度各一处；
`_max_backspaces(` 五处，定义一处加四粒度调用四处；
`"peakBackspaces": self._max_backspaces(` 四处），correctionCount 守卫仍为四处，
wrongNum 守卫仍为十三处；
快照下发链路（组件不直绑
桥接趋势属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走趋势指标；统计卡片十二卡与
最近成绩表十列原样不动；设置页按日趋势（`build_daily_totals`）一行
不动、`peakBackspaces` 与 `backspaceCount` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 94 的 ADR 是连续的——335（part1），本收口为 336。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakBackspaces` 仍为各场 backspaceCount 原值的最大值，
取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 不影响最大值、0 不拉低峰值、字数为 0 的场
仍计入口径均不动；不把总退格次数或平均退格次数或峰值修正次数或峰值错误字数或平均击键当成本键，不由总字数 /
总击键数反推。
- 不改键名与键集：趋势项键集仍恰三十六项，`peakBackspaces` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `backspaceCount`，`slice_key` 仍为 `backspace_count`。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第三十四项仍为
“峰值退格”，三十四指标顺序与三十六项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的峰值退格项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设峰值退格列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `peakBackspaces` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase94_closure.py` 23 项全过；目标组合
（Phase 94 part1 与收口 + Phase 93 part1 与收口 + Phase 92 part1 与收口 +
Phase 91 part1 与收口 + Phase 90 part1 与收口 +
`test_typing_history_gateway.py`）177 项全过
（10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 12）；
更广目标组合（Phase 50–94 part1 与收口，glob
`tests/test_phase[5-8]*.py` 加 `tests/test_phase9[0-4]*.py`，不含 gateway 文件）1479 项全过
（注：ADR-335 的更广组合 1456 项不含 Phase 94 收口新文件 23 项；
本轮按同一 glob 口径重数：1456 + 23 = 1479，口径一致）；
新文件 ruff check / format 通过；仓库级全量
`check` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py` 与
`src/backend/integration/ott_federation_provider.py` 与
`src/backend/integration/ott_rule_interpreter.py`，未改动文件，既有，与本轮无关）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4514 通过 / 26 失败 / 3 错误，失败与错误节点按节点 ID 去重
29 项全部落在基线 fail_after_ids_norm.txt 的 34 个节点之内，新增失败节点为 0（用例总数较
Phase 94-part1 全量 +23，恰为本轮新增的 23 项收口测试且全部通过）；
5 个基线节点本轮通过（`test_app_scenarios_are_sandboxed`、
`test_scenario_subprocess_env_is_sandboxed`、
`test_no_unexpected_warnings`、
`test_scenario_engine_reports_failures_selfcheck`、
`test_scenarios_are_free_of_qml_noise`），属既有环境性波动，与
ADR-335 记述的反向波动同类。

## 后续

- Phase 94 收口完成；至此，个人中心趋势图三十四指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
