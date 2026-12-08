# ADR-384: Phase 118 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 118-part1（ADR-383）已落地个人中心最近成绩表第二十三列回改率：
ProfileRecentResults 新增“回改率”列（表头末位、行末单元格），单场
correctionRate 原值数值 1 位小数、单位“%”，与字准 / 键准 / 打词率列同款
百分数量纲（见 ADR-273/283/365）；缺失 / 非法由网关 `_safe_float` 在落库
归一时归为 0.0，负值不钳制、落库保留，显示侧以 "-" 兜底（与字准列同款，
见 ADR-379；0.0 可直显：无回改的场记 0.0 是落库值本身，与速度同款，见
ADR-259；空字场落库 0.0 直显 "0.0%"，与字准列的空字场 100.0% 不同是
定义不同——回改率是“回改次数占字数比”，无字则无回改；字准是“正确占比”，
无字则全对）；不是回改列——回改是单场 correctionCount 原值整数计数、
单位“次”（见 ADR-361），回改率是落库原值直显；不是键准列——键准由击键
总数、退格与回改 × 码长派生（见 SessionStat.keyAccuracy），回改率只计
回改与字数；数值上非空正常场回改率等于回改 / 字数 × 100，但列是落库原值
直显（与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立成列，
见 ADR-283），不是显示侧反推；缺失 / 非法 / 负值口径与字准列同款、与
有效字数列的 `_safe_int` 钳制为 0 不同（见 ADR-381）；既有二十二列顺序、
取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计
卡片、导出、快照与明细载体均不动；与 Phase 117 不同，本轮的后端改动还
含 SessionStat 新增 correction_rate 属性（correction_count /
char_count × 100，空字场 0.0，回改超字数不钳制上限）——注册表末位新增
Metric（history_key 为 "correctionRate"、slice_key 为
"correction_rate"、label 为“回改率”、unit 为 "%"、history_precision
取派生默认 2 位小数落库），网关 _normalize_record 补 _safe_float 归一，
分片快照同步新增该键；趋势图不加指标：旧记录无此键、归一为 0.0，若读
落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录
口径同款，见 ADR-353）；本轮无趋势均值交叉核对——回改率不进趋势聚合，
趋势平均回改次数仍由 correctionCount 原值派生，不读落库值（见 ADR-329）。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 118 完成：门禁覆盖 ADR-383/384 各一篇、网关记录单场回改率落库口径（含鉴别例 5.0% vs 20.0%、单场回改 / 键准区分、缺失 /
非法归一为 0.0、负值落库保留、0.0 可直显、趋势聚合不读落库回改率、注册表 history_key 为
correctionRate / slice_key 为 correction_rate / label 为“回改率”/
unit 为 "%" / history_precision 为 2、build_history_record 含
correctionRate、build_slice_stats 含 correction_rate）、最近成绩表
二十三列表头顺序与回改率列宽 / 对齐 / 格式化 / 行末单元格、其余二十二列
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
非计字符，与回改率不同，见 ADR-273），均不是本轮新增——本收口只断言二者原样不动，
不给成绩文本加独立的单场回改率列；注册表“回改率”指标的 history_key 为
correctionRate、slice_key 为 correction_rate（单场回改率进分片快照，
与标顶列的 slice_key 为 None 不同，见 ADR-383）、unit 为 "%"（百分数量纲，
见 metrics.py）、history_precision 为 2（派生默认，与字准 / 键准 /
有效速度列同款，见 ADR-383）。

编号说明：Phase 118 的 ADR 是连续的——383（part1），本收口为 384。

## 决策

- Phase 118 收口门禁（生产代码零改动）：新增
`tests/test_phase118_closure.py` 收口门禁——ADR-383/384 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十三列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 118 已收口完成（ADR-384）；
网关记录单场回改率落库口径（同速度同耗时同错字同正确字同峰值速度
同正确率同击键总数同退格同打词率同标顶同峰值击键同最短码长同平均码长同击键
同有效速度同字准同有效字数两场回改率 5.0% 与 20.0% 可分、缺失 / 非法由
`_safe_float` 归一为 0.0、负值落库保留 -5.0、0.0 可直显、单场回改率 5.0%
与单场回改 5 次与键准 91.67% 区分、趋势聚合不读落库回改率（周期桶无含
correctionRate 的键、avgChars 仍由 charNum 派生为 100.0、avgCorrections
仍由 correctionCount 原值派生为 12.5）、注册表 history_key 为 correctionRate、
slice_key 为 correction_rate、label 为“回改率”、unit 为 "%"、
history_precision 为 2、build_history_record 含 correctionRate、
build_slice_stats 含 correction_rate、空字场 correction_rate 为 0.0、
回改超字数场 correction_rate 为 150.0 不钳制）；
最近成绩表二十三列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率，回改率末位）与回改率列表头
（宽 70、右对齐）与 `_formatCorrectionRate`（数值 1 位小数 + "%"，
undefined / null / 负值 / NaN 以 "-" 兜底，0.0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.correctionRate`（有效字数单元格之后）与
文件头注释二十三列列举与两处 `Phase 118-part1` 注释；其余二十二列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准 / 有效字数格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）原样不动，无独立的单场回改率
可选项（`correctionRate` 与 `correction_rate` 与“回改率”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`correctionRate` 与
`avgCorrectionRate` / `peakCorrectionRate` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 118 的 ADR 是连续的——383（part1），本收口为 384。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`correction_rate` 仍为单场回改率原值（SessionStat
终值 correction_count / char_count × 100，空字场 0.0，回改超字数不钳制），
缺失 / 非法由 `_safe_float` 归一为 0.0、负值落库保留由显示侧兜底、0.0 可直显的口径均不动；不把单场
速度或键准当成本列，不由回改、字数或键准反推；不把单场列改成趋势均值；
不把回改列改成落库比率直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `correctionRate`，`slice_key` 仍为 `correction_rate`；不给历史记录补字段，
不给分片快照补回改率（分片快照含 correction_rate 是本轮既有口径）。
- 不改最近成绩表列名与顺序：二十三列顺序不动，本轮不新增第二十四列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场回改率列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场回改率进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase118_closure.py` 24 项全过；目标组合
（Phase 50–118 part1 与收口共 138 个测试文件 + 网关，
本轮实测口径）2227 项全过
（= Phase 118-part1 口径 2203 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5342 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0；基线中 5 项 ui_probe 环境敏感节点
  （test_app_scenarios_are_sandboxed、test_scenario_subprocess_env_is_sandboxed、
  test_no_unexpected_warnings、test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过，另有
  test_every_scenario_passes 由 ERROR 转为 FAILED（仍为失败节点，非新增）；
  本轮零生产代码改动，上述波动属 ui_probe 环境敏感性（沙箱 / QML 告警 /
  场景自检），不作回归；用例总数较 Phase 118-part1 全量 +24
  （恰为本轮新增的 24 项收口测试且全部通过；通过数 +24 = 24 新测试，
  与失败 / 错误数变化吻合）。全量输出存
  hidden_files/full_phase118_part2.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 118 收口完成；至此，个人中心最近成绩表二十三列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十三列已补齐全部 19 个 history_key（注册表至此无一
history_key 为 None）与首个回改比率；个人中心三展示面（趋势图四十五指标、统计卡片
十二卡、最近成绩表二十三列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（第二十四列候选为退格率，见 ADR-383）。
