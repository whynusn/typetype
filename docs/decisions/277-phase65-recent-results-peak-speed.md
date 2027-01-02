# ADR-277: Phase 65-part1——个人中心最近成绩表单场峰值速度列

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场峰值速度 `peakSpeed`（单场内的峰值速度
`ctx.peaks.speed`，`metrics.py` 以 `history_key="peakSpeed"`
落库，网关 `_normalize_record` 以 `_safe_float` 归一：缺失 /
非法归一为 0.0，负值不钳制、由显示侧兜底，与单场 `time` 同款），
趋势图已在 Phase 64-part1 下发逐周期 `peakSpeed`（周期内各场
`peakSpeed` 原值的最大值），但最近成绩表（日期 / 段 / 速度 /
键准 / 字数 / 耗时 / 错字 / 正确字）仍无单场峰值速度：同速度
同字数同耗时同错字数的两场在最近成绩表上看不出单场内瞬时峰值
的差别（例如两场各打 100 字、速度同为 60、一场峰值 120 一场
峰值 150，速度列同高，峰值仍需心算；趋势图峰值速度是逐周期
最大值，也分不出同周期内的两场）。本轮：记录 `peakSpeed` 经
网关归一化已在最近 50 条记录里（Bridge / 快照 / 页面链路
原样不动，后端零改动），只补展示——ProfileRecentResults
新增“峰值速度”列（表头末位、行末单元格），单场峰值速度读
逐场 `peakSpeed` 原值、数值 1 位小数，与速度列同款无单位裸数
显示、柱色主色（速率量纲，与趋势图峰值速度指标同款，见
ADR-275）；缺失 / 非法 / 负值以 "-" 兜底。既有八列顺序、取值、
行高、斑马纹、键准着色、右键复制、无记录占位均不动；趋势图、
统计卡片、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认最近成绩表是最后一个只有单场速度、没有单场峰值
速度维度的个人中心展示面（趋势图逐周期峰值速度已在 Phase 64
下发，摘要最高速度与趋势最高速度均明确不是它，见 ADR-271/
275；多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户
决策）。

## 决策

- 单场峰值速度由 QML 侧 `_formatPeakSpeed(value)` 直读展示：
  `Number(value).toFixed(1)`（1 位小数，字/分；无单位裸数，
  与速度列同款；不是最高速度 `maxSpeed`——`maxSpeed` 是各场
  `speed` 原值的最大值，`peakSpeed` 是单场内的峰值速度，
  见 ADR-271/275）→ 任一输入 `undefined` / `null` / 负值 /
  NaN 以 "-" 兜底（与 `_formatSessionTime` /
  `_formatErrorChars` / `_formatCorrectChars` 同款守卫；
  网关 `_safe_float` 不钳制负值，负值由显示侧兜底，与单场
  `time` 同款，见 Phase 51 收口）→ ProfileRecentResults
  表头与行末新增“峰值速度”列（正确字列之后、表头末位，宽 70、
  右对齐，单元格柱色主色 `primaryColor`——速率量纲，与速度列
  同款）→ 既有八列顺序、取值、行高、斑马纹、键准着色、右键复制、
  空态均不动 → 趋势图与统计卡片、设置页按日趋势与单字轨迹、
  导出与快照原样不动，峰值速度列不直绑桥接属性，取值仍走页面
  下发的快照记录。
- 演进（有意变更，非放宽）：`test_phase51_closure.py` 的表头断言
  随九列演进（峰值速度末位，测试改名
  `test_eight_headers_in_order_with_correct_last`→
  `test_nine_headers_in_order_with_peak_speed_last`）；
  `test_phase57_closure.py` 的“正确字列在表头末位”注释随九列
  演进（正确字列仍在错字之后、峰值速度列之前，不再是末位）；
  `test_phase58_closure.py` 与 `test_phase60_closure.py`
  的表头常量与断言随九列演进（`HEADER_LABELS` /
  `HEADER_IDS` 补“峰值速度”/ `hPeak`，测试改名
  `test_eight_headers_in_order_with_correct_last`→
  `test_nine_headers_in_order_with_peak_speed_last`）；
  `test_phase61_closure.py`、`test_phase62_closure.py`、
  `test_phase63_closure.py` 与 `test_phase64_closure.py`
  的“最近成绩表八列原样不动”断言随九列演进（测试改名
  `test_recent_results_eight_columns_unchanged`→
  `test_recent_results_nine_columns_unchanged`，补峰值速度列
  与 `_formatPeakSpeed` 断言；其中 Phase 64 收口“速度列为单场
  速度，不设峰值速度列”的表述随本轮演进为速度列与峰值速度列
  各为单场原值）；
  `test_qml_profile_page_complete.py` 的表头断言随九列演进
  （补 `hPeak` 与“峰值速度”）。
- 编号说明：Phase 65 的 ADR 是连续的——277（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：单场峰值速度列只读展示，不参与排序键与窗口判定；
  记录其余字段口径与取整不动。
- 不改峰值定义：单场峰值速度是记录 `peakSpeed` 原值（单场内的
  峰值速度 `ctx.peaks.speed`），不是各场 `speed` 原值的最大值
  （那是最高速度 `maxSpeed`，见 ADR-271）；不由平均速度、字数
  或总耗时反推。
- 不改网关与记录载体：`_normalize_record` 不新增键，记录键集不动；
  单场峰值速度只在最近成绩表行内直读，不进快照与明细载体。
- 不改摘要与统计卡片：不给摘要加峰值速度字段，不给统计卡片加
  峰值速度卡片；趋势图逐周期峰值速度与本列只是聚合粒度不同，
  口径一致（单场原值 vs 逐周期最大值）。
- 不改趋势图与单字轨迹：逐周期峰值速度指标原样不动；本轮只补
  最近成绩表，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场峰值速度只进最近成绩表，不进导出文本。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase65_part1_recent_results_peak_speed.py` 13 项
  与既有网关、Phase 51-part1、Phase 51 收口、Phase 57 收口、
  Phase 58-part1、Phase 58 收口、Phase 60-part1、Phase 60 收口、
  Phase 61/62/63/64 收口、整页与趋势图组件计 202 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3566 通过 / 28 失败 / 6 错误；失败与错误节点 34 项
  与基线 fail_after.txt 34 个节点逐项一致，新增失败为 0
  （通过数较 Phase 64-part2 全量 +13，恰为本轮新增的 13 项 part1
  测试；失败节点仍为既有环境性失败，见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase65_part1.txt`）。

## 后续

- Phase 65-part1 完成；Phase 65 收口属下轮候选：个人中心
  最近成绩表至此在日期、段、速度、键准、字数、耗时、错字与
  正确字之外，有单场峰值速度同口径列：同速度不同峰值的两场在
  峰值速度列上不再同高。下一次表头集、峰值速度口径或列顺序语义
  漂移时，报红的是本轮测试，而不是悄悄把单场峰值速度画成最高
  速度或把列画错位置。
- 至此，个人中心最近成绩表九列（日期 / 段 / 速度 / 键准 / 字数 /
  耗时 / 错字 / 正确字 / 峰值速度）均已下发；多设备水位同步与
  52dazi 官方格式仍为后续候选，仍待用户决策。
