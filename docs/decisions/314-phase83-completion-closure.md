# ADR-314: Phase 83 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

Phase 83-part1（ADR-313）已落地峰值码长注册表 label 正名：
`peakCodeLength` 的取值语义自 Phase 78 起已锁死为最小值
（`typing_events.PeaksUpdated` 仅当本次提交的 `codeLength` 小于当前峰值
时才更新，1 秒峰值守卫之后才计入，见 ADR-143），即单场最佳（最短）
码长——码长越低越好；未出现峰值时 inf 转 0.0（`metrics.py::_peak_code_length`）。
逐周期趋势口径同款：Phase 78-part1 的逐周期峰值码长是各场
`peakCodeLength` 原值的最小值（ADR-303），Phase 79-part1 的平均峰值码长
是各场峰值的均值（ADR-305）。但注册表里该指标的展示 label 自治分析 E2
起一直是“最长码长”——与最小值语义事实相反；最大值语义的量是
`peakSpeed`（label“最高速度”）与 `peakKeyStroke`（label“最高击键”），
码长取最小值却标“最长”，任何按 label 读数的人都会把该值理解为单场
最差码长。part1 只正名 label：`metrics.py` 注册表 `peakCodeLength` 的
label 由“最长码长”正名为“最短码长”（单位“键/字”不变，
history_key / slice_key 不变），并在注册条目上加注释言明最小值语义与
旧 label 错误的原因（见 ADR-313）；键名 / 取值 / 精度 / 键顺序 /
成绩文本 / 趋势图指标名均不动；历史 ADR（303–312）中“最长码长”的记述
是当时的既有文案，不改写历史。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 83 完成：门禁覆盖 ADR-313/314 各一篇、label 恰为
“最短码长”且全注册表无“最长码长”label、其余十六 label 原样不动且全表
label 唯一、最小值语义（驱动真实 `TypingService`：码长 3.0 → 1.5 → 3.0，
峰值 3.0 → 1.5 后保持 1.5，变大不抬高峰值）、未出现峰值时两份输出均为
0.0、有限峰值 1.5 两份输出直通、历史记录键顺序
`peakKeyStroke → peakCodeLength → slowChars` 不动、趋势图第十九项
“峰值码长”指标名与二十三指标 / 二十五键原样不动、成绩文本“峰值…”
组合项原样不动、既有十二卡与十列与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：历史 ADR（303–312）中“最长码长”的记述保留原样——那是当时的既有
文案，本收口只在新 ADR-313/314 中言明正名。

## 决策

- Phase 83 收口门禁（生产代码零改动）：新增
`tests/test_phase83_closure.py` 收口门禁——ADR-313/314 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、历史 ADR 旧 label
文案不改写）、part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 83 已收口完成（ADR-314）；
label 恰为“最短码长”（单位“键/字”、history_key / slice_key 均为
`peakCodeLength`）、全注册表无“最长码长”label、十七 label 顺序原样
不动且全表 label 唯一、注册条目注释言明最小值语义与旧 label 错误
原因（旧文案只允许出现在解释性注释里）；最小值语义——驱动真实
`TypingService`（`accumulate_time` 过 1 秒守卫后三次 `update_peaks`）：
码长 3.0 → 1.5 → 3.0，峰值 3.0 → 1.5 后保持 1.5（变大不抬高峰值），
且 `verify_replay()` 通过；未出现峰值时两份输出均为 0.0（inf 转
0.0 哨兵不动）；有限峰值 1.5 两份输出直通；历史记录键顺序
`peakKeyStroke → peakCodeLength → slowChars` 相邻关系不动、取值 2.5
不变；趋势图二十三指标顺序与缺省字数原样不动（“峰值码长”仍为第十九项）、
峰值码长轴上限仍为 `max(5, ceil(max × 1.15))`、刻度仍为两位小数
`"%.2f"`、柱标签仍为 `qsTr("峰值码长")`、绘图值仍读逐周期
`peakCodeLength` 原值、网关趋势四粒度逐周期键集仍恰二十五项且
`peakCodeLength` 原值直通；快照下发链路（组件不直绑桥接趋势属性）
原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走注册表 label；统计卡片十二卡
与最近成绩表十列原样不动；趋势图不实例化其他个人中心组件。
- 编号说明：Phase 83 的 ADR 是连续的——313（part1），本收口为 314。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，注册表、网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakCodeLength` 仍为单场最小值，inf 转 0.0 哨兵、
历史 2 位小数取整、分片原样输出均不动；不改 `PeaksUpdated` 的
1 秒守卫与 `char_count > 0` 条件。
- 不改键名与键顺序：history_key / slice_key 仍为 `peakCodeLength`，
历史记录与分片快照键顺序不动；不改 `build_history_record` /
`build_slice_stats` 的任何行为。
- 不改趋势图指标名：`ProfileTrendChart` 第十九项仍为“峰值码长”，
二十三指标顺序与二十五项键集不动；本轮不新增指标、不改轴上限与
刻度格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的最短码长项。
- 不改写历史 ADR：ADR-303–312 中“最长码长”的记述保留原样——那是
当时的既有文案，本轮只在新 ADR-313/314 中言明正名。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase83_closure.py` 19 项全过；目标组合
（Phase 83 part1 与收口 + metrics 注册表 + 事件溯源）39 项全过；
改动文件 ruff check / format 通过；scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4149 通过 / 26 失败 / 3 错误，
失败集逐项一致；失败与错误节点 29 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0（用例总数较 Phase 83-part1 全量 +19，恰为本轮新增的 19 项收口测试且全部通过；
通过数 +24 的差额来自 5 个基线内环境性节点本轮由失败变通过，均落在基线 34 项之内；
两轮失败节点集亦逐项一致）。
其中 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
在基线内为 ERROR、本轮为 FAILED，同为既有环境性失败——场景装配
`httpx.InvalidURL: Invalid port: ':1]'`，本轮全量日志中同错出现 73 次，
系 `no_proxy` 含 `[::1]` 条目所致，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase83_part2.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase83_part2_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase83_part2.txt`。

## 后续

- Phase 83-part2 完成；Phase 83 至此收口完成：峰值码长注册表 label 至此
与取值语义一致——“最短码长”即单场最佳码长；下一轮 label、守卫口径或
最小值语义漂移时，报红的是本轮测试，而不是悄悄把最短码长读成最长。
- 多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
