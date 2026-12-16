# ADR-195: Phase 25-part3——Phase 25 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-03 | 最后验证: 2026-11-03 -->

## 背景

Phase 25 只有 part1（ADR-193：纯领域 build_daily_range_summary +
Service daily_range_summary + CLI daily-summary）与 part2（ADR-194：
Adapter / Bridge / QML 设置页区间汇总卡）。本轮不新增任何统计口径、
载体格式、合并语义与界面组件：实地审计 part1 + part2 既定范围
全部落地，把收口不变量固化为自动化门禁并宣告 Phase 25 完成。
编号说明：Phase 25 的 ADR 是连续的——193（part1）、194（part2），
本收口为 195。

## 决策

- 宣告 Phase 25 完成：按日明细的“区间汇总”至此不再是“调用方自己
  对逐日列表求和”的散落口径，而是一条被门禁锁死的链——纯领域
  聚合（与 build_daily_totals 同款 1 位小数口径）→ Service 先 flush
  再读 → CLI daily-summary → 设置页区间汇总卡，四处同源同口径。
- 收口门禁 `tests/test_phase25_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-193 与 ADR-194 与 ADR-195 恰各一篇，收口 ADR 明确
  多设备水位同步与 52dazi 官方格式仍为未做事项；part1 / part2
  测试文件仍在；
  闭区间语义：两端都计、区间外行不计、同一字跨日只计一次去重、
  覆盖天数含无记录的天、无记录天数 = 区间天数 − 有记录天数；
  只读不写库不记账不记回执：重复查询结果一致、库中行数内容不变；
  会话内未落库当日行经 flush 计入汇总（汇总值即当前权威值，
  不是“预览值”）；
  无日仓退化为零汇总（仍发 loaded，不是失败）、空区间零汇总
  不报错、非法区间抛错且零写盘；
  CLI 收口：stdout 与 --out 文件同口径、缺省区间覆盖全部有记录
  的天、非法区间返回码 2 且库不变；
  设置页闭环接线：区间汇总卡在删除卡之后（预警 → 删除 → 汇总
  查看的顺序），卡片文案明示只读聚合、不写库、不记账、不记回执
  且与 CLI daily-summary 同口径；Bridge / Adapter 汇总两路信号与
  双参槽接线完整。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不给汇总加周 / 月聚合、最好 / 最差日等新口径，不给汇总加导出
  按钮（导出仍走 CLI daily-summary --out），不给汇总加确认对话框
  （汇总是只读查看，没有写盘副作用需要二次确认）。
- 不做多设备水位同步：汇总是纯本机区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase25_closure.py` 11 项（ADR 门禁 2 项 +
  汇总链不变量 5 项 + CLI 收口 2 项 + QML 闭环接线 2 项）与既有
  Phase 25-part1 组 14 项、Phase 25-part2 组 8 项、Phase 24 收口组
  9 项合计 42 项全过；ruff check/format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：26 failed / 2530 passed / 3 errors；失败与错误节点共 29 个，
  按节点身份全部落在基线 34 个节点之内，新增失败为 0；另有 5 个
  基线节点本轮通过（ui_probe 隔离与场景自检类）。其中
  test_every_scenario_passes 在基线中为 ERROR、本轮为 FAILED，
  属同一节点的结果形态变化：失败根因为应用装配 InvalidURL
  环境性错误，与本轮零生产代码改动无关。

## 后续

- Phase 25 完成；“区间汇总”至此在 CLI 与设置页双入口完整且被收口门禁
  锁死：逐日列表求和口径不再散落调用方。下一次汇总口径、去重语义
  或卡片文案漂移时，报红的是门禁本身，而不是悄悄算错区间总量。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项；
  下一 Phase 的立项待后续轮次实地核对 git log 后再定。
