# ADR-200: Phase 27-part3——Phase 27 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 27 只有 part1（ADR-198：纯领域 build_daily_range_ranking +
Service daily_range_ranking + CLI daily-range-ranking）与 part2
（ADR-199：Adapter 查看 / 导出 + Bridge 四路信号与三槽 +
设置页区间榜单卡与 Phase 10 柱状图展示区）。本轮不新增任何
统计口径、载体格式、合并语义与界面组件：实地审计 part1 +
part2 既定范围全部落地，把收口不变量固化为自动化门禁并
宣告 Phase 27 完成。
编号说明：Phase 27 的 ADR 是连续的——198（part1）、199（part2），
本收口为 200。

## 决策

- 宣告 Phase 27 完成：按日明细的“区间单字榜单”至此在 CLI 与
  设置页查看、导出四入口完整且被门禁锁死——纯领域跨日加法
  聚合（与日表加法合并语义一致）→ Service 先 flush 再读 →
  CLI daily-range-ranking → 设置页区间榜单卡查看 → 同卡导出
  （导出时重新聚合，不是上次查看的缓存 payload），四处同源
  同口径。
- 收口门禁 `tests/test_phase27_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-198 与 ADR-199 与 ADR-200 恰各一篇，收口 ADR 明确多设备
  水位同步与 52dazi 官方格式仍为未做事项；part1 / part2 测试
  文件与 Phase 26 收口测试文件仍在；
  闭区间语义：两端都计、区间外行不计、同一字跨日只计一次去重、
  覆盖天数含无记录的天、无记录天数 = 区间天数 − 有记录天数；
  三榜与分桶只统计达标字（聚合次数 >= min_count），totals
  不受 min_count 影响仍反映区间全量；榜单条目不含 day /
  min_ms / max_ms（跨日聚合后单日极值无意义）；
  只读不写库不记账不记回执：重复导出结果一致、库中行数内容
  不变；导出文件即 Service 榜单（与查看 / CLI daily-range-ranking
  --out 同口径）；
  导出时重新聚合：会话内未落库当日行经 flush 计入导出文件，
  不先查看也能导出当前权威值；
  无日仓退化为空榜仍查看与导出成功（不是失败）、非法区间与
  写盘失败零写盘且不发 exported；
  CLI 收口：stdout 与 --out 文件同口径；
  设置页闭环接线：区间榜单卡在区间汇总卡之后，查看与导出同卡、
  同起止日期框、同榜单参数框，卡片文案明示只读聚合、不写库、
  不记账、不记回执且与 CLI daily-range-ranking 同口径、先 flush；
  展示区在卡片外、共享 dailyRangeRankingLoaded 门控，三榜各一图
  一轴（errorRate / avgMs / charCount，不合图、不双轴）；
  Bridge / Adapter 查看与导出四路信号与三槽（查看 / 导出对话框 /
  导出直写）接线完整，Bridge 缺省导出文件名为
  char-stats-daily-range-ranking.json；
  导出失败隔离：导出成功与导出失败处理器只改状态行，不清空
  已展示的榜单与 loaded 标记（查看失败清空是查看语义，
  不是导出语义，本轮门禁把两者分开断言）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给榜单加周 / 月聚合、最好 / 最差日等新口径，不给榜单加
  确认对话框（榜单是只读查看，导出是本地写盘，没有写库副作用
  需要二次确认）。
- 不做多设备水位同步：榜单是纯本机区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase27_closure.py` 11 项（ADR 门禁 2 项 +
  榜单链不变量 5 项 + CLI 收口 1 项 + QML 闭环接线 3 项）与既有
  Phase 27-part1 组 16 项、Phase 27-part2 组 12 项、Phase 26 收口组
  11 项合计 50 项全过；ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2590 通过 / 26 失败 / 3 错误（较 Phase 27-part2 恰好
  +11，即本轮新测试）；失败与错误节点共 29 个，按节点身份全部
  落在基线 34 个节点之内，新增失败为 0；另有 5 个基线节点本轮通过
  （ui_probe 隔离与场景自检类）。其中 test_every_scenario_passes
  在基线中为 ERROR、本轮为 FAILED，属同一节点的结果形态变化：
  失败根因为应用装配 InvalidURL 环境性错误，与本轮零生产代码
  改动无关。

## 后续

- Phase 27 完成；“区间单字榜单”至此在 CLI 与设置页查看、导出
  四入口完整且被收口门禁锁死：下一次榜单口径、去重语义、导出
  文件格式或卡片文案漂移时，报红的是门禁本身，而不是悄悄算错
  区间榜单或写错文件。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项；
  下一 Phase 的立项待后续轮次实地核对 git log 后再定。
