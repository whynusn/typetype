# ADR-406: Phase 129 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-12 | 最后验证: 2026-11-12 -->

## 背景

Phase 129-part1（ADR-405）已落地个人中心最近成绩表第三十三列平均连对：
ProfileRecentResults 新增“平均连对”列（表头末位、行末单元格），单场
avgCorrectStreak 原值数值 1 位小数、单位“字”，与速度列同款 1 位小数显示
（见 ADR-259）；缺失 / 非法由网关 `_safe_float` 在落库归一时归 0.0，负值
落库保留、显示侧兜底（与首字耗时列同款，见 ADR-395；与最长连错列负值钳制为
0 不同——平均连对是浮点原值，负值无计数语义但落库保留由显示侧兜底；2.75
原样直通）；0.0 是合法值（无正确字场记 0.0 是落库值本身），显示侧直接显示
0.0，不设“-”哨兵，与错字 / 回改 / 退格等计数列同款（见 ADR-363）；不是最长
连对列——最长连对是连续打对的最大段长，平均连对是各正确段长度的均值；不是字
准列——字准是正确字占比，平均连对是位置分布的均值；不是错字列——错字是单场
错误字总数，平均连对是正确段长度的均值；数值关系不回避：平均连对数值上不大于
最长连对（均值不大于最大值），但两场最长连对相同平均连对仍可不同（段长分布与
最大值无关）；平均连对与错字数无关（错字数只给总数，段划分由错字位置决定）；
平均连对与最慢字耗时无关（慢字是耗时分布，平均连对是正确性分布）；平均连对与
字准无关（字准是正确字占比，平均连对是正确段长度的均值；两场字准相同、平均连对
仍可不同，见下鉴别例）；列是落库原值直显，不是显示侧反推；且与最长连对列配对
（最大值与均值，同速度 / 峰值速度配对，见 ADR-275），与错字列配对（总数与分布，
同速度 / 峰值速度配对，见 ADR-275）；既有三十二列顺序、取值、行高、斑马纹、
键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体
均不动；本轮有后端改动——SessionStat 新增 avg_correct_streak 字段（实测状态，
默认 0.0；`__post_init__` 负值钳制为 0.0，与 first_char_time /
fastest_char_time 同款，`max()` 写法，见 ADR-403；0.0 为合法值，不是哨兵），
事件溯源计量（`typing_events.py`，无新增事件类型：`_apply_text_committed`
内折叠——纯追加路径逐字增量维护已闭合段累计（错字闭合当前正确段、计入累计，
正确字延续当前连续），提交结束时 `_sync_avg_correct_streak` 同步一次；
覆盖 / 替换 / 删除路径调 `_recompute_correct_streak` 按已打文本全量重算
（逐位读 wrong_char_prefix_sum，无条目位置按打断计，同时重算已闭合段累计，
末尾同步平均连对；平均连对无“历史最大值不回退”语义——它是当前已打文本的
函数，删除 / 覆盖后按新文本重算，与最长连对 / 最长连错的峰值语义不同）；
`TypingState` 新增 closed_correct_streak_chars / closed_correct_streak_runs
暂存已闭合正确段的累计字数与段数（计算中间态，不直接落库；`SessionCleared`
与 `TotalCharsSet` 均归零；`states_equal` 的 state_fields 补这两个字段，
score_fields 补 avg_correct_streak）；`verify_replay` 逐项比对覆盖该字段；
`SessionCleared` 与 `TotalCharsSet` 均归零；live 与回放走同一事件流；无
get_history_record 回退路径——数据已在事件流内，未走捕获即无此值，不存在第
二来源，与 ADR-397 的最快字耗时需回退路径不同），注册表末位新增 Metric
（history_key 为 "avgCorrectStreak"、slice_key 为 "avg_correct_streak"、
label 为“平均连对”、unit 为 "字"、history_precision 为 1（数值 1 位小数，
与速度列同款，见 ADR-259；值已在事件流同步时 `round(..., 1)`，落库即 1 位
小数）；分片快照同步新增该键，见 `slice_key`），网关 _normalize_record 补
_safe_float 归一，分片快照同步新增该键；注册表至此 30 项指标全部有
history_key，无一为 None；趋势图不加指标：旧记录无此键、归一为 0，若读
落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，
见 ADR-353）；本轮无趋势均值交叉核对——平均连对不进趋势聚合，趋势平均连对
仍不设指标。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 129 完成：门禁覆盖 ADR-405/406 各一篇、网关记录单场平均连对落库口径（含鉴别例 19.0 字 vs 15.8 字、单场平均连对 / 错字 / 正确字 / 字准 / 最长连对 / 最长连错区分、缺失 /
非法归 0.0 / 负值落库保留显示侧兜底、2.75 原样直通、0.0 是合法值直接显示、趋势聚合不读落库平均连对、注册表 history_key 为
avgCorrectStreak / slice_key 为 avg_correct_streak / label 为“平均连对”/
unit 为 "字" / history_precision 为 1、build_history_record 含
avgCorrectStreak（末键）、build_slice_stats 含 avg_correct_streak（在
longest_wrong_streak 之后、slowChars 之前）、事件溯源计量折叠 0 字 /
三字全对平均连对 3.0 / 错字闭合当前正确段平均连对仍 3.0 / 续打 2 字平均连对
2.5 / 5 字全对后连错 2 字平均连对仍 5.0 再对 1 字平均连对 3.0 / 纯追加增量
闭合累计 5 字 1 段 / 删除与覆盖重算平均连对 2.0 再 3.0 再 5.0 / 覆盖重算平均
连对降为 1.0 / 全错场平均连对 0.0 / clear + 重载重计第二局 5.0 / 百字鉴别例
19.0 vs 15.8 / verify_replay 等价（无回退路径））、最近成绩表
三十三列表头顺序与平均连对列宽 / 对齐 / 格式化 / 行末单元格、其余三十二列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十六指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与平均连对不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场平均连对列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非平均连对，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“平均连对”指标的
history_key 为 avgCorrectStreak、slice_key 为 avg_correct_streak（单场
平均连对进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-405）、unit
为 "字"（数值 1 位小数，见 metrics.py）、history_precision 为 1（数值 1 位小数，
与速度列同款，见 ADR-259）。

编号说明：Phase 129 的 ADR 是连续的——405（part1），本收口为 406。

## 决策

- Phase 129 收口门禁（生产代码零改动）：新增
`tests/test_phase129_closure.py` 收口门禁——ADR-405/406 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、三十三列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 129 已收口完成（ADR-406）；
网关记录单场平均连对落库口径（同速度同耗时同错字同正确字同峰值速度
同正确率同击键总数同回改同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长同平均码长同击键
同有效速度同字准同有效字数同键准同最慢字耗时同慢字个数同慢字总耗时同首字耗时同最快字耗时同最长连对同最长连错两场平均连对 19.0 字与 15.8 字可分、缺失 /
非法由 `_safe_float` 归 0.0、负值落库保留显示侧兜底、2.75 原样直通、0.0 是合法值直接显示、单场平均连对 15.8 字
与单场错字 5 个与单场正确字 95 字与单场字准 95.0% 与单场最长连对 19 字与单场最长连错 1 字区分、趋势聚合不读落库平均连对（周期桶无含
avgCorrectStreak 的键、avgChars 仍由 charNum 派生为 100.0、avgBiaoDings
仍由 biaoDingCount 原值派生为 7.5）、注册表 history_key 为 avgCorrectStreak、
slice_key 为 avg_correct_streak、label 为“平均连对”、unit 为 "字"、
history_precision 为 1、build_history_record 含 avgCorrectStreak（末键）、
build_slice_stats 含 avg_correct_streak（在 longest_wrong_streak 之后、
slowChars 之前）、事件溯源计量（折叠 0 字 / 三字全对平均连对 3.0 / 错字闭合
当前正确段平均连对仍 3.0 / 续打 2 字平均连对 2.5 / 5 字全对后连错 2 字平均
连对仍 5.0 再对 1 字平均连对 3.0 / 纯追加增量闭合累计 5 字 1 段 / 删除与覆盖
重算平均连对 2.0 再 3.0 再 5.0 / 覆盖重算平均连对降为 1.0 / 全错场平均连对
0.0 / clear + 重载重计第二局 5.0 / 百字鉴别例 19.0 vs 15.8 /
verify_replay 等价；无回退路径，
未开始未提交的服务记录平均连对为 0.0））；
最近成绩表三十三列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 /
平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 /
最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对，平均连对末位）与平均连对列表头
（宽 70、右对齐）与 `_formatAvgCorrectStreak`（undefined / null / < 0
以 "-" 兜底，`toFixed(1)` + "字"，0.0 是合法值直接显示，函数内无
`value <= 0` 哨兵守卫，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.avgCorrectStreak`（最长连错单元格之后）与
文件头注释三十三列列举与两处 `Phase 129-part1` 注释；其余三十二列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）与“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count）原样不动，无独立的单场平均连对
可选项（`avgCorrectStreak` 与 `avg_correct_streak` 与“平均连对”
均不进成绩文本）；统计卡片十二卡与趋势图四十六指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`avgCorrectStreak` 与
`avgAvgCorrectStreak` / `peakAvgCorrectStreak` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 129 的 ADR 是连续的——405（part1），本收口为 406。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`avg_correct_streak` 仍为事件流内折叠的单场正确段长度
均值（SessionStat 实测状态，默认 0.0 为合法值；`__post_init__`
负值钳制为 0.0；纯追加路径逐字增量维护已闭合段累计，覆盖 / 替换 / 删除路径全量重算，
平均连对无“历史最大值不回退”语义——它是当前已打文本的函数；无 get_history_record 回退路径，
见 ADR-405），缺失 / 非法归 0.0、负值落库保留显示侧兜底、2.75 原样直通、0.0 是合法值直接
显示的口径均不动；不把错字数或正确字数或字准或最长连对或最长连错当成本列，不由既有列反推显示值
（列读落库原值）；不把单场列改成趋势均值；不把 slowChars 明细改成落库单值直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `avgCorrectStreak`，`slice_key` 仍为 `avg_correct_streak`；不给历史记录补字段，
不给分片快照补平均连对（分片快照含 avg_correct_streak 是本轮既有口径）。
- 不改最近成绩表列名与顺序：三十三列顺序不动，本轮不新增第三十四列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场平均连对列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十六指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场平均连对进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase129_closure.py` 32 项全过；目标组合
（Phase 83 收口与 part1 + Phase 106–129 收口 + Phase 121–129 part1 +
网关 + 注册表，本轮实测口径）778 项全过
（= Phase 128-part2 口径 726 + 32 项新收口 + 20 项 Phase 129-part1）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮两轮均为 5788 通过 / 26 失败 / 3 错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
逐项比对：新增失败节点为 0——29 项全部为基线节点的子集，且 5 个
ui_probe 环境敏感节点（test_app_scenarios_are_sandboxed、
test_scenario_subprocess_env_is_sandboxed、test_no_unexpected_warnings、
test_scenario_engine_reports_failures_selfcheck、
test_scenarios_are_free_of_qml_noise）翻转为通过；test_every_scenario_passes
由基线的 ERROR 变为 FAILED，原因与 Phase 128-part1 全量相同——全部 13 个
场景装配失败 InvalidURL Invalid port ':1]'，属既有环境性失败（与本次改动无关）；用例总数
较 Phase 129-part1 全量 +32（恰为本轮新增的 32 项收口测试且全部通过；
通过数 +32 = 32 新测试，失败 / 错误节点数不变）。
全量输出存
hidden_files/full_run_part2_phase129.txt（第一轮）与
hidden_files/full_run_part2_phase129_run2.txt（第二轮），均为 -rFE 口径，含错误节点。

## 后续

- Phase 129 收口完成；至此，个人中心最近成绩表三十三列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 /
慢字总耗时 / 首字耗时 / 最快字耗时 / 最长连对 / 最长连错 / 平均连对）均已下发并收口，趋势图四十六指标与统计卡片十二卡亦已全部收口。
最近成绩表三十三列已补齐全部 30 个 history_key（注册表至此 30 项全部有
history_key，无一为 None）与三个单场比率（回改率、退格率、标顶率）与一个慢字极值（最慢字耗时）、
一个慢字广度（慢字个数）、一个慢字总和（慢字总耗时）、一个开局耗时（首字耗时）、一个单字流畅极值（最快字耗时）与一对正确性分布极值（最长连对与最长连错）与一个正确性分布均值（平均连对）；个人中心三展示面（趋势图四十六指标、统计卡片十二卡、最近成绩表三十三列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（三十三列已补齐全部落库的单场原值、三个比率、一个慢字极值、一个慢字广度、一个慢字总和、一个开局耗时、一个单字流畅极值、一对正确性分布极值与一个正确性分布均值；再立列需另找单场原值来源，不再是注册表收口）。
