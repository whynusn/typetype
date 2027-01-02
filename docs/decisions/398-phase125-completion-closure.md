# ADR-398: Phase 125 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 125-part1（ADR-397）已落地个人中心最近成绩表第三十列最快字耗时：
ProfileRecentResults 新增“最快字耗时”列（表头末位、行末单元格），单场
fastestCharTime 原值数值 2 位小数、单位“秒”，与最慢字耗时列同款秒数量纲
（见 ADR-389）；缺失 / 非法由网关 `_safe_float` 在落库归一时归 0.0，
负值落库保留、显示侧兜底（与首字耗时列同款，见 ADR-395；0.0 是
“未测得”哨兵，显示侧以 "-" 兜底，与首字耗时列同款，见 ADR-395，与最慢字耗时列
0.0 可直显不同，见 ADR-389）；精度是关键口径：最快字值落在 0.0–0.5 秒区间，
1 位小数会把真实 0.04 秒抹成 0.0 与“未测得”哨兵重合，故服务侧 round(..., 2)、
注册表 history_precision 显式写 2、显示侧 toFixed(2)；不是耗时列——耗时是单场
time 总用时（见 ADR-259），最快字耗时计单字平均耗时的最小值；不是最慢字耗时列——
最慢字耗时是单场慢字条目中的最大单字平均耗时（秒，见 ADR-389），最快字耗时是
全量单字的最小单字平均耗时；不是 slowChars 明细——slowChars 是单场最慢 10 字明细
（字，秒），最快字耗时与慢字条目无关（快字不在慢字阈值内）；数值关系不回避：
最快字耗时数值上不大于最慢字耗时（同一分布的最小值不大于最大值），但两场最慢字
耗时相同最快字耗时仍可不同（分布的下极值与上极值无关）；最快字耗时与首字耗时无关
（首字未必是最快字，最快字也未必是首字）；列是落库原值直显，不是显示侧反推；且与
最慢字耗时列配对（单字耗时分布的两极，同速度 / 峰值速度配对，见 ADR-275）；
既有二十九列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动；本轮有后端改动——SessionStat 新增
fastest_char_time 字段（实测状态，默认 0.0 为“未测得”哨兵；`__post_init__`
负值钳制为 0.0，与 first_char_time 同款），事件溯源计量
（`typing_events.py` 新增 FastestCharCaptured 事件，`time_seconds` 字段：
`TypingService.capture_slow_chars` 同调用点随慢字条目一并捕获——先
`_record(SlowCharsCaptured(...))`，再 `get_fastest_char_time()` 取最小值并
`_record(FastestCharCaptured(time_seconds=...))`，须在 `flush_char_stats`
之前调用，否则 `_dirty` 被清空后无法获取；`getattr` 守卫兼容只有
`get_slow_entries` 的旧测试桩；`apply_event` 落值进
`score_data.fastest_char_time`；`verify_replay` 逐项比对覆盖该字段；
`SessionCleared` 与 `TotalCharsSet` 均归零；live 与回放走同一事件流），
注册表末位新增 Metric（history_key 为 "fastestCharTime"、slice_key
为 "fastest_char_time"、label 为“最快字耗时”、unit 为 "秒"、history_precision
显式写 2（默认亦为 2，但本轮精度是关键口径，显式写出防后人误改为 1）），网关
_normalize_record 补 _safe_float 归一，分片快照同步新增该键；注册表至此 26 项指标
全部有 history_key，无一为 None；`TypingService.get_history_record` 回退路径：
未走捕获时现算最快字耗时并回写进 score_data（镜像 slow_chars 回退写法，
见 ADR-389），已捕获场不重算（只计一次）；回退回写是读时状态同步，不在事件日志内，
故测试中不对回退值 assert verify_replay（与 slow_chars 回退同款，Phase 121
亦未对回退路径 assert verify_replay）；趋势图不加指标：旧记录无此键、
归一为 0，若读落库值会把旧场计 0 拉低周期均值（与 Phase 103
keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值交叉核对——最快字耗时
不进趋势聚合，趋势平均最快字耗时仍不设指标（见 ADR-397）。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 125 完成：门禁覆盖 ADR-397/398 各一篇、网关记录单场最快字耗时落库口径（含鉴别例 0.1 秒 vs 0.3 秒、单场最快字耗时 / 耗时 / 最慢字耗时 / 首字耗时区分、缺失 /
非法归 0.0、负值落库保留、0.0 是哨兵显示 "-"、精度 2 位小数、趋势聚合不读落库最快字耗时、注册表 history_key 为
fastestCharTime / slice_key 为 fastest_char_time / label 为“最快字耗时”/
unit 为 "秒" / history_precision 显式写 2、build_history_record 含
fastestCharTime（末键）、build_slice_stats 含 fastest_char_time（在
first_char_time 之后、slowChars 之前）、事件溯源计量捕获 0.04 秒 /
单字平均最小值 0.05 秒非单次最快击键 0.04 秒 / 回退路径现算 0.09 秒后桩值改 0.15
仍为 0.09 / clear + 重载重计第二局 0.25 秒 / verify_replay 等价（捕获路径；
回退回写不在事件日志内，不 assert verify_replay））、最近成绩表
三十列表头顺序与最快字耗时列宽 / 对齐 / 格式化 / 行末单元格、其余二十九列
与行为原样不动、快照下发链路（Bridge → ProfileSnapshot → ProfilePage →
ProfileRecentResults）与统计卡片十二卡与趋势图四十五指标与设置页按日趋势与
成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与最快字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场最快字耗时列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非最快字耗时，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“最快字耗时”指标的
history_key 为 fastestCharTime、slice_key 为 fastest_char_time（单场
最快字耗时进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-397）、unit
为 "秒"（秒数量纲，见 metrics.py）、history_precision 显式写 2（本轮精度是关键口径，
显式写出防后人误改为 1，见 ADR-397）。

编号说明：Phase 125 的 ADR 是连续的——397（part1），本收口为 398。

## 决策

- Phase 125 收口门禁（生产代码零改动）：新增
`tests/test_phase125_closure.py` 收口门禁——ADR-397/398 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、三十列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 125 已收口完成（ADR-398）；
网关记录单场最快字耗时落库口径（同速度同耗时同错字同正确字同峰值速度
同正确率同击键总数同回改同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长同平均码长同击键
同有效速度同字准同有效字数同键准同最慢字耗时同慢字个数同慢字总耗时同首字耗时两场最快字耗时 0.1 秒与 0.3 秒可分、缺失 /
非法由 `_safe_float` 归 0.0、负值落库保留 -5.0、0.0 是哨兵显示 "-"、单场最快字耗时 0.1 秒
与单场耗时 60.0 秒与单场最慢字耗时 1.2 秒与首字耗时 0.8 秒与峰值速度 70.0 字/分与 slowChars 明细区分、趋势聚合不读落库最快字耗时（周期桶无含
fastestCharTime 的键、avgChars 仍由 charNum 派生为 100.0、avgBiaoDings
仍由 biaoDingCount 原值派生为 7.5）、注册表 history_key 为 fastestCharTime、
slice_key 为 fastest_char_time、label 为“最快字耗时”、unit 为 "秒"、
history_precision 显式写 2、build_history_record 含 fastestCharTime（末键）、
build_slice_stats 含 fastest_char_time（在 first_char_time 之后、
slowChars 之前）、空字场 fastest_char_time 为 0.0、回退路径（未走捕获时
get_history_record 现算 0.09 秒并回写，桩值改 0.15 后仍为 0.09；回退回写
不在事件日志内，不 assert verify_replay）、事件溯源计量
（捕获 0.04 秒、单字平均最小值 0.05 秒非单次最快击键 0.04 秒、
clear + 重载重计第二局 0.25 秒，verify_replay 均等价）；
最近成绩表三十列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 /
平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 /
最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时 / 最快字耗时，最快字耗时末位）与最快字耗时列表头
（宽 70、右对齐）与 `_formatFastestCharTime`（undefined / null / <= 0 /
NaN 以 "-" 兜底，`toFixed(2)` + "秒"，0.0 是哨兵显示 "-"，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.fastestCharTime`（首字耗时单元格之后）与
文件头注释三十列列举与两处 `Phase 125-part1` 注释；其余二十九列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 / 慢字总耗时 / 首字耗时格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）与“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count）原样不动，无独立的单场最快字耗时
可选项（`fastestCharTime` 与 `fastest_char_time` 与“最快字耗时”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`fastestCharTime` 与
`avgFastestCharTime` / `peakFastestCharTime` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 125 的 ADR 是连续的——397（part1），本收口为 398。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`fastest_char_time` 仍为事件流计量的单场单字流畅极值
（SessionStat 实测状态，默认 0.0 为“未测得”哨兵，`__post_init__`
负值钳制为 0.0；capture_slow_chars 同调用点随慢字条目一并捕获，
取全量单字平均耗时最小值 round(..., 2)，只计一次；回退路径现算并回写，
见 ADR-397），缺失 / 非法归 0.0、负值落库保留、0.0 是哨兵显示 "-" 与
2 位小数精度的口径均不动；不把耗时或最慢字耗时或首字耗时或 slowChars
明细当成本列，不由既有列反推显示值（列读落库原值）；
不把单场列改成趋势均值；不把 slowChars 明细改成落库单值直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `fastestCharTime`，`slice_key` 仍为 `fastest_char_time`；不给历史记录补字段，
不给分片快照补最快字耗时（分片快照含 fastest_char_time 是本轮既有口径）。
- 不改最近成绩表列名与顺序：三十列顺序不动，本轮不新增第三十一列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场最快字耗时列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场最快字耗时进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase125_closure.py` 28 项全过；目标组合
（Phase 83 收口与 part1 + Phase 106–124 收口 + Phase 121/122/123/124-part1 +
Phase 125-part1 + 注册表，本轮实测口径）587 项全过
（= Phase 125-part1 口径 559 + 28 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5604 通过 / 28 失败 / 6 错误；失败与错误节点 34 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
逐项比对：新增失败节点为 0——34 项全部为基线节点，且 FAILED / ERROR
种类与基线逐项一致；失败 / 错误节点集与 Phase 125-part1 全量完全一致
（本轮无 ui_probe 环境敏感节点翻转；Phase 125-part1 全量中 5 项
ui_probe 节点曾由通过转为失败 / 错误，属既往波动）；用例总数
较 Phase 125-part1 全量 +28（恰为本轮新增的 28 项收口测试且全部通过；
通过数 +28 = 28 新测试，失败 / 错误节点数不变）。
全量输出存
hidden_files/full_run_part2_phase125.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 125 收口完成；至此，个人中心最近成绩表三十列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数 /
慢字总耗时 / 首字耗时 / 最快字耗时）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表三十列已补齐全部 26 个 history_key（注册表至此 26 项全部有
history_key，无一为 None）与三个单场比率（回改率、退格率、标顶率）与一个慢字极值（最慢字耗时）、
一个慢字广度（慢字个数）、一个慢字总和（慢字总耗时）、一个开局耗时（首字耗时）与一个单字流畅极值（最快字耗时）；个人中心三展示面（趋势图四十五指标、统计卡片十二卡、最近成绩表三十列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（三十列已补齐全部落库的单场原值、三个比率、一个慢字极值、一个慢字广度、一个慢字总和、一个开局耗时与一个单字流畅极值；
再立列需另找单场原值来源，不再是注册表收口）。
