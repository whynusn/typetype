# ADR-386: Phase 119 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-11 | 最后验证: 2026-11-11 -->

## 背景

Phase 119-part1（ADR-385）已落地个人中心最近成绩表第二十四列退格率：
ProfileRecentResults 新增“退格率”列（表头末位、行末单元格），单场
backspaceRate 原值数值 1 位小数、单位“%”，与字准 / 键准 / 打词率列同款
百分数量纲（见 ADR-273/283/365）；缺失 / 非法由网关 `_safe_float` 在落库
归一时归为 0.0，负值不钳制、落库保留，显示侧以 "-" 兜底（与字准列同款，
见 ADR-379；0.0 可直显：无退格的场记 0.0 是落库值本身，与速度同款，见
ADR-259；空字场落库 0.0 直显 "0.0%"，与字准列的空字场 100.0% 不同是
定义不同——退格率是“退格次数占字数比”，无字则无退格；字准是“正确占比”，
无字则全对）；不是退格列——退格是单场 backspaceCount 原值整数计数、
单位“键”（见 ADR-363），退格率是落库原值直显；不是键准列——键准由击键
总数、退格与回改 × 码长派生（见 SessionStat.keyAccuracy），退格率只计
退格与字数；不是回改率列——回改率只计回改与字数（见 ADR-383），退格率
只计退格与字数；数值上非空正常场退格率等于退格 / 字数 × 100，但列是落库原值
直显（与正确率列同款——正确率亦由 charNum / wrongNum 派生仍独立成列，
见 ADR-283），不是显示侧反推；缺失 / 非法 / 负值口径与字准列同款、与
有效字数列的 `_safe_int` 钳制为 0 不同（见 ADR-381）；既有二十三列顺序、
取值、行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、统计
卡片、导出、快照与明细载体均不动；与 Phase 118 不同，本轮的后端改动还
含 SessionStat 新增 backspace_rate 属性（backspace_count /
char_count × 100，空字场 0.0，退格超字数不钳制上限）——注册表末位新增
Metric（history_key 为 "backspaceRate"、slice_key 为
"backspace_rate"、label 为“退格率”、unit 为 "%"、history_precision
取派生默认 2 位小数落库），网关 _normalize_record 补 _safe_float 归一，
分片快照同步新增该键；趋势图不加指标：旧记录无此键、归一为 0.0，若读
落库值会把旧场计 0 拉低周期均值（与 Phase 103 keyStrokeCount 旧记录
口径同款，见 ADR-353）；本轮无趋势均值交叉核对——退格率不进趋势聚合，
趋势平均退格次数仍由 backspaceCount 原值派生，不读落库值（见 ADR-333）。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 119 完成：门禁覆盖 ADR-385/386 各一篇、网关记录单场退格率落库口径（含鉴别例 10.0% vs 40.0%、单场退格 / 键准区分、缺失 /
非法归一为 0.0、负值落库保留、0.0 可直显、趋势聚合不读落库退格率、注册表 history_key 为
backspaceRate / slice_key 为 backspace_rate / label 为“退格率”/
unit 为 "%" / history_precision 为 2、build_history_record 含
backspaceRate、build_slice_stats 含 backspace_rate）、最近成绩表
二十四列表头顺序与退格率列宽 / 对齐 / 格式化 / 行末单元格、其余二十三列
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
非计字符，与退格率不同，见 ADR-273），均不是本轮新增——本收口只断言二者原样不动，
不给成绩文本加独立的单场退格率列；成绩文本已有“退格”摘要项
（key="backspaces"，值取 score_data.backspace_count，计退格次数非退格率，
见 ADR-363），亦不是本轮新增——本收口只断言其原样不动；注册表“退格率”指标的 history_key 为
backspaceRate、slice_key 为 backspace_rate（单场退格率进分片快照，
与标顶列的 slice_key 为 None 不同，见 ADR-385）、unit 为 "%"（百分数量纲，
见 metrics.py）、history_precision 为 2（派生默认，与字准 / 键准 /
有效速度列同款，见 ADR-385）。

编号说明：Phase 119 的 ADR 是连续的——385（part1），本收口为 386。

## 决策

- Phase 119 收口门禁（生产代码零改动）：新增
`tests/test_phase119_closure.py` 收口门禁——ADR-385/386 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi、二十四列均已下发）、
part1 测试文件仍在、ARCHITECTURE.md 宣告 Phase 119 已收口完成（ADR-386）；
网关记录单场退格率落库口径（同速度同耗时同错字同正确字同峰值速度
同正确率同击键总数同回改同回改率同打词率同标顶同峰值击键同最短码长同平均码长同击键
同有效速度同字准同有效字数两场退格率 10.0% 与 40.0% 可分、缺失 / 非法由
`_safe_float` 归一为 0.0、负值落库保留 -5.0、0.0 可直显、单场退格率 5.0%
与单场退格 5 次与键准 91.67% 区分、趋势聚合不读落库退格率（周期桶无含
backspaceRate 的键、avgChars 仍由 charNum 派生为 100.0、avgBackspaces
仍由 backspaceCount 原值派生为 25.0）、注册表 history_key 为 backspaceRate、
slice_key 为 backspace_rate、label 为“退格率”、unit 为 "%"、
history_precision 为 2、build_history_record 含 backspaceRate、
build_slice_stats 含 backspace_rate、空字场 backspace_rate 为 0.0、
退格超字数场 backspace_rate 为 150.0 不钳制）；
最近成绩表二十四列表头顺序
（日期 / 段 / 速度 / 键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 /
正确率 / 击键总数 / 回改 / 退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率 / 退格率，退格率末位）与退格率列表头
（宽 70、右对齐）与 `_formatBackspaceRate`（数值 1 位小数 + "%"，
undefined / null / 负值 / NaN 以 "-" 兜底，0.0 可直显，定义一处 + 行末单元格调用
一处）与行末单元格读 `rowData.backspaceRate`（回改率单元格之后）与
文件头注释二十四列列举与两处 `Phase 119-part1` 注释；其余二十三列表头与
峰值速度 / 正确率 / 击键 / 有效速度 / 字准 / 有效字数 / 回改率格式化函数与行高 `Math.min(count * 36, 240)` 与右键
复制与无记录占位与快照属性（不直绑桥接）原样不动；快照下发链路
（ProfileSnapshot 属性由 Bridge 赋值、ProfilePage 经 profileSnapshot
下发、ProfileRecentResults 只收属性）原样不动；成绩文本“峰值…”组合项
仍为硬编码 `峰值 speed/keyStroke/codeLength`，已有“击键”摘要项
（key="key_stroke"，值取 score_data.keyStroke）与“键准”摘要项
（key="key_accuracy"，值取 score_data.keyAccuracy）与“退格”摘要项
（key="backspaces"，值取 score_data.backspace_count）原样不动，无独立的单场退格率
可选项（`backspaceRate` 与 `backspace_rate` 与“退格率”
均不进成绩文本）；统计卡片十二卡与趋势图四十五指标顺序与设置页按日趋势
（`build_daily_totals`）一行不动、`backspaceRate` 与
`avgBackspaceRate` / `peakBackspaceRate` 不进该载体；趋势图与最近成绩表互不实例化对方组件。
- 编号说明：Phase 119 的 ADR 是连续的——385（part1），本收口为 386。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不改取值与口径：`backspace_rate` 仍为单场退格率原值（SessionStat
终值 backspace_count / char_count × 100，空字场 0.0，退格超字数不钳制），
缺失 / 非法由 `_safe_float` 归一为 0.0、负值落库保留由显示侧兜底、0.0 可直显的口径均不动；不把单场
速度或键准当成本列，不由退格、字数或键准反推；不把单场列改成趋势均值；
不把退格列改成落库比率直显。
- 不改键名与键集：历史记录键集不动，注册表 `history_key`
仍为 `backspaceRate`，`slice_key` 仍为 `backspace_rate`；不给历史记录补字段，
不给分片快照补退格率（分片快照含 backspace_rate 是本轮既有口径）。
- 不改最近成绩表列名与顺序：二十四列顺序不动，本轮不新增第二十五列、
不改列宽与对齐格式。
- 不改成绩文本：`ScoreDTO` 的“峰值…”组合项与可定制成绩文本（ADR-148）
的 11 项可选项均不动；不给成绩文本加独立的单场退格率列。
- 不改统计卡片与趋势图：十二卡顺序、取值与四十五指标顺序、取值、
轴上限与刻度格式均不动；不给趋势图加指标。
- 不改设置页按日趋势：`build_daily_totals` 各分图不动；本轮只补
个人中心最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
单场退格率进历史记录与分片快照（注册表既有口径），不进明细载体。
- 不做多设备水位同步：口径未定，先定增量同步范围定义才能立项。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase119_closure.py` 24 项全过；目标组合
（Phase 50–119 part1 与收口共 140 个测试文件 + 网关，
本轮实测口径）2262 项全过
（= Phase 119-part1 口径 2238 + 24 项新收口）；
新文件 ruff check / format 通过。
scripts/verify-framework.sh 通过
（13 通过 / 14 警告既有 / 0 错误）。
- 全量测试（项目 venv）与基线逐项比对：本轮 5377 通过 / 26 失败 / 3
  错误；失败与错误节点 29 项，按纯节点 ID 与 34 项基线 `fail_after.txt`
  逐项比对：新增失败节点为 0——29 项中 28 项为基线节点，唯一状态变化的
  一项 test_every_scenario_passes 由 ERROR 转为 FAILED（仍为基线节点，
  非新增，与 Phase 118-part2 同款状态翻转）；基线中另 5 项 ui_probe
  环境敏感节点（test_app_scenarios_are_sandboxed、
  test_scenario_subprocess_env_is_sandboxed、test_no_unexpected_warnings、
  test_scenario_engine_reports_failures_selfcheck、
  test_scenarios_are_free_of_qml_noise）本轮转为通过；本轮零生产代码改动，上述波动属
  ui_probe 环境敏感性（沙箱 / QML 告警 / 场景自检），不作回归；用例总数
  较 Phase 119-part1 全量 +24（恰为本轮新增的 24 项收口测试且全部通过；
  通过数 +30 = 24 新测试 + 5 项基线节点翻转通过 + 1 项文档断言节点
  （Phase 119-part1 全量启动时 ADR-385 未落盘而失败，落盘后转绿），
  与失败 / 错误数变化吻合）。全量输出存
  hidden_files/full_phase119_part2.txt（-rfE 口径，含错误节点）。

## 后续

- Phase 119 收口完成；至此，个人中心最近成绩表二十四列（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字 / 峰值速度 / 正确率 / 击键总数 / 回改 /
退格 / 打词率 / 标顶 / 峰值击键 / 最短码长 / 平均码长 / 击键 / 有效速度 /
字准 / 有效字数 / 回改率 / 退格率）均已下发并收口，趋势图四十五指标与统计卡片十二卡亦已全部收口。
最近成绩表二十四列已补齐全部 20 个 history_key（注册表至此无一
history_key 为 None）与两个单场比率（回改率、退格率）；个人中心三展示面（趋势图四十五指标、统计卡片
十二卡、最近成绩表二十四列）至此全部下发并收口。
多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策；下一 Phase
的候选方向由后续轮次在 part1 立项时定夺（二十四列已补齐全部落库的单场原值与两个比率，
下一列候选待下轮立项时定夺——再立列需另找单场原值来源，不再是注册表收口）。
