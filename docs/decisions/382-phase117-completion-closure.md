# ADR-382: Phase 117 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 117-part1（ADR-381）已落地个人中心最近成绩表第二十二列有效字数：
ProfileRecentResults 新增“有效字数”列（表头末位、行末单元格），单场
penalizedCharCount 原值整数计数、单位“字”，与字数 / 错字 / 正确字列同款
整数字数显示（见 ADR-263/267）；缺失 / 非法 / 负值由网关 `_safe_int` 在落库
归一时钳制为 0（与击键总数列同款，见 ADR-359），显示侧再对 undefined /
null / 负值 / NaN 以 "-" 兜底（0 可直显：错字过多致有效字数为 0 的场记 0
是落库值本身，与速度同款，见 ADR-259）；不是正确字列——正确字由行内
charNum − wrongNum 派生、字数为 0 的场以 "-" 兜底（见 ADR-267），有效字数是
落库原值直显；不是整场速度 speed——开关开启后 speed 改用
penalized_char_count 计算（见 ADR-147），有效字数是字数本身不是速度；
数值上非空正常场有效字数等于字数 − 错字 × 5（下限 0），但列是落库原值直显——
与正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），
不是显示侧反推；缺失 / 非法 / 负值由 `_safe_int` 在落库归一时钳制为 0（与
字准列的 `_safe_float` 保留负值不同，见 ADR-379）；既有二十一列顺序、取值、
行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、
快照与明细载体均不动；与 Phase 116 不同，本轮有后端改动——注册表末位新增
Metric（history_key 为 "penalizedCharCount"、slice_key 为
"penalized_char_count"、label 为“有效字数”、history_precision 为 None），
网关 _normalize_record 补 _safe_int 归一，分片快照同步新增该键；趋势图不加
指标：旧记录无此键、归一为 0，若读落库值会把旧场计 0 拉低周期均值（与
Phase 103 keyStrokeCount 旧记录口径同款，见 ADR-353）；本轮无趋势均值
交叉核对——有效字数不进趋势聚合。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 117 完成：门禁覆盖 ADR-381/382 各一篇、网关记录单场有效字数落库口径（含鉴别例 75 字 vs 50 字、单场速度 / 键准区分、缺失 /
非法 / 负值归一为 0、0 可直显、趋势聚合不读落库有效字数、注册表 history_key 为
penalizedCharCount / slice_key 为 penalized_char_count / label 为“有效字数”/
unit 为 "" / history_precision 为 None、build_history_record 含
penalizedCharCount、build_slice_stats 含 penalized_char_count）、最近成绩表
二十二列表头顺序与有效字数列宽 / 对齐 / 格式化 / 行末单元格、其余二十一列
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
非计字符，与有效字数不同，见 ADR-273），均不是本轮新增——本收口只断言二者原样不动，
不给成绩文本加独立的单场有效字数列；注册表“有效字数”指标的 history_key 为
penalizedCharCount、slice_key 为 penalized_char_count（单场有效字数进分片快照，
与标顶列的 slice_key 为 None 不同，见 ADR-381）、unit 为 ""（计数原样输出，
见 metrics.py）、history_precision 为 None。

编号说明：Phase 117 的 ADR 是连续的——381（part1），本收口为 382。

## 决策

- Phase 117 收口门禁（生产代码零改动）：新增
`tests/test_phase117_closure.py` 收口门禁——ADR-381/382 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十二列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 117 已收口完成（ADR-382）；
网关记录单场有效字数落库口径（同速度同键准同耗时同错字同峰值速度
同正确率同回改同退格同打词率同标顶同峰值击键同最短码长同平均码长同击键
同有效速度同字准两场有效字数 75 字与 50 字可分、缺失 / 非法 / 负值由
`_safe_int` 归一为 0、0 可直显、单场有效字数 75 字与单场速度 100.0 字/分
与正确字 95 字区分、趋势聚合不读落库有效字数（周期桶无含 penalized 的键、
avgChars 仍由 charNum 派生为 100.0）、注册表 history_key 为 penalizedCharCount、
slice_key 为 penalized_char_count、label 为“有效字数”、unit 为 ""、
history_precision 为 None、build_history_record 含 penalizedCharCount、
build_slice_stats 含 penalized_char_count）；
最近成绩表二十二列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数，有效字数末位）与有效字数列表头
（宽 70、右对齐）与 `_formatPenalizedCharCount`（整数计数 + "字"，
undefined / null / 负值 / NaN 以 "-" 兜底，0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.penalizedCharCount`（字准单元格之后）与
文件头注释二十二列列举与两处 `Phase 117-part1` 注释；其余二十一列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）原样不动，无独立的单场有效字数
可选项（`penalizedCharCount` 与 `penalized_char_count` 与“有效字数”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`penalizedCharCount` 与
`avgPenalizedCharCount` / `peakPenalizedCharCount` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 117 的 ADR 是连续的——381（part1），本收口为 382。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`penalizedCharCount` 仍为单场有效字数原值（SessionStat
终值 max(0, char_count − wrong_char_count × 5)，见 ADR-147），
缺失 / 非法 / 负值由 `_safe_int` 钳制为 0、0 可直显的口径均不动；不把单场
速度或正确字当成本列，不由速度、正确率或字数反推；不把单场列改成趋势均值；
不把正确字列改成落库原值直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `penalizedCharCount`，`slice_key` 仍为 `penalized_char_count`；不给历史记录补字段，
不给分片快照补有效字数（分片快照含 penalized_char_count 是本轮既有口径）。
- 不改最近成绩表列名与顺序：二十二列顺序不动，本轮不新增第二十三列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场有效字数列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场有效字数进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase117_closure.py` 24 项全过；目标组合
（Phase 50–117 part1 与收口共 137 个测试文件 + 网关，
本轮实测口径）2192 项全过
（= Phase 117-part1 口径 2168 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5307 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0；基线中 5 项 ui_probe 环境敏感节点
  （test_app_scenarios_are_sandboxed、test_scenario_subprocess_env_is_sandboxed、
  test_no_unexpected_warnings、test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过，另有
  test_every_scenario_passes 由 ERROR 转为 FAILED（仍为失败节点，非新增）；
  本轮零生产代码改动，上述波动属 ui_probe 环境敏感性（沙箱 / QML 告警 /
  场景自检），不作回归；用例总数较 Phase 117-part1 全量 +24
  （恰为本轮新增的 24 项收口测试且全部通过；通过数 +24 = 24 新测试，
  与失败 / 错误数变化吻合）。全量输出存
  hidden_files/full_phase117_part2.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 117 收口完成；至此，个人中心最近成绩表二十二列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十二列已补齐全部 18 个 history_key（注册表至此无一
history_key 为 None）；个人中心三展示面（趋势图四十五指标、统计卡片
十二卡、最近成绩表二十二列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺。
