# ADR-374: Phase 113 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 113-part1（ADR-373）已落地个人中心最近成绩表第十八列平均码长：
ProfileRecentResults 新增“平均码长”列（表头末位、行末单元格），单场
codeLength 原值 2 位小数、与峰值速度列同款无单位裸数显示；缺失 / 非法 /
负值 / 0.0 显示侧以 "-" 兜底（0.0 是“无字场”哨兵）；不是单场最短码长
peakCodeLength（键/字，见 ADR-371）——peakCodeLength 是单场内最短码长，
codeLength 是整场平均码长；不是逐周期平均码长 avgCodeLength（各场
codeLength 原值的均值，见 ADR-299），平均码长列是单场原值本身；
数值上 codeLength 等于击键总数 / 字数，但列是落库原值直显——与正确率列
同款（正确率亦由 charNum / wrongNum 派生仍独立成列，见 ADR-283），
不是显示侧反推；缺失 / 非法由 `_safe_float` 在落库归一时归一为 0.0
（见 ADR-275），负值与 0.0 不归零、显示侧再对 undefined / null / 负值 /
0.0 / NaN 以 "-" 兜底，与峰值速度列同款双层守卫、0.0 分支为码长特有
（见 Phase 65 收口与 ADR-299）；既有十七列顺序、取值、行高、斑马纹、键准
着色、右键复制、无记录占位均不动；趋势图、统计卡片、导出、快照与明细
载体均不动；Bridge / 快照 / 页面链路原样不动，后端零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 113 完成：门禁覆盖 ADR-373/374 各一篇、网关记录单场
平均码长落库口径（含鉴别例 3.00 vs 2.50 键/字、单场最短码长 / 峰值速度区分、缺失 /
非法归一为 0.0、负值与 0.0 落库保留由显示侧兜底、趋势均值交叉核对
2.50、注册表 history_key 为 codeLength / slice_key 为 codeLength /
label 为“码长”/ unit 为“键/字”/ history_precision 为 2、
build_history_record 含 codeLength 且无 avgCodeLength /
codeLengthCount、build_slice_stats 含 codeLength）、最近成绩表十八列表头顺序与平均码长列宽 /
对齐 / 格式化 / 行末单元格、其余十七列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
成绩文本已有“码长”摘要项（key="code_length"，值取 score_data.codeLength），
均不是本轮新增——本收口只断言二者原样不动，不给成绩文本加
独立的单场平均码长列；注册表“码长”指标的 history_key 为
codeLength、slice_key 为 codeLength（单场平均码长进分片快照，与标顶列的
slice_key 为 None 不同，见 ADR-373——分片快照含 codeLength 是注册表既有
口径，本轮不改）、unit 为“键/字”、history_precision 为 2。

编号说明：Phase 113 的 ADR 是连续的——373（part1），本收口为 374。

## 决策

- Phase 113 收口门禁（生产代码零改动）：新增
`tests/test_phase113_closure.py` 收口门禁——ADR-373/374 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、十八列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 113 已收口完成（ADR-374）；
网关记录单场平均码长落库口径（同速度同键准同耗时同错字同峰值速度
同正确率同回改同退格同打词率同标顶同峰值击键同最短码长两场平均码长 3.00 与 2.50 键/字可分、缺失 /
非法由 `_safe_float` 归一为 0.0、负值与 0.0 落库保留只由显示侧兜底、单场平均码长
3.00 键/字与单场最短码长 1.80 键/字与峰值速度 70.0 字/分并存不互推、趋势均值
交叉核对 2.50 且均值 = 单场原值之和 / 场次、注册表 history_key 为
codeLength、slice_key 为 codeLength、label 为“码长”、unit 为
“键/字”、history_precision 为 2、build_history_record 含 codeLength 且无
avgCodeLength 与 codeLengthCount、build_slice_stats 含
codeLength 且无 avgCodeLength 与 codeLengthCount）；
最近成绩表十八列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长，平均码长末位）与平均码长列表头
（宽 70、右对齐）与 `_formatCodeLength`（2 位小数无单位裸数，
undefined / null / 负值 / 0.0 / NaN 以 "-" 兜底，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.codeLength`（最短码长单元格之后）与
文件头注释十八列列举与两处 `Phase 113-part1` 注释；其余十七列表头与
峰值速度 / 正确率格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“码长”摘要项
（key="code_length"，值取 score_data.codeLength）原样不动，无独立的单场平均码长
可选项（`avgCodeLength` 与“平均码长”均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`peakCodeLength` 与 `avgPeakCodeLength`
与 `codeLength` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 113 的 ADR 是连续的——373（part1），本收口为 374。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`codeLength` 仍为单场平均码长原值，缺失 /
非法由 `_safe_float` 归一为 0.0、负值与 0.0 显示侧以 "-" 兜底的
口径均不动；不把单场最短码长或逐周期平均码长当成本列，不由击键总数、
耗时或字数反推；不把单场列改成趋势均值。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `codeLength`，`slice_key` 仍为 `codeLength`；不给历史记录补字段，
不给分片快照补平均码长（分片快照含 codeLength 是注册表既有口径）。
- 不改最近成绩表列名与顺序：十八列顺序不动，本轮不新增第十九列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场平均码长列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场平均码长进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase113_closure.py` 24 项全过；目标组合
（Phase 50–113 part1 与收口共 127 个测试文件 + 网关，
本轮实测口径）2052 项全过
（= Phase 113-part1 口径 2028 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5162 通过 / 28 失败 / 6
  错误；失败与错误事件 34 项按节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对逐项相同（diff 为空），新增失败节点为 0；用例总数较
  Phase 113-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 113 收口完成；至此，个人中心最近成绩表十八列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长）均已下发并收口，
趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表十八列已补齐全部独立落库的单场计数与比率及单场峰值击键、
单场最短码长与单场平均码长，下一列需另寻立项依据。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺。
