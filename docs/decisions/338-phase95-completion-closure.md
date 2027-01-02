# ADR-338: Phase 95 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-09 | 最后验证: 2026-11-09 -->

## 背景

Phase 95-part1（ADR-337）已落地个人中心趋势图平均标顶次数系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `avgBiaoDings`——
周期内各场 biaoDingCount 原值的均值，取整 1 位小数；无有效场的周期为 0.0，不由
字数、总击键数、总修正次数、总退格次数或总标顶次数反推，不是逐周期总标顶次数 `biaoDings`——`biaoDings`
是各场 biaoDingCount 原值的和（见 ADR-295），
平均标顶次数是各场标顶次数的典型水平；也不是平均修正次数本身——
平均修正次数是周期内各场 correctionCount 原值的均值，平均标顶次数是
周期内各场 biaoDingCount 原值的均值；与逐周期 `avgCorrections`
同款均值口径（见 ADR-329），仅字段不同；与逐周期 `avgErrorChars`
同款均值口径（见 ADR-325），仅字段不同；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入分母，与总量
`biaoDings` 的 `isinstance ≥ 0` 守卫不同——总量跳过非法场，均值计入钳制后的 0；
0 计入均值——biaoDingCount 记 0 是落库值本身（未标顶的场），与平均错字同款，
见 ADR-325；与平均修正次数守卫同款，见 ADR-329；与峰值退格次数守卫有一处不同：
0 场拉低均值（见 ADR-333），不拉低峰值；均值 × 场次恒等于总量
（取整 1 位小数后至多差 0.05 × 场次）；新增各粒度 `*_biao_ding_counts` 收集列表
（四粒度各一处 `_safe_int(r.get("biaoDingCount"))`）；新增 `_mean_biao_dings`
辅助函数；单场 biaoDingCount 由历史记录直接落库（注册表 `history_key` 为
`biaoDingCount` 的“标顶”指标，见 `metrics.py`），网关内直接读原值，不由
`charNum` / `wrongNum` 派生比值；趋势项键集恰三十七项；`ProfileTrendChart` 指标切换
补第三十五项“平均标顶”（轴上限 `max(5, ceil(max × 1.15))`、刻度一位小数、柱色主色）；
范围切换与横轴标签与无数据占位均不动；Bridge / 快照 / 页面零改动；`get_trend` docstring
顺手补全平均标顶次数一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 95 完成：门禁覆盖 ADR-337/338 各一篇、网关四粒度
三十七键与平均标顶次数均值口径（含鉴别例 7.0 vs 14.0、非总标顶次数、
非平均修正次数、非峰值修正次数、非平均击键、守卫与 0 拉低均值与
字数为 0 的场仍计入、均值 × 场次恒等于总量且均值 ≤ 总量、新增
`biao_ding_counts` 收集与 `_safe_int` 调用点仍为四处、
backspaceCount 与 correctionCount 守卫仍为四处、wrongNum 守卫仍为十三处）、
单场标顶次数落库历史记录与分片快照（与单场正确率不落库不同；与退格不同，
标顶次数的 `slice_key` 为 None，故分片快照既不含 `biao_ding_count`
也不含 `biaoDingCount`）、趋势图三十五指标顺序与平均标顶轴上限 /
刻度 / 柱标签 / 绘图值、其余三十四指标原样不动、快照下发链路与统计卡片十二卡与
最近成绩表十列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表标顶次数的 `history_key` 仍为 `biaoDingCount`，`slice_key`
仍为 None，本轮只读趋势展示，不给历史记录补字段；注册表 label
“标顶”不动——单场标顶次数不是新口径，本轮不重复改。

## 决策

- Phase 95 收口门禁（生产代码零改动）：新增
`tests/test_phase95_closure.py` 收口门禁——ADR-337/338 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、三十五指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 95 已收口完成（ADR-338）；
网关四粒度趋势项键集仍恰三十七项且 `avgBiaoDings` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天二十七柱同高
（字数 200、总耗时 200.0、周期正确率 50.0、周期速度 100.0、最高速度 100.0、
总错误字数 100、正确字数 100、平均码长 2.00、平均打词率 50.0、峰值码长 1.50、
平均峰值码长 1.50、峰值速度 120.0、平均峰值速度 120.0、峰值击键 12.0、
平均峰值击键 12.0、平均击键 10.0、平均正确率 50.0、平均有效速度 50.0、
峰值有效速度 50.0、峰值正确率 50.0、峰值打词率 50.0、平均键准 80.0、
峰值键准 100.0、平均修正次数 7.0、峰值修正次数 7.0、平均退格次数 7.0、
峰值退格次数 7.0），`avgBiaoDings` 7.0 与 14.0 不再同高；不是总标顶次数
（两天总标顶次数 14 与 56，平均标顶次数 7.0 与 14.0 不同；均值 × 场次恒等于总量）；
不是平均修正次数本身
（两天平均修正次数同为 7.0，平均标顶次数 7.0 与 14.0 不同；0 场拉低均值）；
不是峰值修正次数本身
（两天平均标顶次数 4.0 与 3.0、峰值修正次数 5.0）；不是平均击键本身
（两天平均标顶次数 4.0 与 3.0、平均击键 10.0）；
无记录周期 `avgBiaoDings` 为 0.0；
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入分母、0 拉低均值、字数为 0 的场仍计入、
均值取整 1 位小数；`_mean_biao_dings([])` 为 0.0、[7.0, 7.0] 为 7.0、
[14.0, 0.0] 为 7.0、[10.0, 10.0, 11.0] 为 10.3、[25.0, 25.0, 25.0, 25.0]
为 25.0；单场标顶次数落库
历史记录（注册表 `history_key` 为 `biaoDingCount`、label“标顶”、单位“”（计数无单位）、
`build_history_record` 键集里有 `biaoDingCount`，分片快照 `slice_key` 为
None 故 `build_slice_stats` 既不含 `biao_ding_count` 也不含 `biaoDingCount`——与退格不同，
退格的 `slice_key` 为 `backspace_count`；逐周期平均标顶次数只进趋势图，
不进快照与明细载体）；趋势图三十五指标
顺序与缺省字数原样不动（“平均标顶”仍为第三十五项）、平均标顶
轴上限仍为末位 else 分支 `max(5, ceil(max × 1.15))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 34 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("平均标顶")`、绘图值仍读逐周期 `avgBiaoDings`
原值、缺失以 0 兜底且在峰值退格绘图值之后、无 `metricIndex === 34` 显式分支、
柱色仍用主色；其余三十四
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
平均标顶次数与平均退格次数与峰值退格次数与平均修正次数与峰值修正次数与峰值错误字数与平均错误字数与峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关新增
`biao_ding_counts` 收集列表与 `_mean_biao_dings` 辅助函数
（`self._safe_int(r.get("biaoDingCount"))` 四处，四粒度各一处；
`_mean_biao_dings(` 五处，定义一处加四粒度调用四处；
`"avgBiaoDings": self._mean_biao_dings(` 四处），backspaceCount 守卫仍为四处，
correctionCount 守卫仍为四处，wrongNum 守卫仍为十三处；
快照下发链路（组件不直绑
桥接趋势属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走趋势指标；统计卡片十二卡与
最近成绩表十列原样不动；设置页按日趋势（`build_daily_totals`）一行
不动、`avgBiaoDings` 与 `biaoDingCount` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 95 的 ADR 是连续的——337（part1），本收口为 338。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`avgBiaoDings` 仍为各场 biaoDingCount 原值的均值，
取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 计入分母、0 拉低均值、字数为 0 的场
仍计入口径均不动；不把总标顶次数或平均修正次数或峰值修正次数或平均击键当成本键，不由总字数 /
总击键数反推。
- 不改键名与键集：趋势项键集仍恰三十七项，`avgBiaoDings` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `biaoDingCount`，`slice_key` 仍为 None。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第三十五项仍为
“平均标顶”，三十五指标顺序与三十七项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的平均标顶项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设平均标顶列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `avgBiaoDings` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase95_closure.py` 23 项全过；目标组合
（Phase 95 part1 与收口 + Phase 94 part1 与收口 + Phase 93 part1 与收口 +
Phase 92 part1 与收口 + Phase 91 part1 与收口 +
`test_typing_history_gateway.py`）177 项全过
（10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 10 + 23 + 12）；
更广目标组合（Phase 50–95 part1 与收口，glob
`tests/test_phase[5-8]*.py` 加 `tests/test_phase9[0-5]*.py`）1512 项全过
（注：ADR-336 的更广组合 1479 项不含 Phase 95 part1 与收口；本轮按同一 glob 口径重数：1479 + 10 + 23 = 1512，口径一致）；
新文件 ruff check / format 通过；仓库级全量
`check` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py` 与
`src/backend/integration/ott_federation_provider.py` 与
`src/backend/integration/ott_rule_interpreter.py`，未改动文件，既有，与本轮无关）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4547 通过 / 26 失败 / 3 错误，失败与错误节点按节点 ID 去重
29 项全部落在基线 fail_after_ids_norm.txt 的 34 个节点之内，新增失败节点为 0（用例总数较
Phase 95-part1 全量 +23，恰为本轮新增的 23 项收口测试且全部通过）；
5 个基线节点本轮通过（`test_app_scenarios_are_sandboxed`、
`test_scenario_subprocess_env_is_sandboxed`、
`test_no_unexpected_warnings`、
`test_scenario_engine_reports_failures_selfcheck`、
`test_scenarios_are_free_of_qml_noise`），属既有环境性波动，与
ADR-337 记述的反向波动同类。

## 后续

- Phase 95 收口完成；至此，个人中心趋势图三十五指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
