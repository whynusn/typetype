# ADR-380: Phase 116 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 116-part1（ADR-379）已落地个人中心最近成绩表第二十一列字准：
ProfileRecentResults 新增“字准”列（表头末位、行末单元格），单场
accuracy 原值 1 位小数、单位“%”，与键准 / 正确率列同款百分数量纲；
缺失 / 非法 / 负值显示侧以 "-" 兜底（0.0 可直显：错字等于字数的场记 0.0
是落库值本身，与速度同款，见 ADR-259）；不是正确率列——正确率由行内
charNum − wrongNum 派生、字数为 0 的场以 "-" 兜底（见 ADR-283），字准是
落库原值直显；不是逐周期平均正确率 avgAccuracy（各场正确率原值的均值，
见 ADR-281）或逐周期峰值正确率 peakAccuracy（各场正确率原值的最大值，
见 ADR-319）；数值上非空正常场字准等于正确率，但列是落库原值直显——
与正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），
不是显示侧反推；缺失 / 非法由 `_safe_float` 在落库归一时归一为 0.0（见 ADR-275），
负值不归零、显示侧再对 undefined / null / 负值 / NaN 以 "-" 兜底，与峰值速度列
同款双层守卫；既有二十列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动；与 Phase 106–115 不同，本轮有后端改动——
注册表 accuracy 的 history_key 由 None 改为 "accuracy"（分片快照早已有此键），
网关 _normalize_record 补 _safe_float 归一；趋势平均 / 峰值正确率仍由 charNum /
wrongNum 派生，不读落库值——Phase 116 前落库的旧记录无此键、归一为 0.0，
若读落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，
见 ADR-353）；字数为 0 的场不计入趋势均值——落库 accuracy 对无字场
记 100.0，趋势口径不收该约定（见 ADR-379）；本轮订正 ADR-377“逐行完全相同”
判断：该判断只在非空正常场成立，空字场字准列显 "100.0%" 而正确率列显 "-"、
脏数据 wrongNum > charNum 时字准落库负值而正确率钳制为 0.0%。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 116 完成：门禁覆盖 ADR-379/380 各一篇、网关记录单场字准落库口径（含鉴别例 95.0% vs 90.0%、单场速度 / 键准区分、缺失 /
非法归一为 0.0、负值与 0.0 落库保留由显示侧兜底、趋势均值交叉核对
92.5（含空字场落库 100.0 不计入趋势均值）、注册表 history_key 为 accuracy /
slice_key 为 accuracy / label 为“字准”/ unit 为“%”/ history_precision 为 2、
build_history_record 含 accuracy 且无 avgAccuracy / peakAccuracy、
build_slice_stats 含 accuracy）、最近成绩表二十一列表头顺序与字准列宽 /
对齐 / 格式化 / 行末单元格、其余二十列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke）
与“键准”摘要项（key="key_accuracy"，值取 score_data.keyAccuracy，计击键
非计字符，与字准不同，见 ADR-273），均不是本轮新增——本收口只断言二者原样不动，
不给成绩文本加独立的单场字准列；注册表“字准”指标的 history_key 为
accuracy、slice_key 为 accuracy（单场字准进分片快照，与标顶列的
slice_key 为 None 不同，见 ADR-379——分片快照含 accuracy 是 Phase 84/85
以来的既有口径，本轮只把 history_key 由 None 改为 accuracy）、unit 为“%”、
history_precision 为 2。

编号说明：Phase 116 的 ADR 是连续的——379（part1），本收口为 380。

## 决策

- Phase 116 收口门禁（生产代码零改动）：新增
`tests/test_phase116_closure.py` 收口门禁——ADR-379/380 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十一列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 116 已收口完成（ADR-380）；
网关记录单场字准落库口径（同速度同键准同耗时同错字同峰值速度
同正确率同回改同退格同打词率同标顶同峰值击键同最短码长同平均码长同击键两场字准 95.0% 与 90.0% 可分、缺失 /
非法由 `_safe_float` 归一为 0.0、负值与 0.0 落库保留只由显示侧兜底、单场字准
95.0% 与单场速度 100.0 字/分与键准 90.0% 区分、趋势均值
交叉核对 92.5 且均值 = 非空场单场原值之和 / 场次（空字场落库 100.0 不计入）、
注册表 history_key 为 accuracy、slice_key 为 accuracy、label 为“字准”、unit 为
“%”、history_precision 为 2、build_history_record 含 accuracy 且无
avgAccuracy / peakAccuracy、build_slice_stats 含
accuracy 且无 avgAccuracy / peakAccuracy）；
最近成绩表二十一列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准，字准末位）与字准列表头
（宽 70、右对齐）与 `_formatAccuracyValue`（1 位小数 + "%"，
undefined / null / 负值 / NaN 以 "-" 兜底，0.0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.accuracy`（有效速度单元格之后）与
文件头注释二十一列列举与两处 `Phase 116-part1` 注释；其余二十列表头与
峰值速度 / 正确率 / 击键 / 有效速度格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）原样不动，无独立的单场字准
可选项（`"accuracy"` 与 `avgAccuracy` / `peakAccuracy` 与“字准”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`accuracy` 与 `avgAccuracy` /
`peakAccuracy` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 116 的 ADR 是连续的——379（part1），本收口为 380。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`accuracy` 仍为单场字准原值（SessionStat 终值
(char_count − wrong_char_count) / char_count × 100，字数为 0 的场记 100.0），
缺失 / 非法由 `_safe_float` 归一为 0.0、负值显示侧以
"-" 兜底、0.0 可直显的口径均不动；不把单场速度或逐周期平均 / 峰值正确率当成本列，
不由速度、正确率或字数反推；不把单场列改成趋势均值；不把正确率列改成落库原值直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `accuracy`，`slice_key` 仍为 `accuracy`；不给历史记录补字段，
不给分片快照补字准（分片快照含 accuracy 是 Phase 84/85 以来的既有口径）。
- 不改最近成绩表列名与顺序：二十一列顺序不动，本轮不新增第二十二列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场字准列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场字准进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase116_closure.py` 24 项全过；目标组合
（Phase 50–116 part1 与收口共 134 个测试文件 + 网关，
本轮实测口径）2157 项全过
（= Phase 116-part1 口径 2133 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5272 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0；基线中 5 项 ui_probe 环境敏感节点
  （test_app_scenarios_are_sandboxed、test_scenario_subprocess_env_is_sandboxed、
  test_no_unexpected_warnings、test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过，另有
  test_every_scenario_passes 由 ERROR 转为 FAILED（仍为失败节点，非新增）；
  本轮零生产代码改动，上述波动属 ui_probe 环境敏感性（沙箱 / QML 告警 /
  场景自检），不作回归；用例总数较 Phase 116-part1 全量 +24
  （恰为本轮新增的 24 项收口测试且全部通过；通过数 +29 = 24 新测试 + 5 项
  基线节点转过，与失败 / 错误数变化吻合）。全量输出存
  hidden_files/full_phase116_part2.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 116 收口完成；至此，个人中心最近成绩表二十一列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十一列已补齐全部 17 个 history_key（注册表至此无一
history_key 为 None）；个人中心三展示面（趋势图四十五指标、统计卡片
十二卡、最近成绩表二十一列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺。
