# ADR-390: Phase 121 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 121-part1（ADR-389）已落地个人中心最近成绩表第二十六列最慢字耗时：
ProfileRecentResults 新增“最慢字耗时”列（表头末位、行末单元格），单场
slowestCharTime 原值数值 1 位小数、单位“秒”，与耗时列同款秒量纲
（见 ADR-259）；缺失 / 非法由网关 `_safe_float` 在落库
归一时归为 0.0，负值不钳制、落库保留，显示侧以 "-" 兜底（与字准列同款，
见 ADR-379；0.0 可直显：无慢字的场记 0.0 是落库值本身，与速度同款，见
ADR-259；空字场落库 0.0 直显 "0.0秒"，与字准列的空字场 100.0% 不同是
定义不同——最慢字耗时是“最卡单字耗时”，无慢字则无卡顿；字准是“正确占比”，
无字则全对）；不是耗时列——耗时是单场 time 总用时（见 ADR-259），最慢字
耗时是单场慢字条目中的最大单字平均耗时；不是峰值速度列——峰值速度是单场内
峰值速度（字/分，见 ADR-275），最慢字耗时计单字卡顿极值（秒）；不是
slowChars 明细——slowChars 是单场最慢 10 字明细（字，秒），最慢字耗时是
其最大秒数单值；数值上非空正常场最慢字耗时等于 slowChars 各条秒数的最大
值，但列是落库原值直显（与正确率列同款——正确率亦由 charNum /
wrongNum 派生仍独立成列，见 ADR-283），不是显示侧反推；缺失 / 非法 / 负值
口径与字准列同款、与有效字数列的 `_safe_int` 钳制为 0 不同（见 ADR-381）；
既有二十五列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动；与 Phase 120 不同，本轮的
后端改动还含 TypingService.get_history_record 回写慢字条目进 score_data
（`self._state.score_data.slow_chars = slow_chars`，位置在
`build_history_record` 之前）——未走 capture_slow_chars 的回退路径此前只把
现算的慢字条目传给 `build_history_record` 作 slowChars 参数，不回写状态，
注册表取值 `ctx.stat.slowest_char_time` 读 score_data.slow_chars，会与记录
slowChars 读到不同份数据（回退路径下 slowestCharTime 恒 0.0 而 slowChars
非空）；本轮回写后二者同源——注册表末位新增 Metric（history_key 为
"slowestCharTime"、slice_key 为 "slowest_char_time"、label 为“最慢字耗时”、
unit 为 "秒"、history_precision 取派生默认 2 位小数落库），网关 _normalize_record
补 _safe_float 归一，分片快照同步新增该键；趋势图不加指标：旧记录无此键、
归一为 0.0，若读落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount
旧记录口径同款，见 ADR-353）；本轮无趋势均值交叉核对——最慢字耗时不进趋势聚合，
趋势平均慢字耗时仍不设指标（见 ADR-389）。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 121 完成：门禁覆盖 ADR-389/390 各一篇、网关记录单场最慢字耗时落库口径（含鉴别例 1.2 秒 vs 3.5 秒、单场最慢字耗时 / 耗时 / 峰值速度区分、缺失 /
非法归一为 0.0、负值落库保留、0.0 可直显、趋势聚合不读落库最慢字耗时、注册表 history_key 为
slowestCharTime / slice_key 为 slowest_char_time / label 为“最慢字耗时”/
unit 为 "秒" / history_precision 为 2、build_history_record 含
slowestCharTime、build_slice_stats 含 slowest_char_time、回退路径
get_history_record 回写 slow_chars 使二者同源）、最近成绩表
二十六列表头顺序与最慢字耗时列宽 / 对齐 / 格式化 / 行末单元格、其余二十五列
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
非计字符，与最慢字耗时不同，见 ADR-273），均不是本轮新增——本收口只断言二者
原样不动，不给成绩文本加独立的单场最慢字耗时列；成绩文本已有“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count，计标顶次数非最慢字耗时，
见 ADR-367），亦不是本轮新增——本收口只断言其原样不动；注册表“最慢字耗时”指标的
history_key 为 slowestCharTime、slice_key 为 slowest_char_time（单场
最慢字耗时进分片快照，与打词率列的 slice_key 为 None 不同，见 ADR-389）、unit
为 "秒"（秒量纲，见 metrics.py）、history_precision 为 2（派生默认，
与字准 / 键准 / 有效速度列同款，见 ADR-389）。

编号说明：Phase 121 的 ADR 是连续的——389（part1），本收口为 390。

## 决策

- Phase 121 收口门禁（生产代码零改动）：新增
`tests/test_phase121_closure.py` 收口门禁——ADR-389/390 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十六列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 121 已收口完成（ADR-390）；
网关记录单场最慢字耗时落库口径（同速度同耗时同错字同正确字同峰值速度
同正确率同击键总数同回改同回改率同退格同退格率同打词率同标顶同标顶率同峰值击键同最短码长同平均码长同击键
同有效速度同字准同有效字数同键准两场最慢字耗时 1.2 秒与 3.5 秒可分、缺失 /
非法由 `_safe_float` 归一为 0.0、负值落库保留 -5.0、0.0 可直显、单场最慢字耗时 1.2 秒
与单场耗时 60.0 秒与峰值速度 70.0 字/分与 slowChars 明细区分、趋势聚合不读落库最慢字耗时（周期桶无含
slowestCharTime 的键、avgChars 仍由 charNum 派生为 100.0、avgBiaoDings
仍由 biaoDingCount 原值派生为 7.5）、注册表 history_key 为 slowestCharTime、
slice_key 为 slowest_char_time、label 为“最慢字耗时”、unit 为 "秒"、
history_precision 为 2、build_history_record 含 slowestCharTime、
build_slice_stats 含 slowest_char_time、空字场 slowest_char_time 为 0.0、
条目未按耗时降序时仍取最大值 3.5、回退路径 get_history_record 回写
slow_chars 使 slowestCharTime 与 slowChars 同源）；
最近成绩表二十六列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 /
平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率 /
最慢字耗时，最慢字耗时末位）与最慢字耗时列表头
（宽 70、右对齐）与 `_formatSlowestCharTime`（数值 1 位小数 + "秒"，
undefined / null / 负值 / NaN 以 "-" 兜底，0.0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.slowestCharTime`（标顶率单元格之后）与
文件头注释二十六列列举与两处 `Phase 121-part1` 注释；其余二十五列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率 / 标顶率格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）与“标顶”摘要项
（key="biao_ding"，值取 score_data.biao_ding_count）原样不动，无独立的单场最慢字耗时
可选项（`slowestCharTime` 与 `slowest_char_time` 与“最慢字耗时”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`slowestCharTime` 与
`avgSlowestCharTime` / `peakSlowestCharTime` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 121 的 ADR 是连续的——389（part1），本收口为 390。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`slowest_char_time` 仍为单场最慢字耗时原值（SessionStat
终值 max(slow_chars 各条秒数），无慢字场 0.0，不钳制上限），
缺失 / 非法由 `_safe_float` 归一为 0.0、负值落库保留由显示侧兜底、0.0 可直显的口径均不动；不把单场
耗时或峰值速度当成本列，不由 slowChars 明细反推显示值（列读落库原值）；
不把单场列改成趋势均值；不把 slowChars 明细改成落库单值直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `slowestCharTime`，`slice_key` 仍为 `slowest_char_time`；不给历史记录补字段，
不给分片快照补最慢字耗时（分片快照含 slowest_char_time 是本轮既有口径）。
- 不改最近成绩表列名与顺序：二十六列顺序不动，本轮不新增第二十七列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场最慢字耗时列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场最慢字耗时进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase121_closure.py` 24 项全过；目标组合
（全部 Phase 测试文件 + 网关 + 注册表，
本轮实测口径）3469 项全过
（= Phase 121-part1 口径 3445 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5448 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0——29 项中 28 项为基线节点，唯一状态变化的
  一项 test_every_scenario_passes 由 ERROR 转为 FAILED（仍为基线节点，
  非新增，与 Phase 120-part2 同款状态翻转）；基线中另 5 项 ui_probe
  环境敏感节点（test_app_scenarios_are_sandboxed、
  test_scenario_subprocess_env_is_sandboxed、test_no_unexpected_warnings、
  test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过；本轮零生产代码改动，上述波动属
  ui_probe 环境敏感性（沙箱 / QML 告警 / 场景自检），不作回归；用例总数
  较 Phase 121-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过；
  通过数 +24 = 24 新测试，失败 / 错误数不变）。全量输出存
  hidden_files/full_run_part2_phase121.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 121 收口完成；至此，个人中心最近成绩表二十六列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率 / 标顶率 / 最慢字耗时）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十六列已补齐全部 22 个 history_key（注册表至此无一
history_key 为 None）与三个单场比率（回改率、退格率、标顶率）与一个慢字极值（最慢字耗时）；个人中心三展示面（趋势图四十五指标、统计卡片
十二卡、最近成绩表二十六列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（二十六列已补齐全部落库的单场原值、三个比率
与一个慢字极值，下一列候选待下轮立项时定夺——再立列需另找单场原值来源，不再是注册表收口）。
