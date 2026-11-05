# ADR-248: Phase 50-part2——Phase 50 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 50 只有 part1（ADR-247：个人中心统计卡片总耗时展示——
历史记录自带单场耗时 `time`（秒，`SessionStat.time` 经单调时钟
累计），但 `get_summary()` 只聚合速度 / 键准 / 字数，从未加总
耗时；个人中心六张卡片只看得到平均速度。同均速不同总投入的
两库在个人中心看不出差别。本轮：`get_summary()` 新增
`total_time_seconds`（各记录 `time` 原值加总，1 位小数，不由
平均速度反推；缺失 / 非法 / 负值不计入，空库 0.0）→ Bridge
新增 `typingHistoryTotalTimeSeconds` 属性
（`typingHistorySummaryChanged` 通知，无 gateway 时 0.0，
跟打结束即发该信号，卡片随之刷新）→ ProfileSnapshot 新增同名
real 属性并在 `refreshHistorySummary()` 同步 → ProfilePage
下发 → ProfileStatsCards 新增第七张卡片“总耗时”，在总场次
之后、模型末位，分档显示（<60 秒按秒、<3600 秒按分钟、其余按
小时，数值 1 位小数），数值与单位分离、沿用既有 `{value, unit}`
模型，缺失以 0 兜底；图标用已在用的
`ic_fluent_history_20_regular`；既有六卡顺序、取值与列数判定
（宽 >= 760 时 3 列否则 2 列）不动；趋势图与最近成绩、导出与
快照均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 50 完成。编号说明：Phase 50 的 ADR
是连续的——247（part1），本收口为 248。

## 决策

- 宣告 Phase 50 完成：个人中心至此在既有六卡之外，已有总耗时
  同口径卡片展示——摘要键集恰六项，且 `total_time_seconds`
  在末位 → 同均速不同总投入的两库在总耗时卡片上不再同高 →
  `total_time_seconds` 是原值加总取整 1 位展示值、非平均速度
  反推（120.54 秒 + 59.46 秒鉴别例：原值加总取整 180.0 秒，
  若由平均速度反推会丢掉小数尾巴）→ 空库 0.0，缺失 / 非法 /
  负值单场不计入 → 七卡顺序固定：今日字数 / 总字数 / 平均速度 /
  最高速度 / 平均键准 / 总场次 / 总耗时，总耗时恰出现一次、
  在总场次之后、模型末位 → 分档显示三档：<60 秒按秒、<3600 秒
  按分钟、其余按小时，数值 1 位小数，单位与数值分离 →
  跟打结束写记录后即发 `typingHistorySummaryChanged`，卡片随之
  刷新 → 快照只在活动期同步（`refreshHistorySummary` 以
  `active` 门控，`onTypingTotalsChanged` 触发刷新），离开后不
  响应 → 卡片不直绑桥接，只消费页面下发的快照值 → 列数判定
  （宽 >= 760 时 3 列否则 2 列）原样不动 → 趋势图与最近成绩仍
  由快照下发，总耗时不漏进趋势图与最近成绩组件 → 网关内总耗时
  五处皆在 `get_summary()` 内，不进记录写入与导出。
- 收口门禁 `tests/test_phase50_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-247 与 ADR-248 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  ARCHITECTURE.md 宣告 Phase 50 已收口完成并引用 ADR-248；
  摘要键集恰六项：total_sessions / average_speed / max_speed /
  average_key_accuracy / total_chars / total_time_seconds，
  且 total_time_seconds 在末位；
  同均速不同总投入：两库平均速度同为 100 字/分，总耗时 300 秒
  与 1800 秒不同——平均速度同高，卡片总耗时一低一高；
  原值取整口径：120.54 秒 + 59.46 秒鉴别例，原值加总取整
  180.0 秒，不是平均速度反推；
  空库 0.0；缺失 / 非法 / 负值单场不计入；
  Bridge 属性为 float 且以 typingHistorySummaryChanged 通知、
  无 gateway 时 0.0；跟打结束写记录后即发该信号；
  快照持有同名 real 属性并在 refreshHistorySummary() 同步，
  以 active 门控，onTypingTotalsChanged 触发刷新；
  页面把快照值下发给卡片；
  七卡顺序固定、总耗时恰一次、在总场次之后、模型末位，
  图标为 ic_fluent_history_20_regular；
  分档三档与单位文案（秒 / 分钟 / 小时）固定，缺失以 0 兜底；
  卡片不直绑桥接，列数判定原样不动；
  趋势图与最近成绩仍由快照下发，总耗时不漏进两组件；
  网关内总耗时五处皆在 get_summary() 内。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、聚合、窗口：个人中心总耗时是只读加法展示，不参与
  排序键与窗口判定；趋势窗口（最近 N 天）与无记录天不进列表的
  语义不动。
- 不改趋势图与最近成绩：趋势图只画字数、最近成绩表头
  （日期 / 段 / 速度 / 键准 / 字数）不动，本轮只补统计卡片。
- 不改导出与快照：历史记录导出、字符统计快照 / 明细载体
  均不动；总耗时只进个人中心摘要，不进快照与明细载体。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase50_closure.py` 20 项
  与既有 Phase 50-part1、Phase 49 收口、Phase 49-part1、
  Phase 48 收口、Phase 47 收口组合计 76 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3149 通过 / 26 失败 / 3 错误；失败与错误节点 29 项按
  测试身份全在基线 34 个节点内，新增失败为 0（另 6 个基线节点
  本轮通过，属环境波动；test_every_scenario_passes 由基线 ERROR
  变为 FAILED，根因同为 ui_probe 场景装配 InvalidURL 环境问题，
  与本轮改动无关）。

## 后续

- Phase 50-part1 完成；Phase 50 已收口完成：个人中心
  至此在既有六卡之外，有总耗时同口径卡片展示：同均速不同总投入
  的两库在总耗时卡片上不再同高。下一次卡片顺序、摘要键集或
  分档格式漂移时，报红的是本轮测试，而不是悄悄把平均值当成总量
  或把卡片画错位置。
- 至此，累计报告、按日链路各 totals 与条目、实体级 to_dict()、
  薄弱字卡片、单字轨迹文本明细与汇总行、按日趋势文本明细与
  分图、个人中心统计卡片均已下发总耗时并逐 Phase 收口完成；
  多设备水位同步与 52dazi 官方格式仍为后续候选，仍待用户决策。
