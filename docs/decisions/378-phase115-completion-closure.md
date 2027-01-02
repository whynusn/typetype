# ADR-378: Phase 115 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 115-part1（ADR-377）已落地个人中心最近成绩表第二十列有效速度：
ProfileRecentResults 新增“有效速度”列（表头末位、行末单元格），单场
effectiveSpeed 原值 1 位小数、与速度列同款无单位裸数显示；缺失 / 非法 /
负值显示侧以 "-" 兜底（0.0 可直显：speed 为 0 的场记 0.0 是落库值本身，
与速度同款，见 ADR-259）；不是整场速度 speed（字/分，见 ADR-259），也不是
逐周期平均有效速度 avgEffectiveSpeed（各场有效速度派生值的均值，见 ADR-315）
或逐周期峰值有效速度 peakEffectiveSpeed（各场有效速度派生值的最大值，见
ADR-317）；数值上 effectiveSpeed 等于速度 × 正确率 / 100，但列是落库原值直显——
与正确率列同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），
不是显示侧反推；缺失 / 非法由 `_safe_float` 在落库归一时归一为 0.0（见 ADR-275），
负值不归零、显示侧再对 undefined / null / 负值 / NaN 以 "-" 兜底，与峰值速度列
同款双层守卫；既有十九列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；
趋势图、统计卡片、导出、快照与明细载体均不动；与 Phase 106–114 不同，本轮有后端改动——
注册表 effectiveSpeed 的 history_key 由 None 改为 "effectiveSpeed"（分片快照早已有此键），
网关 _normalize_record 补 _safe_float 归一；趋势平均 / 峰值有效速度仍由 speed 与
charNum / wrongNum 派生，不读落库值——Phase 115 前落库的旧记录无此键、归一为 0.0，
若读落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录口径同款，
见 ADR-353）。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 115 完成：门禁覆盖 ADR-377/378 各一篇、网关记录单场有效速度落库口径（含鉴别例 95.0 vs 90.0 字/分、单场速度 / 正确率区分、缺失 /
非法归一为 0.0、负值与 0.0 落库保留由显示侧兜底、趋势均值交叉核对
92.5、注册表 history_key 为 effectiveSpeed / slice_key 为 effectiveSpeed /
label 为“有效速度”/ unit 为“字/分”/ history_precision 为 2、
build_history_record 含 effectiveSpeed 且无 avgEffectiveSpeed、
build_slice_stats 含 effectiveSpeed）、最近成绩表二十列表头顺序与有效速度列宽 /
对齐 / 格式化 / 行末单元格、其余十九列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“击键”摘要项（key="key_stroke"，值取 score_data.keyStroke），
均不是本轮新增——本收口只断言二者原样不动，不给成绩文本加
独立的单场有效速度列；注册表“有效速度”指标的 history_key 为
effectiveSpeed、slice_key 为 effectiveSpeed（单场有效速度进分片快照，与标顶列的
slice_key 为 None 不同，见 ADR-377——分片快照含 effectiveSpeed 是 Phase 84/85
以来的既有口径，本轮只把 history_key 由 None 改为 effectiveSpeed）、unit 为“字/分”、
history_precision 为 2。

编号说明：Phase 115 的 ADR 是连续的——377（part1），本收口为 378。

## 决策

- Phase 115 收口门禁（生产代码零改动）：新增
`tests/test_phase115_closure.py` 收口门禁——ADR-377/378 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 115 已收口完成（ADR-378）；
网关记录单场有效速度落库口径（同速度同键准同耗时同错字同峰值速度
同正确率同回改同退格同打词率同标顶同峰值击键同最短码长同平均码长同击键两场有效速度 95.0 与 90.0 字/分可分、缺失 /
非法由 `_safe_float` 归一为 0.0、负值与 0.0 落库保留只由显示侧兜底、单场有效速度
95.0 字/分与单场速度 100.0 字/分与正确率 95.0% 区分、趋势均值
交叉核对 92.5 且均值 = 单场原值之和 / 场次、注册表 history_key 为
effectiveSpeed、slice_key 为 effectiveSpeed、label 为“有效速度”、unit 为
“字/分”、history_precision 为 2、build_history_record 含 effectiveSpeed 且无
avgEffectiveSpeed、build_slice_stats 含
effectiveSpeed 且无 avgEffectiveSpeed）；
最近成绩表二十列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度，有效速度末位）与有效速度列表头
（宽 70、右对齐）与 `_formatEffectiveSpeed`（1 位小数无单位裸数，
undefined / null / 负值 / NaN 以 "-" 兜底，0.0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.effectiveSpeed`（击键单元格之后）与
文件头注释二十列列举与两处 `Phase 115-part1` 注释；其余十九列表头与
峰值速度 / 正确率 / 击键格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）原样不动，无独立的单场有效速度
可选项（`effectiveSpeed` 与 `avgEffectiveSpeed` / `peakEffectiveSpeed` 与“有效速度”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`peakEffectiveSpeed` 与 `avgEffectiveSpeed`
与 `effectiveSpeed` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 115 的 ADR 是连续的——377（part1），本收口为 378。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`effectiveSpeed` 仍为单场有效速度原值（SessionStat 终值
speed × accuracy / 100），缺失 / 非法由 `_safe_float` 归一为 0.0、负值显示侧以
"-" 兜底、0.0 可直显的口径均不动；不把单场速度或逐周期平均 / 峰值有效速度当成本列，
不由速度、正确率或字数反推；不把单场列改成趋势均值。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `effectiveSpeed`，`slice_key` 仍为 `effectiveSpeed`；不给历史记录补字段，
不给分片快照补有效速度（分片快照含 effectiveSpeed 是 Phase 84/85 以来的既有口径）。
- 不改最近成绩表列名与顺序：二十列顺序不动，本轮不新增第二十一列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场有效速度列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场有效速度进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase115_closure.py` 24 项全过；目标组合
（Phase 50–115 part1 与收口共 132 个测试文件 + 网关，
本轮实测口径）2122 项全过
（= Phase 115-part1 口径 2098 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5237 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0；基线中 5 项 ui_probe 环境敏感节点
  （test_app_scenarios_are_sandboxed、test_scenario_subprocess_env_is_sandboxed、
  test_no_unexpected_warnings、test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过，另有
  test_every_scenario_passes 由 ERROR 转为 FAILED（仍为失败节点，非新增）；
  本轮零生产代码改动，上述波动属 ui_probe 环境敏感性（沙箱 / QML 告警 /
  场景自检），不作回归；用例总数较 Phase 115-part1 全量 +24
  （恰为本轮新增的 24 项收口测试且全部通过；通过数 +29 = 24 新测试 + 5 项
  基线节点转过，与失败 / 错误数变化吻合）。全量输出存
  hidden_files/full_phase115_part2.txt（-rfE 口径，含错误节点）。
  注：全量初跑时本收口的 2 项 ADR 断言因 ADR-378 与 ARCHITECTURE.md
  尚未落盘而失败（5235 通过 / 28 失败 / 3 错误）；落盘后复跑，
  上述 2 项转过，全量数字以复跑为准。

## 后续

- Phase 115 收口完成；至此，个人中心最近成绩表二十列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度）均已下发并收口，
趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十列已补齐全部 16 个 history_key（注册表至此仅剩 accuracy
一项 history_key 为 None——字准与正确率列逐行相同，立列价值待定夺）。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺。
