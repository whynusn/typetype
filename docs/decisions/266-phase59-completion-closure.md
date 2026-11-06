# ADR-266: Phase 59-part2——Phase 59 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

Phase 59 只有 part1（ADR-265：个人中心统计卡片总正确字数展示——
历史记录自带单场字数 `charNum` 与单场错误字数 `wrongNum`
（经 `_normalize_record` 以 `_safe_int` 归一），趋势图已在
Phase 54-part1 下发逐周期 `correctChars`，单字轨迹已在
Phase 35-part1 下发正确字数折线图，统计卡片已在 Phase 57-part1
下发总错误字数，但 `get_summary()` 只聚合速度 / 键准 / 字数 /
总耗时 / 总错误字数，从未加总正确字数：八张卡片（今日字数 /
总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 /
总错误字数）只看得到总字数与总错误字数，同总字数同错误总量不同
正确总量的两库在个人中心看不出差别。本轮：`get_summary()`
新增 `total_correct_chars`（各记录已归一的单场字数减错误字数，
下限钳制为 0 后相加，int，不由字数或平均速度反推，与逐周期
`correctChars` 同款派生口径，见 ADR-255）→ Bridge 新增
`typingHistoryTotalCorrectChars` 属性 → ProfileSnapshot 同步 →
ProfilePage 下发 → ProfileStatsCards 新增第九张卡片“总正确字数”
（总错误字数之后、模型末位，整数字数、单位“字”，图标用字体索引
已有的 `ic_fluent_checkmark_20_regular`）；既有八卡顺序、取值
与列数判定不动；趋势图、最近成绩、导出、快照与明细载体均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 59 完成。编号说明：Phase 59 的 ADR
是连续的——265（part1），本收口为 266。

## 决策

- 宣告 Phase 59 完成：个人中心统计卡片至此在今日字数、总字数、
  平均速度、最高速度、平均键准、总场次、总耗时与总错误字数之外，
  已有总正确字数同口径卡片——同总字数同错误总量不同正确总量的
  两库在总正确字数卡片上不再同高 →
  `get_summary()` 新增 `total_correct_chars`：各记录单场正确字数
  `max(_safe_int(charNum) − _safe_int(wrongNum), 0)` 相加（int，
  空库 0，摘要键集恰八项且总正确字数末位；循环内复用同一
  `_safe_int` 调用求字数与错误字数，不新增守卫调用点，摘要
  `wrongNum` / `charNum` 守卫计数仍各为五处） →
  Bridge 新增 `typingHistoryTotalCorrectChars` 属性（`Property(int,
  notify=typingHistorySummaryChanged)`，缺失网关时 0） →
  ProfileSnapshot 新增同名属性并在 `refreshHistorySummary()` 同步
  （`onTypingHistorySummaryChanged` 时刷新，跟打结束即发摘要信号，
  卡片随之刷新；快照活动期同步） →
  ProfilePage 下发 → ProfileStatsCards 新增第九张卡片“总正确字数”
  （总错误字数之后、模型末位，整数字数、单位“字”，图标
  `ic_fluent_checkmark_20_regular`） → 既有八卡顺序、取值与列数
  判定（断点 760）不动 → 趋势图与最近成绩、设置页按日趋势与单字
  轨迹正确字数图、导出与快照原样不动，总正确字数卡片不直绑桥接
  属性，取值仍走页面下发的快照。
- 收口门禁 `tests/test_phase59_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-265 与 ADR-266 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  ARCHITECTURE.md 宣告 Phase 59 已收口完成并引用 ADR-266；
  同总字数同错误总量不同正确总量：两库各打 100 字、错误总量
  1 字与 25 字不同——总字数同高时总正确字数卡片 99 字与 75 字
  不再同高；
  单场正确字数是逐场钳制相加、int（单场 10 字却错 25 字 → 该场
  贡献 0，不由总字数减总错误字数反推：110 − 30 = 80 ≠ 95）；
  缺失 / 非法 / 负值字段贡献为 0；
  空库总正确字数 0；
  摘要键集恰八项且总正确字数末位；
  摘要与四粒度趋势共用同一 `_safe_int` 守卫（`charNum` /
  `wrongNum` 各五处，归一各另有一处）；
  摘要总正确字数与逐日趋势 `correctChars` 之和同口径（干净数据
  下两日 97 + 93 = 190）；
  Bridge 属性、摘要信号、快照同步、页面下发、卡片不直绑桥接；
  九卡顺序固定总正确字数末位，整数字数、单位“字”、图标
  `ic_fluent_checkmark_20_regular`；
  总耗时卡片分档秒 / 分钟 / 小时原样不动，列数断点 760 不动；
  趋势图正确字指标、最近成绩表错字列、设置页按日趋势
  `total_ms` / `avg_ms` 分图、单字轨迹正确字数图与错误字数图
  仍在，统计卡片不实例化其他个人中心组件、不碰导出。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、聚合、窗口：总正确字数卡片是只读展示，不参与排序键与
  窗口判定；摘要其余七键口径与取整不动。
- 不改正确字数定义：单场正确字数是已归一的字数减错误字数、下限
  钳制为 0，不由总字数减总错误字数反推（`total_chars −
  total_error_chars` 在脏数据 `wrongNum > charNum` 下会失真）；
  趋势的 `correctChars`、单字轨迹的正确字数折线图与摘要的
  `total_correct_chars` 只是聚合粒度不同，口径一致；注意干净数据
  下摘要逐场钳制相加与趋势逐周期钳制等价，脏数据同日多场时两者
  可以不同——这是钳制粒度不同，不是口径漂移。
- 不改统计卡片：九卡顺序、取值与列数判定均不动。
- 不改趋势图与单字轨迹：逐周期正确字数与正确字数折线图原样不动；
  本轮只收口统计卡片，不碰设置页。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体均不动；
  单场正确字数只进统计卡片，不进快照与明细载体。
- 不改右键复制：最近成绩表复制仍走既有 `scoreText`；行高、斑马纹、
  键准着色、空态均不动。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备维度；
  ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase59_closure.py` 25 项
  与既有 Phase 59-part1、Phase 50-part1、Phase 50 收口、
  Phase 51-part1、Phase 51 收口、Phase 52–56 收口、Phase 57-part1、
  Phase 57 收口、Phase 58-part1、Phase 58 收口、整页卡片测试
  计 251 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3414 通过 / 28 失败 / 6 错误；失败与错误节点 34 项
  与基线 fail_after.txt 的 34 个节点完全一致，新增失败为 0
  （见本轮全量运行记录
  `~/workspace/goals/typetype-ott/hidden_files/full_run_phase59_closure.txt`）。

## 后续

- Phase 59-part1 完成；Phase 59 已收口完成：个人中心
  统计卡片至此在今日字数、总字数、平均速度、最高速度、平均键准、
  总场次、总耗时与总错误字数之外，有总正确字数同口径卡片：
  同总字数同错误总量不同正确总量的两库在总正确字数卡片上不再
  同高。下一次卡片集、正确字数口径或卡片顺序语义漂移时，报红的
  是本轮测试，而不是悄悄把总正确字数算成总字数减总错误字数反推。
- 至此，个人中心统计卡片九张（今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 /
  总正确字数）均已下发并逐 Phase 收口完成；多设备水位同步与
  52dazi 官方格式仍为后续候选，仍待用户决策。
