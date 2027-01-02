# ADR-370: Phase 111 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 111-part1（ADR-369）已落地个人中心最近成绩表第十六列峰值击键：
ProfileRecentResults 新增“峰值击键”列（表头末位、行末单元格），单场
peakKeyStroke 原值 1 位小数、与峰值速度列同款无单位裸数显示；缺失 / 非法 /
负值显示侧以 "-" 兜底；不是单场击键速率 keyStroke（键/秒，见 ADR-336）——
keyStroke 是整场击键速率（击键总数 / 耗时），peakKeyStroke 是单场内峰值
击键速率；不是逐周期峰值击键 peakKeyStroke——逐周期峰值击键是各场
peakKeyStroke 原值的最大值（见 ADR-307），峰值击键列是单场原值本身；不是逐周期
平均峰值击键 avgPeakKeyStroke——avgPeakKeyStroke 是各场
peakKeyStroke 原值的均值（见 ADR-309），峰值击键列是单场原值本身；缺失 /
非法由 `_safe_float` 在落库归一时归一为 0.0（见 ADR-275），负值不归零、
显示侧再对 undefined / null / 负值 / NaN 以 "-" 兜底，与峰值速度列同款双层
守卫（见 Phase 65 收口）；既有十五列顺序、取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计卡片、
导出、快照与明细载体均不动；Bridge / 快照 / 页面链路原样不动，后端零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 111 完成：门禁覆盖 ADR-369/370 各一篇、网关记录单场
峰值击键落库口径（含鉴别例 6.2 vs 5.0 键/秒、整场击键速率 / 峰值速度区分、缺失 /
非法归一为 0.0、负值落库保留由显示侧兜底、趋势峰值 / 均值交叉核对
6.2 / 5.6、注册表 history_key 为 peakKeyStroke / slice_key 为
peakKeyStroke / label 为“最高击键”/ unit 为“键/秒”/ history_precision 为 2、
build_history_record 含 peakKeyStroke 且无 avgPeakKeyStroke /
peakKeyStrokeCount、build_slice_stats 含 peakKeyStroke）、最近成绩表十六列表头顺序与峰值击键列宽 /
对齐 / 格式化 / 行末单元格、其余十五列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“峰值…”组合项仍为硬编码“峰值 speed/keyStroke/codeLength”，
不是本轮新增——本收口只断言该组合项原样不动，不给成绩文本加
独立的单场峰值击键列；注册表“最高击键”指标的 history_key 为
peakKeyStroke、slice_key 为 peakKeyStroke（单场峰值击键进分片快照，与标顶列的
slice_key 为 None 不同，见 ADR-369——分片快照含 peakKeyStroke 是注册表既有
口径，本轮不改）、unit 为“键/秒”、history_precision 为 2。

编号说明：Phase 111 的 ADR 是连续的——369（part1），本收口为 370。

## 决策

- Phase 111 收口门禁（生产代码零改动）：新增
`tests/test_phase111_closure.py` 收口门禁——ADR-369/370 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、十六列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 111 已收口完成（ADR-370）；
网关记录单场峰值击键落库口径（同速度同键准同字数同耗时同错字同峰值速度
同正确率同击键总数同回改同退格同打词率同标顶两场峰值击键 6.2 与 5.0 键/秒可分、缺失 /
非法由 `_safe_float` 归一为 0.0、负值落库保留只由显示侧兜底、单场峰值击键
6.2 键/秒与整场击键速率 5.0 键/秒与峰值速度 70.0 字/分并存不互推、趋势峰值 /
均值交叉核对 6.2 / 5.6 且均值 = 单场原值之和 / 场次、注册表 history_key 为
peakKeyStroke、slice_key 为 peakKeyStroke、label 为“最高击键”、unit 为
“键/秒”、history_precision 为 2、build_history_record 含 peakKeyStroke 且无
avgPeakKeyStroke 与 peakKeyStrokeCount、build_slice_stats 含
peakKeyStroke 且无 avgPeakKeyStroke 与 peakKeyStrokeCount）；
最近成绩表十六列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键，峰值击键末位）与峰值击键列表头
（宽 70、右对齐）与 `_formatPeakKeyStroke`（1 位小数无单位裸数，
undefined / null / 负值 / NaN 以 "-" 兜底，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.peakKeyStroke`（标顶单元格之后）与
文件头注释十六列列举与两处 `Phase 111-part1` 注释；其余十五列表头与
峰值速度 / 正确率格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，无独立的单场峰值击键
可选项（`peakKeyStroke` 与 `avgPeakKeyStroke` 与“峰值击键”均不进
成绩文本），原样不动；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`peakKeyStroke` 与 `avgPeakKeyStroke`
与 `keyStroke` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 111 的 ADR 是连续的——369（part1），本收口为 370。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`peakKeyStroke` 仍为单场峰值击键原值，缺失 /
非法由 `_safe_float` 归一为 0.0、负值显示侧以 "-" 兜底的
口径均不动；不把整场击键速率或逐周期峰值 / 平均峰值击键当成本列，不由击键总数、
耗时或字数反推；不把单场列改成趋势峰值或均值。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `peakKeyStroke`，`slice_key` 仍为 `peakKeyStroke`；不给历史记录补字段，
不给分片快照补峰值击键（分片快照含 peakKeyStroke 是注册表既有口径）。
- 不改最近成绩表列名与顺序：十六列顺序不动，本轮不新增第十七列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场峰值击键列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场峰值击键进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase111_closure.py` 24 项全过；目标组合
（Phase 50–111 part1 与收口共 124 个测试文件 + 网关，
本轮实测口径）1982 项全过
（= Phase 111-part1 口径 1958 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项
比对：本轮 5097 通过 / 26 失败 / 3 错误；失败与错误事件 29 项按节点 ID
与 34 项基线 `fail_after.txt` 逐项比对全部落在基线内，新增失败节点为 0
（5 个基线节点本次通过，属 ui_probe 环境抖动；
`test_every_scenario_passes` 由基线 ERROR 变 FAILED，属同一既有环境性失败的
不同上报形态；失败原因均为既有环境性失败 httpx InvalidURL 代理端口与 QML 真机装配，
与 Phase 111-part1 同款）；
用例总数较 Phase 111-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 111 收口完成；至此，个人中心最近成绩表十六列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表十六列已补齐全部独立落库的单场计数与比率及单场峰值击键，下一列需另寻立项依据
（最短码长 peakCodeLength 是 running 码长最小值，见 ADR-369，可作第十七列候选）。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺。
