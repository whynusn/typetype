# ADR-246: Phase 49-part2——Phase 49 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-05 | 最后验证: 2026-11-05 -->

## 背景

Phase 49 只有 part1（ADR-245：每日趋势文本明细逐日行总耗时展示——
Phase 38 起 `build_daily_totals` 的 days 单日项已含 total_ms
（当日原值加总，1 位小数，非 avg_ms 反推），当日总耗时分图已画出它，
但同一展示区的逐日文本明细 `_formatDailyTrend` 每行仍只给击键 /
错误 / 错误率 / 平均耗时 / 当日字数五项，本轮只补文本明细：每行末
追加“总耗时 Xms”，当日字数之后、缺失以 0 兜底，字段为蛇形
total_ms（非单字轨迹的驼峰 totalMs）；空区间占位文案不动；卡片
description 同步追加一句；后端生产代码零改动，折线图、分图、导出
均不动）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为
自动化门禁并宣告 Phase 49 完成。编号说明：Phase 49 的 ADR
是连续的——245（part1），本收口为 246。

## 决策

- 宣告 Phase 49 完成：按日趋势至此在分图之外，已有总耗时同口径
  文本展示——days 单日项键集恰七项，且 total_ms 在 avg_ms 之后、
  末位 → 同均速不同总投入的两天在文本行总耗时上不再同高 →
  total_ms 是 Phase 38 的原值取整 1 位展示值、非平均值反推
  （6 次 / 300.12ms 鉴别例：avg_ms 取整 50.0ms，反推 300.0ms，
  原值取整 300.1ms）→ 空输入产出空 days，无记录天不进列表，
  不画成“总耗时 0ms”的假行 → 文本行格式固定：既有五项顺序不动、
  当日字数之后行末追加总耗时、缺失以 `(d.total_ms || 0)` 兜底、
  字段为蛇形 total_ms、函数体内总耗时恰出现一次（只进文本明细行）
  → 空区间占位文案“该区间内暂无日记录”原样不动 →
  Loaded 函数设 days 与文本（经 `_formatDailyTrend`）并置 loaded
  为真，失败分支清空 days 并置 loaded 为假、不含总耗时，
  不画假行 → 卡片 description 含“逐日文本明细每行末尾追加总耗时”，
  且既有趋势描述与当日总耗时分图描述原样保留 →
  文本函数与 Loaded 函数不画图、不导出，导出入口仍在失败分支之后。
- 收口门禁 `tests/test_phase49_closure.py` 固化以下不变量，
  均不联网、不启动 UI：
  ADR-245 与 ADR-246 恰各一篇，收口 ADR 明确多设备水位同步
  与 52dazi 官方格式仍为未做事项 / 后续候选；
  part1 测试文件仍在；
  ARCHITECTURE.md 宣告 Phase 49 已收口完成并引用 ADR-246；
  days 单日项键集恰七项：day / distinct_chars /
  total_keystrokes / total_errors / error_rate / avg_ms /
  total_ms，且 total_ms 在末位；
  同均速不同总投入：两天平均耗时同为 100.0ms，总投入
  1000ms 与 500ms 不同——平均耗时同高，文本行总耗时一高一低；
  原值取整口径：6 次 / 300.12ms 鉴别例，原值取整 300.1ms，
  不是 avg_ms 反推的 300.0ms；
  空输入产出空 days；
  文本行格式：既有五项顺序不动、当日字数之后行末追加总耗时、
  缺失以 `(d.total_ms || 0)` 兜底、蛇形字段、函数体内总耗时恰一次、
  不错用驼峰 totalMs；
  空区间占位文案原样不动；
  Loaded 设 days 与文本并置 loaded 为真，失败分支清空 days
  并置 loaded 为假且不含总耗时；
  Loaded 函数不含 Chart / export，导出入口仍在失败分支之后；
  卡片 description 含总耗时句且既有趋势描述原样保留；
  当日总耗时分图（metricField total_ms）原样不动；
  文本函数不画图、不导出。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不改排序、聚合、窗口：当日总耗时是只读加法展示，不参与
  排序键与窗口判定；趋势窗口（最近 N 天）与无记录天不进
  列表的语义不动。
- 不改折线图与分图：计数图、错误率图、平均耗时图、不同字数图、
  当日总耗时图各有自己的量纲与轴规则，本轮不顺手改它们。
- 不改导出：趋势导出走 Adapter / Bridge 的完整 days payload，
  本函数不参与导出，导出 JSON 口径 Phase 9-part4 已定。
- 不改失败语义：失败分支本就不清空已展示文本（只清 days 与
  loaded 标记），收口如实锁死该语义，不顺手改成清空文本。
- 不做多设备水位同步：展示是纯本机只读口径，不含设备
  维度；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase49_closure.py` 15 项
  与既有 Phase 49-part1、Phase 9-part2、Phase 10-part1、
  Phase 10-part2、Phase 37-part1、Phase 38-part1、Phase 38 收口、
  Phase 9 收口、Phase 10 收口组合计 85 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：3119 通过 / 26 失败 / 3 错误；失败与错误节点 29 项按测试身份
  全在基线 34 个节点内，新增失败为 0（另 5 个基线节点本轮通过，
  属环境波动；test_every_scenario_passes 由基线 ERROR 变为 FAILED，
  根因同为 ui_probe 场景装配 InvalidURL 环境问题，与本轮改动无关）。

## 后续

- Phase 49-part1 完成；Phase 49 已收口完成：按日趋势
  至此在分图之外，有总耗时同口径文本展示：同均速不同总投入的两天
  在文本行上不再同高。下一次文本行格式、载体键集或失败语义漂移时，
  报红的是本轮测试，而不是悄悄把平均值当成总量或把失败画成练过。
- 至此，累计报告 totals 与条目、单日榜单 totals 与条目、区间
  榜单 totals 与条目、双区间对比 totals 与条目、实体级
  to_dict()、薄弱字卡片、单字逐日轨迹文本明细与汇总行、按日
  趋势文本明细均已下发总耗时并逐 Phase 收口完成；多设备水位同步
  与 52dazi 官方格式仍为后续候选，仍待用户决策。
