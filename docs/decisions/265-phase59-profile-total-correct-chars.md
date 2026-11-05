# ADR-265: Phase 59-part1——个人中心统计卡片总正确字数展示

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场字数 `charNum` 与单场错误字数 `wrongNum`
（经 `_normalize_record` 以 `_safe_int` 归一：缺失 / 非法 /
负值钳制为 0），趋势图已在 Phase 54-part1 下发逐周期
`correctChars`（已归一的逐周期字数减错误字数，下限钳制为 0），
单字轨迹已在 Phase 35-part1 下发正确字数折线图，统计卡片已在
Phase 57-part1 下发总错误字数，但 `get_summary()` 只聚合速度 /
键准 / 字数 / 总耗时 / 总错误字数，从未加总正确字数：八张卡片
（今日字数 / 总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 /
总耗时 / 总错误字数）只看得到总字数与总错误字数，同总字数同
错误总量不同正确总量的两库在个人中心看不出差别（例如两库各打
100 字、一场错 1 字一场错 25 字，正确总量 99 字与 75 字不同，
八卡同高，正确总量仍需进趋势图或逐场心算）。本轮：`get_summary()`
新增 `total_correct_chars`（各记录已归一的单场字数减错误字数，
下限钳制为 0 后相加，int，不由字数或平均速度反推，与逐周期
`correctChars` 同款派生口径，见 ADR-255）→ Bridge 新增
`typingHistoryTotalCorrectChars` 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第九张卡片“总正确字数”
（总错误字数之后、模型末位，整数字数、单位“字”，图标用字体索引
已有的 `ic_fluent_checkmark_20_regular`）；既有八卡顺序、取值
与列数判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计确认统计卡片是最后一个只有总字数与总错误字数、没有总
正确字数维度的个人中心展示面（趋势图逐周期正确字数、单字轨迹
正确字数折线图、按日趋势正确字数分图均已在 Phase 54 / 35 / 10
下发，均不在本轮范围；多设备水位同步与 52dazi 官方格式仍为
后续候选，仍待用户决策）。

## 决策

- `get_summary()` 新增 `total_correct_chars`：各记录单场正确字数
  `max(_safe_int(charNum) − _safe_int(wrongNum), 0)` 相加（int，
  空库 0，摘要键集恰八项且总正确字数末位；循环内复用同一
  `_safe_int` 调用求字数与错误字数，不新增守卫调用点，摘要
  `wrongNum` / `charNum` 守卫计数仍各为五处） →
  Bridge 新增 `typingHistoryTotalCorrectChars` 属性（`Property(int,
  notify=typingHistorySummaryChanged)`，缺失网关时 0） →
  ProfileSnapshot 新增同名属性并在 `refreshHistorySummary()` 同步 →
  ProfilePage 下发 → ProfileStatsCards 新增第九张卡片“总正确字数”
  （总错误字数之后、模型末位，整数字数、单位“字”，图标
  `ic_fluent_checkmark_20_regular`） → 既有八卡顺序、取值与列数
  判定（断点 760）不动 → 趋势图与最近成绩、设置页按日趋势与单字
  轨迹正确字数图、导出与快照原样不动，总正确字数卡片不直绑桥接
  属性，取值仍走页面下发的快照。
- 演进（有意变更，非放宽）：`test_phase57_part1_profile_total_error_chars.py`
  的摘要键集断言随八项演进（总正确字数末位），卡片断言随九卡演进
  （总正确字数在总错误字数之后、模型末位，测试改名
  `test_summary_keys_exactly_seven_with_total_error_chars_last`→
  `test_summary_keys_exactly_eight_with_total_correct_chars_last`、
  `test_eighth_card_after_total_time_with_fallback`→
  `test_ninth_card_after_total_error_chars_with_fallback`）；
  `test_phase50_closure.py` 与 `test_phase57_closure.py` 的摘要键集
  与卡片断言同步演进为八项 / 九卡（测试改名
  `test_eighth_card_after_total_time_in_order`→
  `test_ninth_card_after_total_error_chars_in_order`、
  `test_eight_cards_in_order_total_error_chars_last`→
  `test_nine_cards_in_order_total_correct_chars_last`）；
  `test_phase58_closure.py` 的“统计卡片八张原样不动”断言随九卡
  演进（测试改名 `test_stats_cards_eight_cards_with_total_error_last`→
  `test_stats_cards_nine_cards_with_total_correct_last`）；
  `test_qml_profile_page_complete.py` 的卡片断言随九卡演进（测试改名
  `test_cards_hold_eight_stat_cards`→`test_cards_hold_nine_stat_cards`）。
- 编号说明：Phase 59 的 ADR 是连续的——265（part1），收口
  属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：总正确字数卡片只读展示，不参与排序键与窗口判定；
  摘要其余七键口径与取整不动。
- 不改正确字数定义：单场正确字数是已归一的字数减错误字数、下限
  钳制为 0，不由总字数减总错误字数反推（`total_chars −
  total_error_chars` 在脏数据 `wrongNum > charNum` 下会失真）；
  趋势的 `correctChars`、单字轨迹的正确字数折线图与摘要的
  `total_correct_chars` 只是聚合粒度不同，口径一致。
- 不改统计卡片：九卡顺序、取值与列数判定均不动。
- 不改趋势图与单字轨迹：逐周期正确字数与正确字数折线图原样不动；
  本轮只补统计卡片，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场正确字数只进统计卡片，不进快照与明细载体。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase59_part1_profile_total_correct_chars.py` 13 项
  与既有网关、Phase 50-part1、Phase 50 收口、Phase 51-part1、
  Phase 51 收口、Phase 52–56 收口、Phase 57-part1、Phase 57 收口、
  Phase 58-part1、Phase 58 收口、整页卡片与趋势图组件计 226 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3394 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
  全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
  （5 个基线节点本轮通过，属 ui_probe 环境波动；
  `test_every_scenario_passes` 由基线 ERROR 变为 FAILED，
  同一节点——13 个 app 场景装配均报 `InvalidURL: Invalid port:
  ':1]'`，与本轮改动无关，见 ADR-264 同款波动；见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase59_part1.txt`）。

## 后续

- Phase 59-part1 完成；Phase 59 收口属下轮候选：个人中心
  统计卡片至此在今日字数、总字数、平均速度、最高速度、平均键准、
  总场次、总耗时与总错误字数之外，有总正确字数同口径卡片：
  同总字数同错误总量不同正确总量的两库在总正确字数卡片上不再
  同高。下一次卡片集、正确字数口径或卡片顺序语义漂移时，报红的
  是本轮测试，而不是悄悄把总正确字数算成总字数减总错误字数反推。
- 至此，个人中心统计卡片九张（今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 /
  总正确字数）均已下发；多设备水位同步与 52dazi 官方格式仍为
  后续候选，仍待用户决策。
