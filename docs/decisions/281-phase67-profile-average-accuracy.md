# ADR-281: Phase 67-part1——个人中心统计卡片平均正确率展示

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

历史记录自带单场字数 `charNum` 与单场错误字数 `wrongNum`（经
`_normalize_record` 以 `_safe_int` 归一：缺失 / 非法归一为 0，负值钳制
为 0），趋势图已在 Phase 55-part1 下发逐周期 `accuracy`（周期内正确字数
/ 字数 × 100，取整 1 位小数，见 ADR-257），最近成绩表有单场键准列，
统计卡片有平均键准卡，但 `get_summary()` 只聚合速度 / 键准 / 字数 /
总耗时 / 总错误字数 / 总正确字数 / 最高峰值速度，从未聚合全库平均正确
率：十张卡片（今日字数 / 总字数 / 平均速度 / 最高速度 / 平均键准 /
总场次 / 总耗时 / 总错误字数 / 总正确字数 / 最高峰值速度）只看得到平均
键准（击键准确率），看不到字符正确率（例如两库各场键准同为 90.0、总字
数同为 110、总正确字数同为 100，一库是一场全对一场全错、一库是两场各
对九成，平均键准与总正确字数同高，正确率仍需进趋势图或逐场心算）。
本轮：`get_summary()` 新增 `average_accuracy`（各场正确率原值的均值，
取整 2 位小数；单场正确率 = 单场正确字数 / 单场字数 × 100，正确字数即
已归一的单场字数减错误字数、下限钳制为 0，字数为 0 的场不计入，空库或
无有效场 0.0，不由总正确字数 / 总字数反推，不是平均键准
`average_key_accuracy`）→ Bridge 新增 `typingHistoryAverageAccuracy`
属性 → ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards
新增第十一张卡片“平均正确率”（最高峰值速度之后、模型末位，数值 1 位
小数、单位“%”，图标用字体索引已有的
`ic_fluent_checkmark_circle_20_regular`）；既有十卡顺序、取值与列数
判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。本轮不新增
任何统计口径、载体格式、合并语义与界面组件：实地审计确认统计卡片是
最后一个只有平均键准、没有平均正确率维度的个人中心展示面（趋势图逐
周期正确率、最近成绩表单场键准列均已下发，均不在本轮范围；多设备水位
同步与 52dazi 官方格式仍为后续候选，仍待用户决策）。Phase 66 收口
（ADR-280）曾明言“不给统计卡片加第十一张卡片”，那是 Phase 66 本轮的
范围界定，不是永久禁令；本 Phase 67-part1 正是下一轮按既定演进路线
补齐该卡片。

## 决策

- `get_summary()` 新增 `average_accuracy`：各场正确率原值（单场正确
  字数 / 单场字数 × 100，正确字数 = 已归一的单场字数减错误字数、下限
  钳制为 0，与逐周期 `accuracy` 同款派生口径，见 ADR-257；字数为 0
  的场不计入，与速度 / 键准同款“只收有效值”守卫）取均值、取整 2 位
  小数（空库或无有效场 0.0，摘要键集恰十项且平均正确率末位；循环内
  复用同一记录遍历，不新增遍历） →
  Bridge 新增 `typingHistoryAverageAccuracy` 属性（`Property(float,
  notify=typingHistorySummaryChanged)`，缺失网关时 0.0） →
  ProfileSnapshot 新增同名属性并在 `refreshHistorySummary()` 同步 →
  ProfilePage 下发 → ProfileStatsCards 新增第十一张卡片“平均正确率”
  （最高峰值速度之后、模型末位，数值 `toFixed(1)`、单位“%”，图标
  `ic_fluent_checkmark_circle_20_regular`；取整 1 位小数与平均键准卡
  同款，不是最高峰值速度卡片的取整 0 位） → 既有十卡顺序、取值与列数
  判定（断点 760）不动 → 趋势图与最近成绩、设置页按日趋势与单字轨迹
  图、导出与快照原样不动，平均正确率卡片不直绑桥接属性，取值仍走页面
  下发的快照。
- 口径辨析（有意定死，非放宽）：平均正确率是**各场正确率的均值**，不是
  全库比值（总正确字数 / 总字数 × 100 是另一统计量：两库总字数 / 总
  正确字数相同而各场分布不同时，全库比值相同、各场均值不同，见本轮
  鉴别例）；与 `average_speed` / `average_key_accuracy` 同款“各场原值
  取均值”口径、取整 2 位小数；与逐周期 `accuracy` 同款“正确字数 /
  字数”定义，仅聚合粒度不同：趋势是周期内汇总比值，本摘要是各场正确
  率取均值。平均正确率不是平均键准：键准是击键准确率，正确率是字符
  正确字数占比（见 ADR-273）。
- 演进（有意变更，非放宽）：`test_phase57_part1_profile_total_error_chars.py`
  与 `test_phase59_part1_profile_total_correct_chars.py` 的摘要键集
  断言随十项演进（平均正确率末位），卡片断言随十一卡演进（平均正确率
  在最高峰值速度之后、模型末位，测试改名
  `test_summary_keys_exactly_nine_with_max_peak_speed_last`→
  `test_summary_keys_exactly_ten_with_average_accuracy_last`、
  `test_tenth_card_after_total_correct_chars_with_fallback`→
  `test_eleventh_card_after_max_peak_speed_with_fallback`）；
  `test_phase50_closure.py`、`test_phase57_closure.py` 与
  `test_phase59_closure.py` 的摘要键集与卡片断言同步演进为十项 /
  十一卡（测试改名
  `test_summary_keys_exactly_nine_with_max_peak_speed_last`→
  `test_summary_keys_exactly_ten_with_average_accuracy_last`、
  `test_ten_cards_in_order_max_peak_speed_last`→
  `test_eleven_cards_in_order_average_accuracy_last`、
  `test_tenth_card_after_total_correct_chars_in_order`→
  `test_eleventh_card_after_max_peak_speed_in_order`）；
  `test_phase60_closure.py` 与 `test_phase65_closure.py` 的“统计卡片
  十张原样不动”断言随十一卡演进（测试改名
  `test_stats_cards_ten_cards_with_max_peak_speed_last`→
  `test_stats_cards_eleven_cards_with_average_accuracy_last`）；
  `test_phase66_closure.py` 的摘要键集与卡片断言同步演进为十项 /
  十一卡（测试改名
  `test_summary_keys_exactly_nine_with_max_peak_speed_last`→
  `test_summary_keys_exactly_ten_with_average_accuracy_last`、
  `test_ten_cards_in_order_with_max_peak_speed_last`→
  `test_eleven_cards_in_order_with_average_accuracy_last`）；
  `test_phase66_part1_profile_max_peak_speed.py` 的摘要键集与卡片断言
  同步演进（测试改名
  `test_summary_keys_exactly_nine_with_max_peak_speed_last`→
  `test_summary_keys_exactly_ten_with_average_accuracy_last`、
  `test_tenth_card_after_total_correct_chars_with_fallback`→
  `test_eleventh_card_after_max_peak_speed_with_fallback`）；
  `test_qml_profile_page_complete.py` 的卡片断言随十一卡演进（测试改名
  `test_cards_hold_ten_stat_cards`→`test_cards_hold_eleven_stat_cards`）。
- 编号说明：Phase 67 的 ADR 是连续的——281（part1），收口属下轮候选。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改统计口径：平均正确率卡片只读展示，不参与排序键与窗口判定；
  摘要其余九键口径与取整不动。
- 不改正确率定义：平均正确率是各场正确率原值的均值，取整 2 位小数，
  不由总正确字数 / 总字数反推（全库比值是另一统计量，不是本键）；
  趋势的逐周期 `accuracy`、最近成绩表的单场键准列与摘要的
  `average_accuracy` 只是聚合粒度不同，定义一致（正确字数 / 字数）。
- 不改统计卡片：十一卡顺序、取值与列数判定均不动。
- 不改趋势图与单字轨迹：逐周期正确率与各轨迹图原样不动；本轮只补
  统计卡片，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场正确率只进统计卡片，不进快照与明细载体。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase67_part1_profile_average_accuracy.py`
  14 项与 Phase 66-part1、Phase 66 收口、Phase 50 收口、Phase 57-part1、
  Phase 57 收口、Phase 59-part1、Phase 59 收口、Phase 60 收口、Phase 65
  收口、整页卡片组合计 182 项全过；改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3637 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
  全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
  （通过数较 Phase 66-part2 全量 +14 = 本轮新增 14 项 part1 测试；
  5 个基线节点本轮通过，属 ui_probe 环境波动；失败集中于
  `test_update_checker.py` 的 `InvalidURL: Invalid port: ':1]'` 与
  ui_probe 隔离 / 场景节点，与本轮改动无关，见 ADR-279 同款波动；
  见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase67_part1.txt`
  与失败集比对
  `~/workspace/goals/typetype-ott/hidden_files/fail_run_phase67_part1.txt`）。
