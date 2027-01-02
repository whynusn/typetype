# ADR-362: Phase 107 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 107-part1（ADR-361）已落地个人中心最近成绩表第十二列回改：
ProfileRecentResults 新增“回改”列（表头末位、行末单元格），单场
correctionCount 原值整显、单位“次”；缺失 / 非法 / 负值显示侧以 "-"
兜底；不是退格次数 backspaceCount（键，见 ADR-295）——backspaceCount
只计退格键，correctionCount 只计回改动作；不是逐周期总修正次数
corrections——corrections 是各场 correctionCount 原值的和（见 ADR-293），
回改列是单场原值本身；不是逐周期平均 / 峰值修正次数——二者是
同一批单场原值的均值 / 最大值（见 ADR-329/331），回改列是单场原值
本身；既有十一列顺序、取值、行高、斑马纹、键准着色、右键复制、
无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动；
Bridge / 快照 / 页面链路原样不动，后端零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 107 完成：门禁覆盖 ADR-361/362 各一篇、网关记录单场
回改次数落库口径（含鉴别例 5 次 vs 0 次、退格区分、缺失 / 非法 /
负值归一为 0、趋势总量交叉核对 5 = 5 + 0、注册表 history_key
为 correctionCount / slice_key 为 correction_count、build_history_record
含 correctionCount 且无 avg/peakCorrections、build_slice_stats
含 correction_count）、最近成绩表十二列表头顺序与回改列宽 /
对齐 / 格式化 / 行末单元格、其余十一列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：成绩文本“回改”项是 ADR-148 可定制成绩文本 11 项可选项之一
（key "corrections"，值取单场 correctionCount，单位“次”），不是本轮
新增——本收口只断言该可选项与“峰值…”组合项均不动，不给成绩文本加
独立的单场回改列；注册表“回改”指标的 history_key 为 correctionCount、
slice_key 为 correction_count，注册项无 unit
（Metric 默认空串），本收口不断言 unit。

编号说明：Phase 107 的 ADR 是连续的——361（part1），本收口为 362。

## 决策

- Phase 107 收口门禁（生产代码零改动）：新增
`tests/test_phase107_closure.py` 收口门禁——ADR-361/362 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、十二列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 107 已收口完成（ADR-362）；
网关记录单场回改次数落库口径（同速度同键准同字数同耗时同错字同峰值速度
同击键总数两场回改次数 5 次与 0 次可分、缺失 / 非法 / 负值由 `_safe_int`
归一为 0、单场退格 10 键与回改 5 次并存不互推、趋势总量交叉核对 5 = 5 + 0
且均值 2.5、峰值 5.0、注册表 history_key 为 correctionCount、
slice_key 为 correction_count、build_history_record 含 correctionCount
且无 avgCorrections 与 peakCorrections、build_slice_stats 含
correction_count）；最近成绩表十二列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改，回改末位）与回改列表头（宽 70、右对齐）与
`_formatCorrectionCount`（整显 + “次”，undefined / null / 负值 / NaN
以 "-" 兜底，定义一处 + 行末单元格调用一处）与行末单元格读
`rowData.correctionCount`（击键总数单元格之后）与文件头注释十二列列举
与两处 `Phase 107-part1` 注释；其余十一列表头与峰值速度 / 正确率格式化
函数与行高 `Math.min(count * 36, 240)` 与右键复制与无记录占位与快照
属性（不直绑桥接）原样不动；快照下发链路（ProfileSnapshot 属性由
Bridge 赋值、ProfilePage 经 profileSnapshot 下发、ProfileRecentResults
只收属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，可定制“回改”可选项（key "corrections"）
原样不动，不走最近成绩表列；统计卡片十二卡与趋势图四十五指标顺序与
设置页按日趋势（`build_daily_totals`）一行不动、`avgCorrections` 与
`peakCorrections` 与 `corrections` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 107 的 ADR 是连续的——361（part1），本收口为 362。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`correctionCount` 仍为单场回改动作次数原值，缺失 /
非法 / 负值由 `_safe_int` 归一为 0、显示侧以 "-" 兜底的口径均不动；
不把退格次数或逐周期总修正次数或平均 / 峰值修正次数当成本列，
不由键准、码长或退格次数反推；不把单场列改成趋势总量。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `correctionCount`，`slice_key`
仍为 `correction_count`；不给历史记录补字段。
- 不改最近成绩表列名与顺序：十二列顺序不动，本轮不新增第十三列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场回改列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场回改次数只进历史记录与分片快照，不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase107_closure.py` 24 项全过；目标组合
（Phase 50–107 part1 与收口 + `test_typing_history_gateway.py`）1842 项全过
（= Phase 107-part1 口径 1818 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项
比对：本轮 4957 通过 / 26 失败 / 3 错误；失败节点 29 项逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败节点为 0
（失败原因均为既有环境性失败 httpx InvalidURL 代理端口与 QML 真机装配；
part1 口径全量（收口测试 deselected）为 4933 通过 / 26 失败 / 3 错误，
与含收口轮次的失败节点集逐项相同）；
用例总数较 Phase 107-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 107 收口完成；至此，个人中心最近成绩表十二列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改）均已下发并收口，
趋势图四十五指标与统计卡片十二卡亦已全部收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
