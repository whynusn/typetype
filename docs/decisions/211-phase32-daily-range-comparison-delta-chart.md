# ADR-211: Phase 32-part1——按日明细双区间对比变化发散图

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 28 收口后，按日明细双区间对比在 CLI 与设置页查看、导出
双入口之外只有文本明细：两区间汇总、总量差与逐字错误率变化榜
（ADR-201 / ADR-202 / ADR-203）。ADR-202 有意不给变化榜画图，
理由是两条：变化榜的量纲是带符号的百分点差值（进步为负），
Phase 10 的 DailyRankingBarChart 纵轴从 0 起、只画非负量，套用会
把进步画成负柱或截断；且单柱画不出基准 / 对比两端点。文本明细
同时给出两端错误率与差值，信息完整，但两榜各最多 50 条、默认
各 10 条时，用户仍须逐行读数才能回答“进步 / 退步的幅度分布”——
哪边变化大、哪边变化小，没有一眼可见的形状。本轮把 ADR-202
留下的“不画图”补齐为一张专为带符号差值设计的图，不改任何
统计口径。

编号说明：Phase 32 的首个里程碑为 211；Phase 32 的收口门禁属
后续轮次。

## 决策

- 新增通用发散图组件
  `src/qml/settings/DailyRangeComparisonDeltaChart.qml`（qmldir
  唯一注册），只读展示 Adapter
  charStatsDailyRangeComparisonLoaded 的两榜列表（most_improved
  与 most_worsened，每项含 ch / baseErrorRate / compareErrorRate /
  deltaErrorRate，与 build_daily_range_comparison 榜单条目同口径）。
  后端（领域 / Service / Adapter / Bridge / CLI）一行未动。
- 发散画法（解决 ADR-202 的两条反对理由，而不是绕过它们）：
  两榜合并后按 deltaErrorRate 升序排列，进步最大（最负）在上、
  退步最多（最正）在下；每行条区正中一条零线竖线，条从零线向左
  （进步，系统成功色）或向右（退步，系统警示色）伸出，条长 =
  |delta| / axisMax * 半区宽，符号方向即视觉方向；delta 为 0 的字
  本就不进两榜（ADR-201），万一出现也只画零宽条加文本，不谎称
  有变化。发散条是普通 Rectangle，不走 QtCharts、不复用
  DailyRankingBarChart，不依赖 BarSet 对负值的处理。
- 单行同时给出两端点与差值：每行文本为“±差值百分点（基准错误率%
  → 对比错误率%）”，单柱丢两端点的问题由文本补齐，图与文本
  互为校验，不互相替代。
- 对称轴：axisMax = max(5, ceil(maxAbsDelta * 1.15))，正负两端
  同量程，零线恒居中，两侧条长可直接比较；轴底 5 百分点与错误率
  图的轴底同款，1.15 裕度与各图同款；百分点差值无 100 上限——
  差值本身不超 100，但裕度可超 100，那只是留白，不是声称差值
  能超 100（与错误率图“轴顶不超 100%”的区别正在于此：彼为
  率本身，此为率之差）。
- 高度随行数算出，不固定 212：preferredChartHeight = 30 +
  行数 * 26，空榜为 44。榜单字数 1–50，两榜合计行数不定，固定
  高度会截断；调用方直接绑定该属性，不另算行数。空榜（两榜皆
  空）时不画空轴，只显示与文本区同款“暂无达标字”占位，明确
  “无变化字”而不是“差值为 0”。
- 设置页接线与既有榜单卡同款：CharStatsSyncSection 新增
  dailyRangeComparisonImprovedEntries /
  dailyRangeComparisonWorsenedEntries 两个属性，Loaded 赋值
  data.most_improved / data.most_worsened，Failed 清空；发散图
  在总量差之后、变化榜文本明细之前，共享
  dailyRangeComparisonLoaded 门控与同一 Loaded payload；导出
  成功 / 失败只改状态行、不碰已展示图（与 ADR-206 的导出失败
  隔离一致）。区间对比卡文案同步为“变化榜另有发散图”。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改领域 / Service / Adapter / Bridge / CLI 生产代码：变化榜
  口径全部复用 ADR-201，不改载体 / 合并 / 账本 / 回执。
- 不把发散图与三张历史轨迹折线图合图、不加双轴：发散图量纲
  是百分点差值，轨迹图量纲是率 / 毫秒 / 次，各图各轴的立场
  与 ADR-159 / ADR-207 一致。
- 不给对比加周 / 月快捷区间、不加确认对话框（对比是只读查看，
  没有写库副作用需要二次确认）。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不做多设备水位同步：对比是纯本机双区间聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase32_part1_daily_range_comparison_delta_chart.py`
  9 项（组件静态断言 4 项 + 设置页接线 3 项 + Loaded payload
  契约 2 项）与既有 Phase 28-part1 组、Phase 28-part2 组、Phase 28
  收口组、Phase 31-part1 组、Phase 31 收口组合计 68 项全过；
  改动文件 ruff check / format 通过；新 QML 组件 pyside6-qmllint
  退出码 0（仅 Unqualified access 类 Info，与既有组件同款写法）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2714 通过 / 26 失败 / 3 错误（较 Phase 31 收口恰好 +9，
  即本轮新测试）；失败与错误节点共 29 个，按节点身份全部落在
  基线 34 个节点之内，新增失败为 0；另有 5 个基线节点本轮通过
  （ui_probe 隔离与场景自检类，含 test_no_unexpected_warnings——
  新 QML 组件未引入 QML 警告）。

## 后续

- Phase 32-part1 完成；“双区间对比”至此在 CLI 与设置页查看、
  导出双入口、文本明细之外，有一张带符号差值的发散图：进步向左、
  退步向右、零线居中、单行同时给出两端错误率与差值。下一次
  变化榜口径、差值符号语义或卡片文案漂移时，报红的是本轮测试，
  而不是悄悄把进步画成负柱或把两端点丢掉。
- Phase 32 的收口（part2）属后续轮次：实地审计 part1 既定范围全部
  落地后，以收口门禁宣告 Phase 32 完成；下一阶段候选仍是多设备
  水位同步（须先定设备维度增量口径）与 52dazi 官方格式迁移（仍被
  用户决策阻塞），均不在本轮立项。
