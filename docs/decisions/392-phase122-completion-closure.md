# ADR-392: Phase 122 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 122-part1（ADR-391）已落地个人中心最近成绩表第二十七列慢字个数：
ProfileRecentResults 新增“慢字个数”列（表头末位、行末单元格），单场
slowCharCount 原值整数计数、单位“个”，与标顶列同款整数量纲
（见 ADR-367）；缺失 / 非法 / 负值由网关 `_safe_int` 在落库
归一时钳制为 0（与退格次数列同款，见 ADR-363；与字准列的 `_safe_float`
不同，见 ADR-379；0 可直显：无慢字的场记 0 是落库值本身，与速度同款，
见 ADR-259）；不是最慢字耗时列——最慢字耗时是单场慢字条目中的最大单字
平均耗时（秒，见 ADR-389），慢字个数是其条目数；不是 slowChars 明细——
slowChars 是单场最慢 10 字明细（字，秒），慢字个数是其条目数单值；数值上
非空正常场慢字个数等于 slowChars 的条目数，但列是落库原值直显（与正确率
列同款——正确率亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），
不是显示侧反推；缺失 / 非法 / 负值口径与退格次数列同款、与字准列的
`_safe_float` 保留负值不同（见 ADR-379）；既有二十六列顺序、取值、行高、
斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动；本轮有后端改动——SessionStat 新增 slow_char_count
属性（len(slow_chars)，无慢字场 0，慢字条目至多 10 条、连续慢字成词合并计
1 条），注册表末位新增 Metric（history_key 为 "slowCharCount"、slice_key
为 "slow_char_count"、label 为“慢字个数”、unit 为 "个"、history_precision
为 None（计数类原样输出，与回改 / 退格 / 标顶计数同款）），网关
_normalize_record 补 _safe_int 归一，分片快照同步新增该键；TypingService
无改动——Phase 121 已在 get_history_record 回写慢字条目进 score_data，
注册表取值与记录 slowChars 同源；趋势图不加指标：旧记录无此键、归一为 0，
若读落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录
口径同款，见 ADR-353）；本轮无趋势均值交叉核对——慢字个数不进趋势聚合，
趋势平均慢字个数仍不设指标（见 ADR-391）。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 122 完成：门禁覆盖 ADR-391/392 各一篇、网关记录单场慢字个数落库口径（含鉴别例 1 个 vs 8 个、单场慢字个数 / 最慢字耗时区分、缺失 /
非法 / 负值钳制为 0、0 可直显、趋势聚合不读落库慢字个数、注册表 history_key 为
slowCharCount / slice_key 为 slow_char_count / label 为“慢字个数”/
unit 为 "个" / history_precision 为 None、build_history_record 含
slowCharCount（末键）、build_slice_stats 含 slow_char_count、回退路径
get_history_record 回写 slow_chars 使二者同源）、最近成绩表
二十七列表头顺序与慢字个数列宽 / 对齐 / 格式化 / 行末单元格、其余二十六列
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
非计字符，与慢字个数不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场慢字个数列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非慢字个数，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“慢字个数”指标的
history_key 为 slowCharCount、slice_key 为 slow_char_count（单场
慢字个数进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-391）、unit
为 "个"（整数量纲，见 metrics.py）、history_precision 为 None（计数类原样
输出，与回改 / 退格 / 标顶计数同款，见 ADR-391）。

编号说明：Phase 122 的 ADR 是连续的——391（part1），本收口为 392。

## 决策

- Phase 122 收口门禁（生产代码零改动）：新增
`tests/test_phase122_closure.py` 收口门禁——ADR-391/392 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十七列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 122 已收口完成（ADR-392）；
网关记录单场慢字个数落库口径（同速度同耗时同错字同正确字同峰值速度
同正确率同击键总数同回改同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长同平均码长同击键
同有效速度同字准同有效字数同键准同最慢字耗时两场慢字个数 1 个与 8 个可分、缺失 /
非法 / 负值由 `_safe_int` 钳制为 0、0 可直显、单场慢字个数 1 个
与单场最慢字耗时 1.2 秒与单场耗时 60.0 秒与峰值速度 70.0 字/分与 slowChars 明细区分、趋势聚合不读落库慢字个数（周期桶无含
slowCharCount 的键、avgChars 仍由 charNum 派生为 100.0、avgBiaoDings
仍由 biaoDingCount 原值派生为 7.5）、注册表 history_key 为 slowCharCount、
slice_key 为 slow_char_count、label 为“慢字个数”、unit 为 "个"、
history_precision 为 None、build_history_record 含 slowCharCount（末键）、
build_slice_stats 含 slow_char_count、空字场 slow_char_count 为 0、
条目未按耗时降序时个数仍为条目数 2、回退路径 get_history_record 回写
slow_chars 使 slowCharCount 与 slowChars 同源）；
最近成绩表二十七列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 /
平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 /
最慢字耗时 / 慢字个数，慢字个数末位）与慢字个数列表头
（宽 70、右对齐）与 `_formatSlowCharCount`（Math.trunc 取整 + "个"，
undefined / null / 负值 / NaN 以 "-" 兜底，0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.slowCharCount`（最慢字耗时单元格之后）与
文件头注释二十七列列举与两处 `Phase 122-part1` 注释；其余二十六列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）与“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count）原样不动，无独立的单场慢字个数
可选项（`slowCharCount` 与 `slow_char_count` 与“慢字个数”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`slowCharCount` 与
`avgSlowCharCount` / `peakSlowCharCount` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 122 的 ADR 是连续的——391（part1），本收口为 392。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`slow_char_count` 仍为单场慢字个数原值（SessionStat
终值 len(slow_chars)，无慢字场 0，条目上限 10、连续慢字成词合并计 1 条），
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0、0 可直显的口径均不动；不把最慢
字耗时或 slowChars 明细当成本列，不由 slowChars 明细反推显示值（列读落库原值）；
不把单场列改成趋势均值；不把 slowChars 明细改成落库单值直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `slowCharCount`，`slice_key` 仍为 `slow_char_count`；不给历史记录补字段，
不给分片快照补慢字个数（分片快照含 slow_char_count 是本轮既有口径）。
- 不改最近成绩表列名与顺序：二十七列顺序不动，本轮不新增第二十八列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场慢字个数列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场慢字个数进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase122_closure.py` 24 项全过；目标组合
（Phase 83 收口与 part1 + Phase 106–121 收口 + Phase 122-part1 + 网关 +
注册表，本轮实测口径）462 项全过
（= Phase 122-part1 口径 438 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5484 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0——29 项全部为基线节点；基线中另 5 项 ui_probe
  环境敏感节点（test_app_scenarios_are_sandboxed、
  test_scenario_subprocess_env_is_sandboxed、test_no_unexpected_warnings、
  test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过；本轮零生产代码改动，上述波动属
  ui_probe 环境敏感性（沙箱 / QML 告警 / 场景自检），不作回归；用例总数
  较 Phase 122-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过；
  通过数 +29 = 24 新测试 + 5 项基线节点转通过，失败 / 错误节点数 -5）。
全量输出存
hidden_files/full_run_part2_phase122.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 122 收口完成；至此，个人中心最近成绩表二十七列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时 / 慢字个数）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十七列已补齐全部 23 个 history_key（注册表至此 23 项全部有
history_key，无一为 None）与三个单场比率（回改率、退格率、标顶率）与一个慢字极值（最慢字耗时）与一个慢字广度（慢字个数）；个人中心三展示面（趋势图四十五指标、统计卡片十二卡、最近成绩表二十七列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（慢字总耗时留作后续列候选——慢字
总耗时是 slowChars 各条秒数之和，与最慢字耗时同源同量纲，本轮先立更能
区分“卡得广还是卡得深”的条目数；再立列需另找单场原值来源，不再是注册表收口）。
