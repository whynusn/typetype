# ADR-280: Phase 66 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-06 | 最后验证: 2026-11-06 -->

## 背景

Phase 66-part1（ADR-279）已落地个人中心统计卡片最高峰值速度展示：
历史记录自带单场峰值速度 `peakSpeed`（单场内的峰值速度
`ctx.peaks.speed`，经 `_normalize_record` 以 `_safe_float` 归一：
缺失 / 非法归一为 0.0，负值不钳制、由消费侧守卫），趋势图已在
Phase 64-part1 下发逐周期 `peakSpeed`（周期内各场峰值速度原值的
最大值，取整 1 位小数，见 ADR-275），最近成绩表已在 Phase 65-part1
下发单场峰值速度列（单场 `peakSpeed` 原值直读、数值 1 位小数，见
ADR-277），但 `get_summary()` 只聚合速度 / 键准 / 字数 / 总耗时 /
总错误字数 / 总正确字数，从未聚合全库最高峰值速度：九张卡片只看得
到最高速度（各场 `speed` 原值的最大值），同最高速度不同峰值爆发的
两库在个人中心看不出差别。本轮 part1：`get_summary()` 新增
`max_peak_speed`（各场 `peakSpeed` 原值的最大值，取整 1 位小数；
缺失 / 非法 / 负值不计入，空库或无有效峰值 0.0，不由字数或总耗时
反推，与逐周期 `peakSpeed` 同款取最大口径，见 ADR-275，仅聚合粒度
不同）→ Bridge 新增 `typingHistoryMaxPeakSpeed` 属性 →
ProfileSnapshot 同步 → ProfilePage 下发 → ProfileStatsCards 新增
第十张卡片“最高峰值速度”（总正确字数之后、模型末位，数值 1 位小数、
单位“字/分”，图标用字体索引已有的
`ic_fluent_arrow_trending_20_regular`）；既有九卡顺序、取值与列数
判定不动；趋势图、最近成绩、导出、快照与明细载体均不动。
本收口不新增任何生产代码与统计口径，只把 part1 既定范围固化为自动化
门禁并宣告 Phase 66 完成：门禁覆盖 ADR-279/280 各一篇、最高峰值速度
不是最高速度、十卡顺序与最高峰值速度卡片末位、既有九卡与邻面原样不动。
多设备水位同步与 52dazi 官方格式仍未做：前者 ADR-185 的决策阻塞至今
有效，后者仍待用户决策，本收口不擅自实施、不把阻塞项写成已完成。

## 决策

- Phase 66 收口门禁（生产代码零改动）：新增
`tests/test_phase66_closure.py` 20 项收口门禁——ADR-279/280 各一篇
且收口 ADR 明言未做事项（多设备水位同步、52dazi）、part1 测试文件
仍在、ARCHITECTURE.md 宣告 Phase 66 已收口完成（ADR-280）；
鉴别例（同最高速度同字数同耗时同错字数的两库在最高峰值速度卡片上
不再同高）、最高峰值速度不是最高速度（两场 speed 同为 60.0、
peakSpeed 100 与 200：摘要 max_speed 60.0、max_peak_speed 200.0）、
摘要键集恰九项且最高峰值速度末位、取整 1 位小数、缺失 / 非法 / 负值
不计入、空库 0.0；桥接属性、快照同步与页面下发链路、十卡顺序固定
（今日字数 / 总字数 / 平均速度 / 最高速度 / 平均键准 / 总场次 /
总耗时 / 总错误字数 / 总正确字数 / 最高峰值速度，最高峰值速度末位）、
最高峰值速度卡片数值 1 位小数、单位“字/分”、图标
`ic_fluent_arrow_trending_20_regular`、卡片不直绑桥接属性、列数判定
断点 760；趋势图十指标、最近成绩表九列、设置页按日趋势总耗时分图、
单字轨迹错误字数与正确字数图原样不动；统计卡片不实例化其他个人中心
组件。
- 编号说明：Phase 66 的 ADR 是连续的——279（part1），本收口为 280。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改生产代码：本收口只加测试与文档，网关、QML、桥接、快照、
页面零改动。
- 不新增统计口径：不给摘要加新的聚合字段，不给统计卡片加第十一张
卡片，不改趋势窗口与补 0 语义，不给最高峰值速度卡片加排序键。
- 不做多设备水位同步：ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase66_closure.py` 20 项与
Phase 66-part1、网关、Phase 50-part1、Phase 50 收口、Phase 51-part1、
Phase 51 收口、Phase 52–56 收口、Phase 57-part1、Phase 57 收口、
Phase 58-part1、Phase 58 收口、Phase 59-part1、Phase 59 收口、
Phase 60-part1、Phase 60 收口、Phase 61–65 收口、Phase 64-part1、
Phase 65-part1、整页卡片组合 + 快照 + 趋势图组件计 440 项全过；
改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
比对：3623 通过 / 26 失败 / 3 错误；失败与错误节点 29 项
全在基线 fail_after.txt 的 34 个节点内，新增失败为 0
（通过数较 Phase 66-part1 全量 +20 = 本轮新增 20 项收口门禁；
6 个基线节点本轮通过，属 ui_probe 环境波动；
`test_every_scenario_passes` 由基线 ERROR 变为 FAILED，
同一节点——13 个 app 场景装配均报 `InvalidURL: Invalid port:
':1]'`，与本轮零生产代码改动无关，见 ADR-279 同款波动；见本轮全量运行记录
`~/workspace/goals/typetype-ott/hidden_files/full_run_phase66_part2.txt`
与失败集比对
`~/workspace/goals/typetype-ott/hidden_files/fail_run_phase66_part2.txt`）。

## 后续

- Phase 66 已收口完成：个人中心统计卡片十张（今日字数 / 总字数 /
平均速度 / 最高速度 / 平均键准 / 总场次 / 总耗时 / 总错误字数 /
总正确字数 / 最高峰值速度）均已下发并锁死门禁。下一次卡片集、
最高峰值速度口径或卡片顺序语义漂移时，报红的是本轮收口测试，而
不是悄悄把最高峰值速度算成最高速度或把卡片画错位置。
- 至此，个人中心页四区块（统计卡片十卡、趋势图十指标、最近成绩表
九列）均已收口完成；多设备水位同步与 52dazi 官方格式仍为后续候选，
仍待用户决策。
