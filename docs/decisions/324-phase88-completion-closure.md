# ADR-324: Phase 88 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

Phase 88-part1（ADR-323）已落地个人中心趋势图峰值键准系列：
网关趋势四粒度（小时 / 天 / 周 / 月）逐周期新增 `peakKeyAccuracy`——
周期内各场 keyAccuracy 原值的最大值，取整 1 位小数；无有效键准的周期为 0.0，不由
字数或正确率反推，不是逐周期平均键准 `keyAccuracy`——`keyAccuracy`
是各场 keyAccuracy 原值的均值（见 ADR-273），峰值键准是各场键准的
最大值；也不是单场键准本身——单场键准是某一场的原值，峰值键准是周期内各场原值的最大值；与逐周期 `peakSpeed` 同款峰值口径（见 ADR-275），
仅字段不同；缺失 / 非法 / 负值不计入，与平均键准同款守卫，见 ADR-273；
0.0 计入最大值——单场键准为 0.0 是落库值本身（未击键或全错的场），与平均键准同款，
见 ADR-273；字数为 0 的场仍计入——键准收集无字数守卫，与平均键准同款收集，
见 ADR-273，与打词率守卫不同，见 ADR-301；复用 Phase 63 已收集的各粒度
`key_accuracies` 列表，不新增收集列表；与峰值正确率不同，单场键准由历史记录直接落库（注册表 `history_key` 为
`keyAccuracy` 的“键准”指标，见 `metrics.py`），网关内直接读原值，不由
`charNum` / `wrongNum` 派生；趋势项键集恰三十项；`ProfileTrendChart` 指标切换
补第二十八项“峰值键准”（轴上限 `min(100, max(5, ceil(max × 1.15)))`、刻度一位
小数、柱色主色）；范围切换与横轴标签与无数据占位均不动；Bridge / 快照 /
页面零改动；`get_trend` docstring 顺手补全峰值键准一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 88 完成：门禁覆盖 ADR-323/324 各一篇、网关四粒度
三十键与峰值键准最大值口径（含鉴别例 100.0 vs 80.0、非平均键准、
守卫与 0.0 计入与字数为 0 的场仍计入、峰值恒不小于均值且恒不大于 100）、
单场键准落库历史记录（与单场正确率不落库不同；与打词率不同，键准的
`slice_key` 亦为 `keyAccuracy`，故分片快照亦含该键）、趋势图二十八指标顺序与峰值键准
轴上限 / 刻度 / 柱标签 / 绘图值、其余二十七指标原样不动、
快照下发链路与统计卡片十二卡与最近成绩表十列与设置页按日趋势与成绩
文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：`metrics.py` 注册表键准的 `history_key` 仍为 `keyAccuracy`，`slice_key`
仍为 `keyAccuracy`，本轮只读趋势展示，不给历史记录补字段；注册表 label
“键准”不动——单场键准不是新口径，本轮不重复改。

## 决策

- Phase 88 收口门禁（生产代码零改动）：新增
`tests/test_phase88_closure.py` 收口门禁——ADR-323/324 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十八指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 88 已收口完成（ADR-324）；
网关四粒度趋势项键集仍恰三十项且 `peakKeyAccuracy` 各粒度均有
（小时 24 项 / 天 30 项 / 周 12 项 / 月 12 项）；鉴别例两天二十二柱同高
（字数 200、周期正确率 50.0、周期速度 100.0、最高速度 100.0、总击键 20、
总修正 14、总退格 10、总标顶 24、平均码长 2.00、平均打词率 50.0、
峰值码长 1.50、平均峰值码长 1.50、峰值速度 120.0、峰值击键 12.0、
平均峰值击键 12.0、平均击键 10.0、平均正确率 50.0、平均有效速度 50.0、
峰值有效速度 50.0、峰值正确率 50.0、峰值打词率 50.0、平均键准 80.0、
场次 2），`peakKeyAccuracy`
100.0 与 80.0 不再同高；不是平均键准
（第一天平均键准 80.0，峰值键准 100.0）；不是单场键准本身
（峰值是周期内各场原值的最大值）；无记录周期 `peakKeyAccuracy` 为 0.0；
缺失 / 非法 / 负值不计入、0.0 计入最大值、字数为 0 的场仍计入、
最大值取整 1 位小数；峰值键准恒不小于平均键准且恒不大于 100；
`_max_key_accuracy([])` 为 0.0、[100.0, 0.0, 10.0] 为 100.0、
[20.0, 0.0, 50.0] 为 50.0、[33.33, 33.34, 0.0] 为 33.3；单场键准落库
历史记录（注册表 `history_key` 为 `keyAccuracy`、label“键准”、单位“%”，
`build_history_record` 键集里有 `keyAccuracy`，分片快照 `slice_key` 为
`keyAccuracy` 故 `build_slice_stats` 亦含该键——与打词率不同，
打词率的 `slice_key` 为 None；逐周期峰值键准只进趋势图，
不进快照与明细载体）；趋势图二十八指标
顺序与缺省字数原样不动（“峰值键准”仍为第二十八项）、峰值键准
轴上限仍为末位 else 分支 `min(100, max(5, ceil(max × 1.15)))`、刻度仍为
一位小数 `"%.1f"`（metricIndex === 27 走 `"%.1f"` 分支）、柱标签仍为
末位 else `qsTr("峰值键准")`、绘图值仍读逐周期 `peakKeyAccuracy`
原值、缺失以 0 兜底且在峰值打词率绘图值之后、柱色仍用主色；其余二十七
指标分支（轴上限 / 刻度 / 柱色）原样不动；`get_trend` docstring 仍列
峰值键准与峰值打词率与峰值正确率与峰值有效速度与平均有效速度；网关各粒度复用 Phase 63 已收集
的 `key_accuracies` 列表，不新增收集列表；快照下发链路（组件不直绑
桥接趋势属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走趋势指标；统计卡片十二卡与
最近成绩表十列原样不动；设置页按日趋势（`build_daily_totals`）一行
不动、`peakKeyAccuracy` 与 `keyAccuracy` 不进该载体；趋势图不
实例化其他个人中心组件。
- 编号说明：Phase 88 的 ADR 是连续的——323（part1），本收口为 324。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakKeyAccuracy` 仍为各场 keyAccuracy 原值的最大值，
取整 1 位小数；缺失 / 非法 / 负值不计入、0.0 计入最大值、字数为 0 的场
仍计入口径均不动；不把平均键准或单场键准当成本键，不由总字数 /
总击键数反推。
- 不改键名与键集：趋势项键集仍恰三十项，`peakKeyAccuracy` 键名
不动；不给历史记录补字段，注册表 `history_key`
仍为 `keyAccuracy`，`slice_key` 仍为 `keyAccuracy`。
- 不改趋势图指标名与顺序：`ProfileTrendChart` 第二十八项仍为
“峰值键准”，二十八指标顺序与三十项键集不动；本轮不新增指标、
不改轴上限与刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的峰值键准项。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与列数判定不动；最近
成绩表十列不动（不设峰值键准列）。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
逐周期 `peakKeyAccuracy` 只进趋势图，不进快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase88_closure.py` 23 项全过；目标组合
（Phase 88 part1 与收口 + Phase 87 收口 + `test_typing_history_gateway.py`）68 项全过；
更广目标组合（Phase 50–88 part1 与收口 + gateway，glob
`tests/test_phase[5-8]*.py` 匹配）1293 项全过；
改动文件 ruff check / format 通过；仓库级全量
`check` 另有 4 处 E402（`docs/examples/ott-sdk-mini-client/main.py` 与
`src/backend/integration/ott_federation_provider.py` 与
`src/backend/integration/ott_rule_interpreter.py`，未改动文件，既有，与本轮无关）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4316 通过 / 26 失败 / 3 错误，失败与错误节点 29 项全部
落在基线 fail_after.txt 的 34 个节点之内，新增失败节点为 0（用例总数较
Phase 88-part1 全量 +23，恰为本轮新增的 23 项收口测试且全部通过）；
5 个基线节点本轮通过（`test_app_scenarios_are_sandboxed`、
`test_scenario_subprocess_env_is_sandboxed`、
`test_no_unexpected_warnings`、
`test_scenario_engine_reports_failures_selfcheck`、
`test_scenarios_are_free_of_qml_noise`），属既有环境性波动，与
ADR-315/317/319/321/323 记述的反向波动同类；`test_every_scenario_passes` 本轮为
FAILED（基线中为 ERROR，`no_proxy` 含 `[::1]` 触发
`httpx.InvalidURL`，既有环境性失败，见 ADR-315）。

## 后续

- Phase 88 收口完成；至此，个人中心趋势图二十八指标（字数 / 总耗时 /
错误字 / 正确字 / 正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 /
平均峰值速度 / 平均正确率 / 总击键数 / 总修正次数 / 总退格次数 /
总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 /
峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 /
峰值正确率 / 峰值打词率 / 峰值键准）均已下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
