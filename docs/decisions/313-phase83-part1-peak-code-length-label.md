# ADR-313: Phase 83-part1——峰值码长注册表 label 正名

<!-- 状态: accepted | 决策日期: 2026-11-08 | 最后验证: 2026-11-08 -->

## 背景

`peakCodeLength` 的取值语义自 Phase 78 起已锁死为最小值：
`typing_events.PeaksUpdated` 仅当本次提交的 `codeLength` 小于当前峰值
时才更新（`typing_events.py:271`，1 秒峰值守卫之后才计入，见
ADR-143），即单场最佳（最短）码长——码长越低越好；未出现峰值时
`inf` 转 0.0（`metrics.py::_peak_code_length`）。逐周期趋势口径同款：
Phase 78-part1 的逐周期峰值码长是各场 `peakCodeLength` 原值的最小值
（ADR-303），Phase 79-part1 的平均峰值码长是各场峰值的均值（ADR-305），
两处 ADR 均已言明“峰值码长是周期内单场最佳码长（码长越低越好）”。

但 `domain/metrics.py` 注册表里该指标的展示 label 自治分析 E2 起一直
是“最长码长”——与最小值语义事实相反。最大值语义的量是
`peakSpeed`（label“最高速度”）与 `peakKeyStroke`（label“最高击键”），
码长取最小值却标“最长”，任何按 label 读数的人都会把该值理解为单场
最差码长。ADR-303 起连续十轮（303–312）均把“label 与最小值语义的
措辞问题”列为后续候选，本轮收掉这一项。

实地核查本轮改动面：生产代码中“最长码长”只出现在注册表这一处
（`metrics.py:183`）；成绩文本不走注册表 label——`ScoreDTO` 的峰值
组合项是硬编码“峰值 speed/keyStroke/codeLength”（见
`score_dto.py:to_clipboard_text`），趋势图指标名是 QML 硬编码
“峰值码长”（`ProfileTrendChart` 第十九项，ADR-303），历史记录与分片
快照只用键名与取值、不用 label（`build_history_record` /
`build_slice_stats`）。因此正名只改注册表 metadata，不改任何键名、
取值、精度、键顺序、成绩文本与趋势图指标名；历史 ADR（303–312）中
“最长码长”的记述是当时的既有文案，不改写历史。

## 决策

- `metrics.py` 注册表 `peakCodeLength` 的 label 由“最长码长”正名为
“最短码长”（单位“键/字”不变，history_key / slice_key 不变），并在
注册条目上加注释言明最小值语义与旧 label 错误的原因（见 ADR-313）。
- 新测试 `tests/test_phase83_part1_peak_code_length_label.py` 锁死：
label 恰为“最短码长”、全注册表无“最长码长”、其余十六 label 原样
不动且全表 label 唯一；最小值语义——驱动真实 `TypingService`
（`accumulate_time` 过 1 秒守卫后三次 `update_peaks`）：码长
3.0 → 1.5 → 3.0，峰值 3.0 → 1.5 后保持 1.5（变大不抬高峰值），
且 `verify_replay()` 通过；未出现峰值时两份输出均为 0.0（inf 转
0.0 哨兵不动）；有限峰值 1.5 两份输出直通；历史记录键顺序
`peakKeyStroke → peakCodeLength → slowChars` 相邻关系不动、取值 2.5
不变。
- 编号说明：Phase 83 的 ADR 是连续的——313（part1），收口属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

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
当时的既有文案，本轮只在新 ADR-313 中言明正名。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
`tests/test_phase83_part1_peak_code_length_label.py` 6 项与既有
`tests/test_metrics_registry.py`、`tests/test_typing_events.py`
合计 20 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：两轮均为 4125 通过 / 28 失败 / 6 错误，
失败与错误节点 34 项全部落在基线 fail_after.txt 的 34 个节点内，
新增失败节点为 0；两轮失败节点集逐项一致（用例总数较 Phase 82-part2
全量 +6，恰为本轮新增的 6 项 part1 测试且全部通过）。
其中 `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
在基线内为 ERROR、本轮为 FAILED，同为既有环境性失败——场景装配
`httpx.InvalidURL: Invalid port: ':1]'`，本轮全量日志中同错出现 85 次，
系 `no_proxy` 含 `[::1]` 条目所致，与本轮改动无关。
见本轮两轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase83_part1.txt`
与重跑
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase83_part1_rerun.txt`，失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase83_part1.txt`。
- scripts/verify-framework.sh 通过（13 通过 / 14 警告既有 / 0 错误）。

## 后续

- Phase 83-part1 完成；Phase 83 收口属下轮候选：注册表 label 至此与
取值语义一致——“最短码长”即单场最佳码长；下一轮 label、守卫口径或
最小值语义漂移时，报红的是本轮测试，而不是悄悄把最短码长读成最长。
- 多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
