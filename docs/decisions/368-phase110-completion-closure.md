# ADR-368: Phase 110 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 110-part1（ADR-367）已落地个人中心最近成绩表第十五列标顶：
ProfileRecentResults 新增“标顶”列（表头末位、行末单元格），单场
biaoDingCount 原值整显、单位“次”；缺失 / 非法 / 负值显示侧以 "-"
兜底；不是回改次数 correctionCount（次，见 ADR-361）——correctionCount 只计
回改动作，biaoDingCount 只计标顶次数；不是逐周期总标顶次数 biaoDings——biaoDings 是各场 biaoDingCount 原值的和（见 ADR-297），标顶列是单场
原值本身；不是逐周期平均标顶次数 avgBiaoDings——avgBiaoDings 是各场
biaoDingCount 原值的均值（见 ADR-337），标顶列是单场原值本身；不是逐周期
峰值标顶次数 peakBiaoDings——peakBiaoDings 是各场原值的最大值（见 ADR-339），
标顶列是单场原值本身；缺失 / 非法 / 负值由 `_safe_int` 在落库归一时钳制
为 0（见 ADR-297），显示侧再对 undefined / null / 负值 / NaN 以 "-"
兜底，与退格列同款双层守卫（见 Phase 108 收口）；既有十四列顺序、取值、
行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、
导出、快照与明细载体均不动；Bridge / 快照 / 页面链路原样不动，后端零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 110 完成：门禁覆盖 ADR-367/368 各一篇、网关记录单场
标顶次数落库口径（含鉴别例 3 次 vs 0 次、回改 / 退格区分、缺失 / 非法 /
负值钳制为 0、趋势总量 / 均值 / 峰值交叉核对 4 / 2.0 / 3.0、注册表
history_key 为 biaoDingCount / slice_key 为 None / 无 unit /
build_history_record 含 biaoDingCount 且无 biaoDings / avgBiaoDings /
peakBiaoDings、build_slice_stats 不含 biaoDingCount 与
biao_ding_count）、最近成绩表十五列表头顺序与标顶列宽 /
对齐 / 格式化 / 行末单元格、其余十四列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“标顶”项是 ADR-148 可定制成绩文本 11 项可选项之一
（key "biao_ding"，值取单场 biao_ding_count，单位“次”、格式 "d"——
与最近成绩表标顶列的单位“次”与整显同款口径），不是本轮新增——
本收口只断言该可选项与“峰值…”组合项均不动，不给成绩文本加
独立的单场标顶列；注册表“标顶”指标的 history_key 为 biaoDingCount、
slice_key 为 None（单场标顶次数不进分片快照，与退格列的 slice_key 为
backspace_count 不同，见 ADR-363）、无 unit、history_precision 为 None。

编号说明：Phase 110 的 ADR 是连续的——367（part1），本收口为 368。

## 决策

- Phase 110 收口门禁（生产代码零改动）：新增
`tests/test_phase110_closure.py` 收口门禁——ADR-367/368 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、十五列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 110 已收口完成（ADR-368）；
网关记录单场标顶次数落库口径（同速度同键准同字数同耗时同错字同峰值速度
同正确率同击键总数同回改同退格同打词率两场标顶次数 3 次与 0 次可分、缺失 /
非法 / 负值由 `_safe_int` 钳制为 0、单场标顶次数 3 次与回改 5 次与退格
10 键并存不互推、趋势总量 / 均值 / 峰值交叉核对 4 / 2.0 / 3.0 且均值 =
单场原值之和 / 场次、注册表 history_key 为 biaoDingCount、slice_key 为 None、
无 unit、history_precision 为 None、build_history_record 含 biaoDingCount 且无
biaoDings 与 avgBiaoDings 与 peakBiaoDings、build_slice_stats 不含
biaoDingCount 与 biao_ding_count 与 biaoDings 与 avgBiaoDings 与
peakBiaoDings）；
最近成绩表十五列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶，标顶末位）与标顶列表头
（宽 70、右对齐）与 `_formatBiaoDingCount`（整显 + “次”，
undefined / null / 负值 / NaN 以 "-" 兜底，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.biaoDingCount`（打词率单元格之后）与
文件头注释十五列列举与两处 `Phase 110-part1` 注释；其余十四列表头与
峰值速度 / 正确率格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，可定制“标顶”可选项
（key "biao_ding"，单位“次”、格式 "d"）原样不动，不走最近成绩表列；
统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`biaoDings` 与 `avgBiaoDings` 与
`peakBiaoDings` 与 `biaoDingCount` 不进该载体；趋势图与最近成绩表
互不实例化对方组件。
- 编号说明：Phase 110 的 ADR 是连续的——367（part1），本收口为 368。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`biaoDingCount` 仍为单场标顶次数原值，缺失 /
非法 / 负值由 `_safe_int` 钳制为 0、显示侧以 "-" 兜底的
口径均不动；不把回改或退格或逐周期总 / 平均 / 峰值标顶次数当成本列，不由速度、
字数或键准反推；不把单场列改成趋势总量或均值或峰值。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `biaoDingCount`，`slice_key` 仍为 None；不给历史记录补字段，
不给分片快照补标顶次数。
- 不改最近成绩表列名与顺序：十五列顺序不动，本轮不新增第十六列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场标顶列；成绩文本
“标顶”可选项的单位“次”与格式 "d" 不动。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场标顶次数只进历史记录，不进分片快照与明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase110_closure.py` 24 项全过；目标组合
（Phase 50–110 part1 与收口共 122 个测试文件 + 网关，
本轮实测口径）1947 项全过
（= Phase 110-part1 口径 1923 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项
比对：本轮 5057 通过 / 28 失败 / 6 错误；失败与错误事件 34 项按节点 ID
与 34 项基线 `fail_after.txt` 逐项完全相同，新增失败节点为 0
（28 失败 + 6 错误 = 34 个事件对应 34 个节点，本轮无基线节点通过；
失败原因均为既有环境性失败 httpx InvalidURL 代理端口与 QML 真机装配，
6 个错误事件记在 ui_probe 节点上，属同一既有环境性失败的不同上报形态，
与 Phase 110-part1 同款）；
用例总数较 Phase 110-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 110 收口完成；至此，个人中心最近成绩表十五列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表十五列已补齐全部独立落库的单场计数与比率，下一列需另寻立项依据
（峰值击键 / 最短码长仍是派生量，见 ADR-363，不进新列）。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺。
