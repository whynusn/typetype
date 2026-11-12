# ADR-414: Phase 133 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

Phase 133-part1（ADR-413）已落地个人中心趋势图峰值最长连对系列：
网关趋势四粒度逐周期新增 peakLongestCorrectStreak——周期内各场
longestCorrectStreak 原值的最大值，取整 1 位小数；无有效场的周期 0.0，
不由总耗时、总击键数、总修正次数、总退格次数、总标顶次数或平均耗时反推，不是逐周期总耗时
timeSeconds——timeSeconds 是各场 time 原值的和（见 ADR-251），
峰值最长连对是周期内各场最长连对的最高水平；与峰值正确字数同款峰值口径，见 ADR-351；
与平均最长连对同源不同口径，见 ADR-409；
也不是总量——总量是各场最长连对原值的和（本轮鉴别例锁定：
一天三场 longestCorrectStreak 38、12、0，峰值 38.0、不等于总量 50.0；一天三场 6、6、6，峰值 6.0、不等于总量 18.0）；
也不是平均最长连对本身——平均最长连对是周期内各场 longestCorrectStreak 原值的均值（字，见 ADR-409），
峰值最长连对是周期内各场 longestCorrectStreak 原值的最大值（字）；缺失 / 非法 / 负值由 _safe_int 钳制为 0
不影响最大值，与平均正确字数的守卫同款（见 ADR-257）；
0 不影响最大值——longestCorrectStreak 记 0 是落库值本身（全对场断后为 0 的场）与旧记录缺失的归一值，与 _max_correct_chars 同款，见 ADR-351；
旧记录（Phase 126 前落库）无此键，归一为 0 不影响最大值，不拉低新旧记录混合周期的峰值，见 ADR-413；
复用 Phase 131 已收集的各粒度 longest_correct_streaks 列表，不新增声明 / 收集，
新增 _max_longest_correct_streak 辅助函数（置于 _mean_longest_correct_streak 之后，与 _max_correct_chars 同峰值口径，仅字段不同）；
峰值恒 ≥ 同周期平均最长连对、恒 ≤ 单场最长连对之和（38.0 与 25.0）；
单场最长连对由历史记录直接落库的 longestCorrectStreak 原值直读——Phase 126 已补数据缺口：
注册表“最长连对”指标 history_key 为 "longestCorrectStreak"（slice_key 仍为 longest_correct_streak），
_normalize_record 以 _safe_int 归一，见 ADR-399；
趋势项键集恰五十一项；
ProfileTrendChart 指标切换补第四十九项“峰值最长连对”（轴上限
max(5, ceil(max × 1.15))、刻度一位小数、柱色主色）；范围切换与横轴标签
与无数据占位均不动；Bridge / 快照 / 页面零改动；get_trend docstring
顺手补全峰值最长连对一项。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 133 完成：门禁覆盖 ADR-413/414 各一篇、网关四粒度
五十一键与峰值最长连对峰值口径（含鉴别例 38.0 vs 25.0、非总耗时、
非平均耗时、非平均击键、非平均修正次数、非平均最慢字耗时、非平均最长连对、非平均最长连错、非总量、守卫与 0 场不影响峰值、
峰值恒 ≥ 同周期平均最长连对、峰值恒 ≤ 单场最长连对之和、单场钳制峰值 40.0（全负钳制峰值 0.0、≠ 未钳制最大值 -3.0）的区分、
新增 _max_longest_correct_streak 调用点为五处、复用 longest_correct_streaks 收集与 _safe_int longestCorrectStreak 守卫四处、_safe_time_seconds slowestCharTime 调用点仍为四处、_safe_int keyStrokeCount 调用点仍为四处、_safe_int charNum 调用点仍为十七处、
wrongNum 守卫仍为十七处、backspaceCount 与 correctionCount 守卫仍为四处、
Phase 126 两处“趋势读最长连对”断言已补峰值一项（19/95 字，均值 57.0、峰值 95.0））、
单场最长连对落库历史记录与分片快照（注册表 history_key 为 longestCorrectStreak、slice_key 为
longest_correct_streak，build_history_record 含 longestCorrectStreak、build_slice_stats 含
longest_correct_streak——逐周期 peakLongestCorrectStreak 只进趋势图，不进快照与明细载体，单场最长连对本身进分片快照与历史记录）、趋势图四十九指标顺序与峰值最长连对轴上限 /
刻度 / 柱标签 / 绘图值、其余四十八指标原样不动、快照下发链路与
统计卡片十二卡与最近成绩表三十四列与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做（原因同 Phase 127 收口写法）：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：metrics.py 注册表“最长连对”指标的 history_key 在 Phase 126 已由 None 改为 longestCorrectStreak、slice_key
仍为 longest_correct_streak，注册表 label
“最长连对”不动——单场最长连对不是新口径，Phase 126 只补落库缺口，本收口只断言落库口径不变；注册项 unit
为 "字"、history_precision 为 None（计数原样输出，见 ADR-399）。

编号说明：Phase 133 的 ADR 是连续的——413（part1），本收口为 414。

## 决策

- Phase 133 收口门禁（生产代码零改动）：新增
`tests/test_phase133_closure.py` 收口门禁——ADR-413/414 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、四十九指标均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 133 已收口完成（ADR-414）；
网关四粒度五十一键与峰值最长连对峰值口径（两天 38.0 字与 25.0 字可分、
四十八柱同高、非总耗时 / 非平均耗时 / 非平均击键 / 非平均修正次数 /
非平均最慢字耗时 / 非平均最长连对 / 非平均最长连错、峰值恒 ≥ 同周期
平均最长连对、峰值恒 ≤ 单场最长连对之和 50.0、缺失 /
非法 / 负值由 `_safe_int` 钳制为 0 不影响最大值、单场钳制峰值 40.0（全负钳制峰值 0.0、≠ 未钳制
最大值 -3.0）、0 场不影响峰值（36 与 0 峰值 36.0、均值 18.0）、三场 38、12、0 峰值 38.0
（≠ 总量 50.0）与三场 6、6、6 峰值 6.0（≠ 总量 18.0）、单场周期峰值与
总量取等、辅助函数 `_max_longest_correct_streak`（空为 0.0、[38, 12] 为
38.0、[20, 20] 为 20.0、[36, 0, 0] 为 36.0、[6, 6, 6] 为 6.0、[40, 40, 41]
为 41.0）、复用 longest_correct_streaks 收集与 `_safe_int`
longestCorrectStreak 守卫四处、`_max_longest_correct_streak` 调用点五处
（定义一处加四粒度调用四处，置于 `_mean_longest_correct_streak` 之后）、
`_safe_time_seconds` slowestCharTime 调用点仍为四处、keyStrokeCount /
charNum / wrongNum / backspaceCount / correctionCount / time 守卫调用点
仍为四 / 十七 / 十七 / 四 / 四 / 八处、Phase 126 两处补峰值断言仍在
（19/95 字，均值 57.0、峰值 95.0））；
单场最长连对落库历史记录与分片快照（注册表 history_key 为
longestCorrectStreak、slice_key 为 longest_correct_streak、label 为
“最长连对”、unit 为 "字"、history_precision 为 None、build_history_record
含 longestCorrectStreak（倒数第四键）、build_slice_stats 含
longest_correct_streak（在 slowChars 之前）、逐周期 peakLongestCorrectStreak
只进趋势图、不进历史记录与分片快照）；
趋势图四十九指标顺序（字数 / 耗时 / 错误字 / 正确字 / 正确率 / 速度 /
场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 / 平均正确率 / 总击键数 /
总修正次数 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 /
平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 /
峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 /
平均修正 / 峰值修正 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 /
峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 /
峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错 / 峰值最长连对，峰值最长连对末位）
与峰值最长连对轴上限（`max(5, ceil(max × 1.15))`，末位 else 分支、不另设
`metricIndex === 48`，平均最长连错仍为 `metricIndex === 47` 显式分支）
与刻度（一位小数 `"%.1f"`，`metricIndex === 48` 走 `"%.1f"` 分支）与柱标签
（末位 else 为“峰值最长连对”，平均最长连错仍为 `metricIndex === 47` 显式分支）
与绘图值（读逐周期 `peakLongestCorrectStreak` 原值、缺失以 0 兜底、末位 else
分支、无 `metricIndex === 48` 显式分支，绘图值在平均最长连错绘图值之后）
与柱色（主色 `primaryColor`）；其余四十八指标分支与轴上限与范围切换与横轴
标签与无数据占位原样不动；快照下发链路（组件不直绑桥接趋势属性）原样不动；
成绩文本“峰值…”组合项仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）与“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count）原样不动，无独立的单场最长连对
可选项（`longestCorrectStreak` 与 `longest_correct_streak` 与“最长连对”
与 `peakLongestCorrectStreak` 均不进成绩文本）；统计卡片十二卡与最近成绩表
三十四列（首三十一列顺序门禁见本收口，第三十二至三十四列见 Phase 128/129/130
收口）与设置页按日趋势（`build_daily_totals`）一行不动、`longestCorrectStreak` 与
`peakLongestCorrectStreak` 不进该载体；趋势图与最近成绩表、统计卡片互不实例化对方组件。
- 编号说明：Phase 133 的 ADR 是连续的——413（part1），本收口为 414。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakLongestCorrectStreak` 仍为周期内各场最长连对原值的
最大值（取整 1 位小数；缺失 / 非法 / 负值由 `_safe_int` 钳制为 0 不影响最大值；
0 场不影响最大值；无有效场的周期为 0.0；峰值恒 ≥ 同周期平均最长连对、恒 ≤
单场最长连对之和），
单场最长连对仍为事件流内折叠的单场最长连续正确段（SessionStat 实测状态，
默认 0；`__post_init__` 负值钳制为 0；见 ADR-399），缺失 / 非法归 0、
负值钳制为 0 的口径均不动；不把最长连对当成平均连对或正确字数或字准或
平均最长连错，不由既有指标反推显示值（趋势读逐周期峰值原值）；不把
单场列改成趋势峰值；不把 slowChars 明细改成落库单值直显。
- 不改键名与键集：趋势项键集恰五十一项不动，注册表 `history_key`
仍为 `longestCorrectStreak`，`slice_key` 仍为 `longest_correct_streak`；
不给历史记录补字段，不给分片快照补逐周期峰值最长连对（分片快照含
longest_correct_streak 是本轮既有口径）。
- 不改趋势图指标名与顺序：四十九指标顺序不动，本轮不新增第五十指标、
不改轴上限与刻度格式与柱色。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场最长连对列。
- 不改统计卡片与最近成绩表：十二卡顺序、取值与三十四列顺序、取值、
列宽与对齐格式均不动；不给最近成绩表加列。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心趋势图，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场最长连对进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase133_closure.py` 25 项全过；目标组合
（Phase 126 part1 与收口 + Phase 133 part1 与收口 + 网关 + 注册表）97 项全过；
更广组合（全部 `tests/test_phase*.py` + `test_typing_history_gateway.py`）3964 项全过。
新文件 ruff check / format 通过（`ruff format` 规范化后复核全过）。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮两轮完全一致，均为 5948 通过 / 26 失败 / 3 错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
逐项比对：新增失败节点为 0——29 项全部为基线节点，且 5 个
基线节点本轮未复现（均为 ui_probe 环境性节点，Phase 132 小结同款波动）；通过数较 Phase 133-part1
全量 +30（25 项新收口测试全部通过，5 项基线环境性节点本轮复现为通过）。
全量输出存
hidden_files/full_run_part2_phase133.txt（第一轮）与
hidden_files/full_run_part2_phase133_run2.txt（第二轮），均为 -rFE 口径，含错误节点。

## 后续

- Phase 133 收口完成；至此，个人中心趋势图四十九指标（字数 / 总耗时 / 错误字 / 正确字 /
正确率 / 速度 / 场次 / 最高速度 / 键准 / 峰值速度 / 平均峰值速度 /
平均正确率 / 总击键数 / 总修正次数 / 平均修正 / 峰值修正 / 总退格次数 / 总标顶次数 / 平均码长 / 平均打词率 / 峰值码长 / 平均峰值码长 / 峰值击键 / 平均峰值击键 / 平均击键 / 平均有效速度 / 峰值有效速度 / 峰值正确率 / 峰值打词率 / 峰值键准 / 平均错字 / 峰值错字 / 平均退格 / 峰值退格 / 平均标顶 / 峰值标顶 / 平均耗时 / 峰值耗时 / 平均字数 / 峰值字数 / 平均正确字数 / 峰值正确字数 / 平均击键总数 / 峰值击键总数 / 总击键总数 / 平均最慢字耗时 / 平均最长连对 / 平均最长连错 / 峰值最长连对）均已下发并收口；最近成绩表三十四列与统计卡片十二卡亦已全部收口。
个人中心系列至此结束（Phase 133 为最后一期）。用户 2026-11-12 已定方向：
后续 hourly 工作转向 OTT 去中心化文本源（联邦多仓订阅 + 静态注册索引 + 背书治理 +
四级贡献阶梯，零云端服务器资源），计划 D1–D6，设计见
`~/workspace/goals/typetype-ott/files/ott-decentralization-design.md`；
A/B/C（多设备水位同步、52dazi 官方格式、暂停）已搁置，52dazi 官方格式仍为阻塞 backlog。
