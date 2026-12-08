# ADR-287: Phase 70-part1——个人中心统计卡片平均峰值速度展示

<!-- 状态: accepted | 决策日期: 2026-11-07 | 最后验证: 2026-11-07 -->

## 背景

历史记录自带单场峰值速度 `peakSpeed`（单场内的峰值速度
`ctx.peaks.speed`，经 `_normalize_record` 以 `_safe_float` 归一：
缺失 / 非法归一为 0.0，负值不钳制、由消费侧守卫），`get_summary()`
已在 Phase 66-part1 下发最高峰值速度（各场 `peakSpeed` 原值的
最大值，取整 1 位小数，见 ADR-279），趋势图已在 Phase 69-part1
下发逐周期 `avgPeakSpeed`（周期内各场峰值速度原值的均值，取整
1 位小数，见 ADR-285），但个人中心统计卡片十一张（今日字数 /
总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 /
总错误字数 / 总正确字数 / 最高峰值速度 / 平均正确率）只看得到
最高峰值速度（各场 `peakSpeed` 原值的最大值），同最高峰值速度
不同各场峰值典型爆发水平的两库在个人中心看不出差别（例如两库
各场 `speed` 同为 60.0、最高峰值速度同为 200.0，一库两场峰值
100 与 200、一库一场峰值 200，最高峰值速度卡片同高，典型爆发
150.0 与 200.0 仍需进趋势图或逐场心算）。本轮：
`get_summary()` 新增 `average_peak_speed`（各场 `peakSpeed` 原值的
均值，取整 1 位小数；缺失 / 非法 / 负值不计入，空库或无有效峰值
0.0，不由字数或总耗时反推，与逐周期 `avgPeakSpeed` 同款取均值口径，
见 ADR-285，仅聚合粒度不同）→ Bridge 新增
`typingHistoryAveragePeakSpeed` 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第十二张卡片“平均峰值速度”
（平均正确率之后、模型末位，数值 1 位小数、单位“字/分”，图标复用
字体索引已有的 `ic_fluent_arrow_trending_20_regular`，与最高峰值速度
卡片同款——峰值速度量纲，不另设专标）；既有十一卡顺序、取值与列数
判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。本轮不新增
任何统计口径、载体格式、合并语义与界面组件：实地审计确认统计卡片
是最后一个只有最高峰值速度、没有平均峰值速度维度的个人中心展示面
（趋势图逐周期平均峰值速度、最近成绩表单场峰值速度列均已在
Phase 69 / 65 下发，均不在本轮范围；多设备水位同步与
52dazi 官方格式仍为后续候选，仍待用户决策）。Phase 69 收口
（ADR-286）曾明言“个人中心三展示面的峰值速度维度均已补齐”，那是
Phase 69 本轮的状态陈述（趋势逐周期场内峰值速度与平均峰值速度、
统计卡片最高峰值速度、最近成绩表单场峰值速度均已下发），不是永久
禁令；本 Phase 70-part1 正是下一轮按既定演进路线补齐统计卡片的
平均峰值速度维度。

## 决策

- `get_summary()` 新增 `average_peak_speed`：各场 `peakSpeed` 原值
  （数值且 ≥ 0 才计入，与 `speed` 同款守卫、与逐周期 `avgPeakSpeed`
  同款收集口径，复用 Phase 66 已收集的 `peak_speeds` 列表，不新增
  遍历）取均值、取整 1 位小数（空库或无有效峰值 0.0，摘要键集恰十一项
  且平均峰值速度末位） →
  Bridge 新增 `typingHistoryAveragePeakSpeed` 属性（`Property(float,
  notify=typingHistorySummaryChanged)`，缺失网关时 0.0） →
  ProfileSnapshot 新增同名属性并在 `refreshHistorySummary()` 同步 →
  ProfilePage 下发 → ProfileStatsCards 新增第十二张卡片“平均峰值速度”
  （平均正确率之后、模型末位，数值 `toFixed(1)`、单位“字/分”，
  图标 `ic_fluent_arrow_trending_20_regular`；取整 1 位小数与趋势图
  平均峰值速度指标同款，不是最高峰值速度卡片的取整 0 位） → 既有
  十一卡顺序、取值与列数判定（断点 760）不动 →
  趋势图与最近成绩、设置页按日趋势与单字轨迹图、导出与快照原样不动，
  平均峰值速度卡片不直绑桥接属性，取值仍走页面下发的快照。
- 口径辨析（有意定死，非放宽）：平均峰值速度是**各场峰值速度的均值**，
  不是最高峰值速度（各场 `peakSpeed` 原值的最大值：两库最高峰值速度
  相同而各场分布不同时，最高峰值速度相同、各场均值不同，见本轮
  鉴别例）；与 `average_speed` 同款“各场原值取均值”口径、取整 1 位
  小数；与逐周期 `avgPeakSpeed` 同款“各场峰值取均值”定义，仅聚合
  粒度不同：趋势是周期内取均值，本摘要是全库取均值。平均峰值速度
  不是平均速度：平均速度是各场 `speed` 原值的均值，峰值速度是单场内
  的峰值速度（见 ADR-275）。
- 演进（有意变更，非放宽）：`test_phase57_part1_profile_total_error_chars.py`
  与 `test_phase59_part1_profile_total_correct_chars.py` 的摘要键集
  断言随十一项演进（平均峰值速度末位），卡片断言随十二卡演进
  （平均峰值速度在平均正确率之后、模型末位，测试改名
  `test_summary_keys_exactly_ten_with_average_accuracy_last`→
  `test_summary_keys_exactly_eleven_with_average_peak_speed_last`、
  `test_eleventh_card_after_max_peak_speed_with_fallback`→
  `test_twelfth_card_after_average_accuracy_with_fallback`）；
  `test_phase50_closure.py`、`test_phase57_closure.py` 与
  `test_phase59_closure.py` 的摘要键集与卡片断言同步演进为十一项 /
  十二卡（测试改名
  `test_summary_keys_exactly_ten_with_average_accuracy_last`→
  `test_summary_keys_exactly_eleven_with_average_peak_speed_last`、
  `test_eleven_cards_in_order_average_accuracy_last`→
  `test_twelve_cards_in_order_average_peak_speed_last`、
  `test_eleventh_card_after_max_peak_speed_in_order`→
  `test_twelfth_card_after_average_accuracy_in_order`）；
  `test_phase60_closure.py` 与 `test_phase65_closure.py` 的“统计卡片
  十一卡原样不动”断言随十二卡演进（测试改名
  `test_stats_cards_eleven_cards_with_average_accuracy_last`→
  `test_stats_cards_twelve_cards_with_average_peak_speed_last`）；
  `test_phase66_closure.py`、`test_phase67_closure.py`、
  `test_phase68_closure.py` 与 `test_phase69_closure.py` 的卡片断言
  同步演进为十二卡（测试改名
  `test_summary_keys_exactly_ten_with_average_accuracy_last`→
  `test_summary_keys_exactly_eleven_with_average_peak_speed_last`、
  `test_eleven_cards_in_order_with_average_accuracy_last`→
  `test_twelve_cards_in_order_with_average_peak_speed_last`、
  `test_stats_cards_eleven_cards_unchanged`→
  `test_stats_cards_twelve_cards_unchanged`）；
  `test_phase66_part1_profile_max_peak_speed.py` 与
  `test_phase67_part1_profile_average_accuracy.py` 的摘要键集与卡片
  断言同步演进为十一项 / 十二卡（测试改名同上）；
  `test_qml_profile_page_complete.py` 的卡片断言随十二卡演进（测试改名
  `test_cards_hold_eleven_stat_cards`→
  `test_cards_hold_twelve_stat_cards`）。
- 编号说明：Phase 70 的 ADR 是连续的——287（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：平均峰值速度卡片只读展示，不参与排序键与窗口判定；
  摘要其余十键口径与取整不动。
- 不改峰值速度定义：平均峰值速度是各场 `peakSpeed` 原值的均值，
  取整 1 位小数，不由平均速度 `average_speed` 反推（`average_speed`
  是各场 `speed` 原值的均值，见 ADR-259）；趋势的逐周期 `avgPeakSpeed`、
  最近成绩表的单场峰值速度列与摘要的 `average_peak_speed` 只是聚合
  粒度不同，口径一致。
- 不改统计卡片：十二卡顺序、取值与列数判定均不动。
- 不改趋势图与单字轨迹：逐周期平均峰值速度与各轨迹图原样不动；本轮只
  补统计卡片，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场峰值速度只进统计卡片，不进快照与明细载体。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase70_part1_profile_average_peak_speed.py` 15 项
  与既有网关、Phase 50–69 收口与 part1、整页卡片组合计 269 项全过；
  改动文件 ruff check / format 通过（`bridge.py` 的 15 处 I001 与
  HEAD 版逐项一致，属既有导入排序问题，非本轮引入；其余改动文件
  全过）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3733 通过 / 28 失败 / 6 错误；失败与错误节点 34 项与
  基线 fail_after.txt 的 34 个节点逐项一致（含 FAILED / ERROR
  状态逐项一致），新增失败为 0（通过数较 Phase 69-part2 全量
  +10：本轮新增 15 项测试全部通过，另 5 个基线内 ui_probe 节点
  由通过翻转为失败 / 错误，属已知环境波动，与本轮改动无关，
  见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase70_part1.txt`
  与失败集比对
  `~/workspace/goals/typetype-ott/hidden_files/fail_run_phase70_part1.txt`）。

## 后续

- Phase 70-part1 完成；Phase 70 收口属下轮候选：个人中心
  统计卡片至此在今日字数、总字数、平均速度、最高速度、平均键准、
  总场次、总耗时、总错误字数、总正确字数、最高峰值速度与平均正确率
  之外，有平均峰值速度同口径卡片：同最高峰值速度不同各场峰值典型
  爆发水平的两库在平均峰值速度卡片上不再同高。下一次卡片集、峰值
  速度口径或卡片顺序语义漂移时，报红的是本轮测试，而不是悄悄把
  平均峰值速度算成最高峰值速度。
- 至此，个人中心统计卡片十二张（今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 /
  总正确字数 / 最高峰值速度 / 平均正确率 / 平均峰值速度）均已下发；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
