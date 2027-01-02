# ADR-262: Phase 57-part2——Phase 57 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

Phase 57 只有 part1（ADR-261：个人中心统计卡片总错误字数展示——
历史记录自带单场错误字数 `wrongNum`（经 `_normalize_record`
以 `_safe_int` 归一），趋势图已在 Phase 53-part1 下发逐周期
`errorChars`，单字轨迹已在 Phase 34-part1 下发错误字数折线图，
设置页按日趋势主图已画逐日总错误数，但统计卡片仍没有错误总量：
`get_summary()` 只聚合速度 / 键准 / 字数 / 总耗时，从未加总错误
字数；个人中心七张卡片（今日字数 / 总字数 / 平均速度 / 最高速度 /
平均键准 / 总场次 / 总耗时）只看得到平均键准，同键准不同错误总量的
两库在个人中心看不出差别。本轮：网关摘要新增 `total_error_chars`——
各记录 `wrongNum` 原值相加，int，不由字数或平均速度反推；缺失 /
非法 / 负值由 `_safe_int` 钳制为 0，空库 0；摘要键集自此恰为
`{total_sessions, average_speed, max_speed, average_key_accuracy, total_chars, total_time_seconds, total_error_chars}`
七项，`total_error_chars` 末位；Bridge 新增
`typingHistoryTotalErrorChars` 属性（`typingHistorySummaryChanged`
通知，无 gateway 时 0，跟打结束即发该信号，卡片随之刷新）→
ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards 新增
第八张卡片“总错误字数”，在总耗时之后、模型末位，整数字数、单位
“字”，图标用已在用的 `ic_fluent_dismiss_20_regular`；既有七卡顺序、
取值与列数判定（宽 >= 760 时 3 列否则 2 列）不动；趋势图与最近成绩、
导出与快照均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 57 完成。编号说明：Phase 57 的 ADR
是连续的——261（part1），本收口为 262。

## 决策

- 宣告 Phase 57 完成：个人中心统计卡片至此在既有今日字数、总字数、
  平均速度、最高速度、平均键准、总场次与总耗时之外，已有错误总量同
  口径卡片——同字数同键准不同错误总量的两库在统计卡片上不再同高 →
  摘要 `total_error_chars` 为各记录 `wrongNum` 原值相加、int、
  不由字数或平均速度反推（两库总字数同为 1000、平均键准同为 95%，
  错误总量 10 字与 50 字在 `total_error_chars` 上一短一长） →
  脏数据下错误总量仍为原值（单场 10 字却错 25 字时
  `total_error_chars` 为 25，不由字数减正确字数反推） →
  缺失 / 非法 / 负值 `wrongNum` 钳制为 0（仅 5 字一场有效时
  `total_error_chars` 为 5；派生自 `_safe_int` 静态守卫，与逐周期
  `errorChars` 共用同一守卫：摘要一处 + 小时 / 天 / 周 / 月四粒度
  各一处，恰五处；`_normalize_record` 归一 `wrongNum` 时另有一处
  同一守卫） → 空库 `total_error_chars` 为 0 → 摘要键集恰七项
  `{total_sessions, average_speed, max_speed, average_key_accuracy, total_chars, total_time_seconds, total_error_chars}`，
  `total_error_chars` 末位 → 摘要 `total_error_chars` 与逐周期
  `errorChars` 同口径、仅聚合粒度不同（两日错误 3 + 7：摘要 10，
  趋势逐日 `errorChars` 之和亦为 10） → Bridge 新增
  `typingHistoryTotalErrorChars`（`Property(int,
  notify=typingHistorySummaryChanged)`，无 gateway 时 0；跟打结束即发
  `typingHistorySummaryChanged`，卡片随之刷新） → 快照
  `property int typingHistoryTotalErrorChars: 0` 并在
  `refreshHistorySummary()` 同步（`onTypingHistorySummaryChanged`
  时刷新摘要） → 页面下发 → 卡片新增第八张“总错误字数”（总耗时之后、
  模型末位，整数字数、单位“字”、图标
  `ic_fluent_dismiss_20_regular`，缺失以 0 兜底），卡片不直绑桥接属性
  → 既有七卡顺序、取值与列数判定（宽 >= 760 时 3 列否则 2 列）不动，
  总耗时卡片仍走 `_totalTimeValue` / `_totalTimeUnit` 分档秒 / 分钟 /
  小时、数值 1 位小数 → 趋势图错误字指标、最近成绩表六列（日期 / 段 /
  速度 / 键准 / 字数 / 耗时）、设置页按日趋势 `total_ms` 分图与
  `avg_ms` 分图、单字轨迹错误字数图原样不动，卡片不实例化其他个人中心
  组件、不碰导出。
- 收口门禁 `tests/test_phase57_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-261 与 ADR-262 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  ARCHITECTURE.md 宣告 Phase 57 已收口完成并引用 ADR-262；
  同字数同键准不同错误总量：两库总字数同为 1000、平均键准同为 95%，
  错误总量 10 字与 50 字不同——七张同高时第八张不再同高；
  错误总量为各记录原值相加、int（3 + 7 → 10）；
  脏数据下错误总量仍为原值（单场 10 字错 25 字 → 25）；
  缺失 / 非法 / 负值 `wrongNum` 钳制为 0；
  空库错误总量为 0；
  摘要键集恰七项，`total_error_chars` 末位；
  摘要与四粒度趋势共用 `_safe_int` 守卫（`wrongNum` 聚合恰五处，
  `_normalize_record` 归一另恰一处）；
  摘要错误总量与逐周期 `errorChars` 同口径、仅聚合粒度不同
  （两日 3 + 7：摘要 10，趋势之和亦为 10）；
  Bridge 暴露 `typingHistoryTotalErrorChars`（int 属性、
  `typingHistorySummaryChanged` 通知、无 gateway 时 0）并在跟打结束
  发摘要信号；
  快照持有并在摘要刷新时同步该值，页面下发、卡片不直绑桥接；
  八卡顺序固定总错误字数末位，整数字数、单位“字”、图标
  `ic_fluent_dismiss_20_regular`；
  总耗时卡片仍分档秒 / 分钟 / 小时、数值 1 位小数，列数断点 760 不动；
  趋势图错误字指标、最近成绩表六列、设置页按日趋势分图、单字轨迹
  错误字数图仍在，卡片不实例化其他组件、不碰导出。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、聚合、窗口：统计卡片总错误字数是只读展示，不参与
  排序键与窗口判定；摘要其余六键口径与取整不动。
- 不改错误字数定义：摘要 `total_error_chars` 取各记录 `wrongNum`
  原值相加，不用字数减正确字数反推（`total_chars − correctChars`
  在脏数据下会失真）；趋势的 `errorChars` 与摘要的
  `total_error_chars` 只是聚合粒度不同，口径一致。
- 不改最近成绩表：单场错误字数列属后续候选，本轮只收口统计卡片；
  六列顺序与取值、行高、斑马纹、键准着色、右键复制、空态均不动。
- 不改趋势图与单字轨迹：逐周期错误字数与错误字数折线图原样不动；
  本轮只收口统计卡片，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  `total_error_chars` 只进统计卡片，不进快照与明细载体。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase57_closure.py` 25 项
  与既有 Phase 57-part1、Phase 50–56 各 part 与收口、网关测试、
  整页卡片、趋势图组件与快照测试计 246 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3357 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
  全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
  （5 个基线节点本轮通过，属环境波动；
  test_every_scenario_passes 为基线同款节点，本轮 FAILED 而非
  ERROR，根因 ui_probe 场景装配 InvalidURL 环境问题，与本轮改动
  无关，见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase57_closure.txt`）。

## 后续

- Phase 57-part1 完成；Phase 57 已收口完成：个人中心
  统计卡片至此在今日字数、总字数、平均速度、最高速度、平均键准、
  总场次与总耗时之外，有错误总量同口径卡片：同字数同键准不同错误
  总量的两库在统计卡片上不再同高。下一次摘要键集、守卫口径或卡片
  顺序语义漂移时，报红的是本轮测试，而不是悄悄把错误总量当成字数
  减正确字数反推或把卡片画错位置。
- 至此，个人中心统计卡片八张（今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数）均已下发并
  逐 Phase 收口完成；多设备水位同步与 52dazi 官方格式仍为后续候选，
  仍待用户决策。
