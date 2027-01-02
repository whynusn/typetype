# ADR-279: Phase 66-part1——个人中心统计卡片最高峰值速度展示

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场峰值速度 `peakSpeed`（单场内的峰值速度
`ctx.peaks.speed`，经 `_normalize_record` 以 `_safe_float` 归一：
缺失 / 非法归一为 0.0，负值不钳制、由消费侧守卫），趋势图已在
Phase 64-part1 下发逐周期 `peakSpeed`（周期内各场峰值速度原值的
最大值，取整 1 位小数，见 ADR-275），最近成绩表已在 Phase 65-part1
下发单场峰值速度列（单场 `peakSpeed` 原值直读、数值 1 位小数，见
ADR-277），但 `get_summary()` 只聚合速度 / 键准 / 字数 / 总耗时 /
总错误字数 / 总正确字数，从未聚合全库最高峰值速度：九张卡片
（今日字数 / 总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 /
总耗时 / 总错误字数 / 总正确字数）只看得到最高速度（各场 `speed`
原值的最大值），同最高速度不同峰值爆发的两库在个人中心看不出差别
（例如两库各场 `speed` 同为 60.0、一场峰值 100 一场峰值 200，最高
速度同为 60.0，九卡同高，峰值仍需进趋势图或逐场心算）。本轮：
`get_summary()` 新增 `max_peak_speed`（各场 `peakSpeed` 原值的
最大值，取整 1 位小数；缺失 / 非法 / 负值不计入，空库或无有效峰值
0.0，不由字数或总耗时反推，与逐周期 `peakSpeed` 同款取最大口径，
见 ADR-275，仅聚合粒度不同）→ Bridge 新增
`typingHistoryMaxPeakSpeed` 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第十张卡片“最高峰值速度”
（总正确字数之后、模型末位，数值 1 位小数、单位“字/分”，图标用
字体索引已有的 `ic_fluent_arrow_trending_20_regular`）；既有九卡
顺序、取值与列数判定不动；趋势图、最近成绩、导出、快照与明细载体
均不动。本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认统计卡片是最后一个只有最高速度、没有最高峰值速度维度
的个人中心展示面（趋势图逐周期峰值速度、最近成绩表单场峰值速度列
均已在 Phase 64 / 65 下发，均不在本轮范围；多设备水位同步与
52dazi 官方格式仍为后续候选，仍待用户决策）。Phase 65 收口
（ADR-278）曾明言“不给统计卡片加峰值速度卡片”，那是 Phase 65
本轮的范围界定，不是永久禁令；本 Phase 66-part1 正是下一轮按既定
演进路线补齐该卡片。

## 决策

- `get_summary()` 新增 `max_peak_speed`：各场 `peakSpeed` 原值
  （数值且 ≥ 0 才计入，与 `speed` 同款守卫、与逐周期 `peakSpeed`
  同款收集口径）取最大、取整 1 位小数（空库或无有效峰值 0.0，
  摘要键集恰九项且最高峰值速度末位；循环内复用同一记录遍历，不
  新增遍历） →
  Bridge 新增 `typingHistoryMaxPeakSpeed` 属性（`Property(float,
  notify=typingHistorySummaryChanged)`，缺失网关时 0.0） →
  ProfileSnapshot 新增同名属性并在 `refreshHistorySummary()` 同步 →
  ProfilePage 下发 → ProfileStatsCards 新增第十张卡片“最高峰值速度”
  （总正确字数之后、模型末位，数值 `toFixed(1)`、单位“字/分”，
  图标 `ic_fluent_arrow_trending_20_regular`；取整 1 位小数与趋势图
  峰值速度指标、最近成绩表峰值速度列同款，不是最高速度卡片的取整
  0 位） → 既有九卡顺序、取值与列数判定（断点 760）不动 →
  趋势图与最近成绩、设置页按日趋势与单字轨迹图、导出与快照原样不动，
  最高峰值速度卡片不直绑桥接属性，取值仍走页面下发的快照。
- 演进（有意变更，非放宽）：`test_phase57_part1_profile_total_error_chars.py`
  与 `test_phase59_part1_profile_total_correct_chars.py` 的摘要键集
  断言随九项演进（最高峰值速度末位），卡片断言随十卡演进
  （最高峰值速度在总正确字数之后、模型末位，测试改名
  `test_summary_keys_exactly_eight_with_total_correct_chars_last`→
  `test_summary_keys_exactly_nine_with_max_peak_speed_last`、
  `test_ninth_card_after_total_error_chars_with_fallback`→
  `test_tenth_card_after_total_correct_chars_with_fallback`）；
  `test_phase50_closure.py`、`test_phase57_closure.py` 与
  `test_phase59_closure.py` 的摘要键集与卡片断言同步演进为九项 /
  十卡（测试改名
  `test_summary_keys_exactly_eight_with_total_correct_chars_last`→
  `test_summary_keys_exactly_nine_with_max_peak_speed_last`、
  `test_nine_cards_in_order_total_correct_chars_last`→
  `test_ten_cards_in_order_max_peak_speed_last`、
  `test_ninth_card_after_total_error_chars_in_order`→
  `test_tenth_card_after_total_correct_chars_in_order`）；
  `test_phase60_closure.py` 与 `test_phase65_closure.py` 的“统计卡片
  九张原样不动”断言随十卡演进（测试改名
  `test_stats_cards_nine_cards_with_total_correct_last`→
  `test_stats_cards_ten_cards_with_max_peak_speed_last`、
  `test_stats_cards_nine_cards_unchanged`→
  `test_stats_cards_ten_cards_with_max_peak_speed_last`）；
  `test_qml_profile_page_complete.py` 的卡片断言随十卡演进（测试改名
  `test_cards_hold_nine_stat_cards`→`test_cards_hold_ten_stat_cards`）。
- 编号说明：Phase 66 的 ADR 是连续的——279（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：最高峰值速度卡片只读展示，不参与排序键与窗口判定；
  摘要其余八键口径与取整不动。
- 不改峰值速度定义：最高峰值速度是各场 `peakSpeed` 原值的最大值，
  取整 1 位小数，不由最高速度 `max_speed` 反推（`max_speed` 是各场
  `speed` 原值的最大值，见 ADR-271）；趋势的逐周期 `peakSpeed`、
  最近成绩表的单场峰值速度列与摘要的 `max_peak_speed` 只是聚合粒度
  不同，口径一致。
- 不改统计卡片：十卡顺序、取值与列数判定均不动。
- 不改趋势图与单字轨迹：逐周期峰值速度与各轨迹图原样不动；本轮只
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
  `tests/test_phase66_part1_profile_max_peak_speed.py` 13 项
  与既有网关、Phase 50-part1、Phase 50 收口、Phase 51-part1、
  Phase 51 收口、Phase 52–56 收口、Phase 57-part1、Phase 57 收口、
  Phase 58-part1、Phase 58 收口、Phase 59-part1、Phase 59 收口、
  Phase 60-part1、Phase 60 收口、Phase 61–65 收口、Phase 64-part1、
  Phase 65-part1、整页卡片组合计 402 项全过；改动文件 ruff check /
  format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3603 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
  全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
  （通过数较 Phase 65-part2 全量 +13 = 本轮新增 13 项；
  5 个基线节点本轮通过，属 ui_probe 环境波动；
  `test_every_scenario_passes` 由基线 ERROR 变为 FAILED，
  同一节点——13 个 app 场景装配均报 `InvalidURL: Invalid port:
  ':1]'`，与本轮改动无关，见 ADR-264 同款波动；见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase66_part1.txt`
  与失败集比对
  `~/workspace/goals/typetype-ott/hidden_files/fail_run_phase66_part1.txt`）。

## 后续

- Phase 66-part1 完成；Phase 66 收口属下轮候选：个人中心
  统计卡片至此在今日字数、总字数、平均速度、最高速度、平均键准、
  总场次、总耗时、总错误字数与总正确字数之外，有最高峰值速度同口径
  卡片：同最高速度不同峰值爆发的两库在最高峰值速度卡片上不再
  同高。下一次卡片集、峰值速度口径或卡片顺序语义漂移时，报红的
  是本轮测试，而不是悄悄把最高峰值速度算成最高速度。
- 至此，个人中心统计卡片十张（今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 /
  总正确字数 / 最高峰值速度）均已下发；多设备水位同步与 52dazi
  官方格式仍为后续候选，仍待用户决策。
