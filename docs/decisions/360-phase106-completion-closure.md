# ADR-360: Phase 106 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-10 | 最后验证: 2026-11-10 -->

## 背景

Phase 106-part1（ADR-359）已落地个人中心最近成绩表第十一列击键总数：
ProfileRecentResults 新增“击键总数”列（表头末位、行末单元格），单场
keyStrokeCount 原值整显、单位“次”；缺失 / 非法 / 负值显示侧以 "-"
兜底；不是单场击键速率 keyStroke（键/秒，见 ADR-336）——keyStroke
是单场击键速率原值，keyStrokeCount 是单场敲键总次数；不是逐周期总击键数
keyStrokes——keyStrokes 是各场 keyStroke 速率原值的和（int，见 ADR-283），
击键总数列是单场击键总数原值；不是逐周期平均 / 峰值 / 总击键总数——三者是
同一批单场原值的均值 / 最大值 / 求和（见 ADR-353/355/357），击键总数列
是单场原值本身；既有十列顺序、取值、行高、斑马纹、键准着色、右键复制、
无记录占位均不动；趋势图、统计卡片、导出、快照与明细载体均不动；
Bridge / 快照 / 页面链路原样不动，后端零改动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 106 完成：门禁覆盖 ADR-359/360 各一篇、网关记录单场
击键总数落库口径（含鉴别例 300 次 vs 100 次、速率区分、缺失 / 非法 /
负值归一为 0、趋势总量交叉核对 400.0 = 300 + 100、注册表 history_key
为 keyStrokeCount / slice_key 为 key_stroke_count、build_history_record
含 keyStrokeCount 且无 avg/peak/totalKeyStrokeCount、build_slice_stats
含 key_stroke_count）、最近成绩表十一列表头顺序与击键总数列宽 /
对齐 / 格式化 / 行末单元格、其余十列与行为原样不动、快照下发链路
（Bridge → ProfileSnapshot → ProfilePage → ProfileRecentResults）与
统计卡片十二卡与趋势图四十五指标与设置页按日趋势与成绩文本原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者口径未定——现有水位是每行
最后一次导出时间，不是全局版本号，缺的是多设备之间增量同步的范围定义，
先定口径才能立项（ADR-185 只是 Phase 21 的完成收口，不是同步的
阻塞项），后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。
另：metrics.py 注册表“键数”指标的 history_key 在 Phase 103 已由 None 改为 keyStrokeCount、slice_key
仍为 key_stroke_count，注册表 label
“键数”不动——单场击键总数不是新口径，Phase 103 只补落库缺口，本收口只断言落库口径不变；注册项无 unit
（Metric 默认空串），本收口不断言 unit。

编号说明：Phase 106 的 ADR 是连续的——359（part1），本收口为 360。

## 决策

- Phase 106 收口门禁（生产代码零改动）：新增
`tests/test_phase106_closure.py` 收口门禁——ADR-359/360 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、十一列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 106 已收口完成（ADR-360）；
网关记录单场击键总数落库口径（同速度同键准同字数两场击键总数 300 次
与 100 次可分、缺失 / 非法 / 负值由 `_safe_int` 归一为 0、单场击键速率
10.0 键/秒与击键总数 300 次并存不互推、趋势总量交叉核对 400.0 = 300 + 100
且均值 200.0、峰值 300.0、注册表 history_key 为 keyStrokeCount、
slice_key 为 key_stroke_count、build_history_record 含 keyStrokeCount
且无 avgKeyStrokeCount 与 peakKeyStrokeCount 与 totalKeyStrokeCount、
build_slice_stats 含 key_stroke_count）；最近成绩表十一列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数，击键总数末位）与击键总数列表头（宽 70、右对齐）与
`_formatKeyStrokeCount`（整显 + “次”，undefined / null / 负值 / NaN
以 "-" 兜底，定义一处 + 行末单元格调用一处）与行末单元格读
`rowData.keyStrokeCount`（正确率单元格之前）与文件头注释十一列列举
与两处 `Phase 106-part1` 注释；其余十列表头与峰值速度 / 正确率格式化
函数与行高 `Math.min(count * 36, 240)` 与右键复制与无记录占位与快照
属性（不直绑桥接）原样不动；快照下发链路（ProfileSnapshot 属性由
Bridge 赋值、ProfilePage 经 profileSnapshot 下发、ProfileRecentResults
只收属性）原样不动；成绩文本“峰值…”组合项仍为硬编码
`峰值 speed/keyStroke/codeLength`，不走最近成绩表列；统计卡片十二卡与
趋势图四十五指标顺序与设置页按日趋势（`build_daily_totals`）一行
不动、`avgKeyStrokeCount` 与 `peakKeyStrokeCount` 与 `totalKeyStrokeCount`
不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 106 的 ADR 是连续的——359（part1），本收口为 360。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`keyStrokeCount` 仍为单场敲键总次数原值，缺失 /
非法 / 负值由 `_safe_int` 归一为 0、显示侧以 "-" 兜底的口径均不动；
不把单场击键速率或逐周期总击键数或平均 / 峰值 / 总击键总数当成本列，
不由总耗时 / 总击键数反推；不把单场列改成趋势总量。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `keyStrokeCount`，`slice_key`
仍为 `key_stroke_count`；不给历史记录补字段。
- 不改最近成绩表列名与顺序：十一列顺序不动，本轮不新增第十二列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的击键总数项。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场击键总数只进历史记录与分片快照，不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase106_closure.py` 24 项全过；目标组合
（Phase 50–106 part1 与收口 + `test_typing_history_gateway.py`）2000 项全过
（= Phase 106-part1 口径 1976 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项
比对：本轮 4922 通过 / 26 失败 / 3 错误；失败节点 29 项逐项比对全部落在 34 项基线
`fail_after.txt` 内，新增失败节点为 0
（失败原因均为既有环境性失败 httpx InvalidURL 代理端口与 QML 真机装配；
part1 口径全量（收口测试 deselected）为 4898 通过 / 26 失败 / 3 错误，
与含收口轮次的失败节点集逐项相同）；
用例总数较 Phase 106-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过）。

## 后续

- Phase 106 收口完成；至此，个人中心最近成绩表十一列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数）均已下发并收口，
趋势图四十五指标与统计卡片十二卡亦已全部收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向（新指标系列或卡片/表格列）由后续轮次在 part1 立项时定夺。
