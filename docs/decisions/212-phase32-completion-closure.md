# ADR-212: Phase 32-part2——Phase 32 完成宣告与收口门禁

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 32 只有 part1（ADR-211：按日明细双区间对比变化发散图——
新增 QML 组件 DailyRangeComparisonDeltaChart.qml，零线居中、进步
向左成功色、退步向右警示色、单行文本同时给出基准 / 对比两端
错误率与差值，高度随行数算出；后端领域 / Service / Adapter /
Bridge / CLI 一行未动，口径全部复用 ADR-201 / ADR-202）。
本轮不新增任何统计口径、载体格式、合并语义与界面组件：
实地审计 part1 既定范围全部落地，把收口不变量固化为自动
化门禁并宣告 Phase 32 完成。编号说明：Phase 32 的 ADR 是
连续的——211（part1），本收口为 212。

## 决策

- 宣告 Phase 32 完成：按日明细的“双区间对比”至此在 CLI 与
  设置页查看、导出双入口之外，又有一张带符号差值的发散图——
  变化榜文本明细之外，进步 / 退步的幅度分布一眼可见——且被
  门禁锁死——两区间汇总同口径 → 总量差为 compare − base →
  变化榜只收两区间均达标且错误率有变化的字 → 发散图两榜合并
  按 delta 升序、零线居中、符号方向即视觉方向、单行同时给出
  两端点与差值，四处同源同口径。
- 收口门禁 `tests/test_phase32_closure.py` 固化以下不变量，均不
  联网、不启动 UI：
  ADR-201、ADR-202、ADR-203、ADR-211 与 ADR-212 恰各一篇，
  收口 ADR 明确多设备水位同步与 52dazi 官方格式仍为未做事项；
  part1 / part2 / Phase 28 收口 / Phase 32-part1 测试文件仍在；
  变化榜口径：进步榜只收 delta < 0、退步榜只收 delta > 0，
  不变的字与单侧字不进任何一榜，每项含 ch / baseErrorRate /
  compareErrorRate / deltaErrorRate；
  总量差为 compare − base：基准 40 次 / 10 错 / 25.0%，对比
  40 次 / 21 错 / 52.5%，差值去重 0 字 / 0 次 / +11 错 /
  +27.5 百分点 / +0.0ms；
  发散图合并排序：两榜合并后按 deltaErrorRate 升序，进步最大
  在上、退步最多在下；
  对称轴：axisMax = max(5, ceil(maxAbsDelta * 1.15))，正负同量程，
  零线恒居中，无 100 上限（裕度可超 100，那只是留白）；
  高度随行数算出：preferredChartHeight = 30 + 行数 * 26，
  空榜为 44，不固定 212；
  空榜不画空轴：两榜皆空时只显示“暂无达标字”占位，明确
  “无变化字”而不是“差值为 0”；
  发散图不复用柱状图、不走 QtCharts：发散条是普通 Rectangle，
  不依赖 BarSet 对负值的处理，柱状图实例仍为 6；
  只读不写库不记账不记回执：导出文件即 Service 对比（与查看 /
  CLI daily-range-comparison 同口径），重复导出一致；
  CLI 收口：stdout 与 --out 文件同口径；
  设置页闭环接线：发散图在总量差之后、变化榜文本明细之前，
  共享 dailyRangeComparisonLoaded 门控与同一 Loaded payload
  的两榜列表，高度绑定组件自算的 preferredChartHeight；
  Loaded 设两榜列表、Failed 清空两榜、导出成功 / 失败只改状态行、
  不碰已展示图与两榜列表（与 ADR-206 的导出失败隔离一致）；
  Bridge / Adapter 查看与导出四路信号与三槽接线完整。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改 QML / Adapter / Bridge / Service / Repo 生产代码：本轮
  生产代码零改动，只有收口测试、ADR 与 ARCHITECTURE.md 同步。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不把发散图与三张历史轨迹折线图合图、不加双轴：发散图量纲
  是百分点差值，轨迹图量纲是率 / 毫秒 / 次，各图各轴的立场
  与 ADR-159 / ADR-207 一致。
- 不给对比加周 / 月快捷区间、不加确认对话框（对比是只读查看，
  没有写库副作用需要二次确认）。
- 不做多设备水位同步：对比是纯本机双区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase32_closure.py` 12 项（ADR 门禁
  2 项 + 对比与发散不变量 5 项 + CLI 收口 1 项 + QML 闭环接线
  4 项）与既有 Phase 28-part1 组、Phase 28-part2 组、Phase 28
  收口组、Phase 32-part1 组合计 59 项全过；
  改动文件 ruff check / format 通过。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2726 通过 / 26 失败 / 3 错误（较 Phase 32-part1 恰好
  +12，即本轮新测试）；失败与错误节点共 29 个，按节点身份
  全部落在基线 34 个节点之内，新增失败为 0；另有 5 个基线节点
  本轮通过（ui_probe 隔离与场景自检类，含
  test_no_unexpected_warnings）。其中 test_every_scenario_passes
  在基线中为 ERROR、本轮为 FAILED，属同一节点的形态变化，根因为
  应用装配 InvalidURL 环境性错误，与本轮零生产代码改动无关。

## 后续

- Phase 32 完成；“双区间对比”至此在 CLI 与设置页查看、导出
  双入口、文本明细之外，又有一张带符号差值的发散图且被收口
  门禁锁死：下一次变化榜口径、差值符号语义、发散图量纲或卡片
  文案漂移时，报红的是门禁本身，而不是悄悄把进步画成负柱或
  把两端点丢掉。
- 下一阶段候选仍是多设备水位同步（须先定设备维度增量口径）与
  52dazi 官方格式迁移（仍被用户决策阻塞），均不在本轮立项。
