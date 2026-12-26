# ADR-213: Phase 33-part1——按日明细单字历史轨迹耗时区间图

<!-- 状态: accepted | 决策日期: 2026-11-04 | 最后验证: 2026-11-04 -->

## 背景

Phase 32 收口后，按日明细单字历史轨迹在 CLI 与设置页查看、导出
双入口之外已有三张断点语义折线图：错误率（ADR-207）、平均耗时
与击键数（ADR-209）。但这三张图都没有画出 payload 里本来就有的
minMs / maxMs：build_daily_char_history 的单日项自 ADR-204 起就
含 minMs / maxMs，平均耗时图只给中心值——同一天“时快时慢”的
波动幅度在图上是看不见的，用户只能靠逐日文本明细里的平均值猜。
ADR-209 留下的未阻塞候选正是“轨迹里尚未画出的量”，本轮只取
这一项：把每日耗时区间补齐为一张图，不改任何统计口径。

编号说明：Phase 33 的首个里程碑为 213；Phase 33 的收口门禁属
后续轮次。

## 决策

- 新增耗时区间图组件
  `src/qml/settings/DailyCharHistoryRangeChart.qml`（qmldir
  唯一注册），只读展示 Adapter
  charStatsDailyCharHistoryLoaded 的 series 列表（每项含 day /
  avgMs / minMs / maxMs / hasRecord，与 build_daily_char_history
  单日项同口径）。后端（领域 / Service / Adapter / Bridge / CLI）
  一行未动。
- 三线同轴毫秒，不双轴、不合图：最快线（minMs，次要色，宽 1）、
  平均线（avgMs，主色，宽 2）、最慢线（maxMs，次要色，宽 1）
  共用一个毫秒轴。上下界共用次要色是有意的：它们是同一个区间
  的一对端点，不是两个独立指标，靠纵向位置区分（下界在下、
  上界在上），平均线以主色居中可辨。不把区间线塞进错误率图或
  击键数图：百分比 / 次数量纲不同，分图立场与 ADR-159 /
  ADR-207 一致。
- 轴顶只看 maxMs：按构造 minMs <= avgMs <= maxMs（min 哨兵 0
  除外，见下），maxMs 定轴即覆盖三线；轴底 10ms、1.15 裕度，
  与平均耗时分图同款；毫秒没有天然上限，故不设错误率图那样的
  100 轴顶上限；刻度一位小数（%.1f），与平均耗时分图同款。
- 断点语义与错误率图完全同款（ADR-207）：横轴是自然日历下标，
  series 里的每一天（含无记录占位天）都占一个横坐标位置，日历
  间距不压缩；无记录天不画点、不连线、不补 0，连续有记录天
  构成一段，每段是独立的 LineSeries（先 removeAllSeries 再按段
  createSeries，无记录天只触发 flush，不 append）；孤立单日也
  是一段，pointsVisible 保证单点仍可见；全是占位天时不画空轴，
  显示“暂无有记录天，折线图无点可画（无记录天不画成 0）”占位
  文案。门控只能是 hasRecord，不能是数值是否为 0。
- minMs == 0 是哨兵，不是 0ms（本轮最关键的一条语义，勿当成
  普通数值处理）：按 DailyCharStat 实体定义，minMs == 0 表示
  当日尚无正确击键（只有正确击键才更新 min）。因此最快线在
  minMs == 0 的天断开、不画点、不把 0 连进最快线；平均线与
  最慢线照常续段（maxMs 含错误击键的实际耗时，avgMs 含罚时，
  均为 payload 原值，不 reinterpret）。把哨兵 0 画成最快点会
  谎称“那天最快 0ms”，与占位天画成 0 是同一类错误。
- 设置页接线与既有轨迹展示区同款，但位置有意放在逐日文本明细
  之后：区间图在同一展示区内，共享 dailyCharHistoryLoaded 门控
  与同一 dailyCharHistorySeries，高度同为 212，Loaded 设 series /
  Failed 清空 series、导出成功 / 失败只改状态行、不碰已展示轨迹
  与四张图（与 ADR-206 / ADR-208 / ADR-210 的导出失败隔离一致）。
  放在文本明细之后而不是三图之间，是有意的：Phase 31 门禁锁死
  的三图顺序（错误率 → 平均耗时 → 击键数 → 文本明细）与计数
  原样不动，新图只作同一展示区内的补充，不插队改旧顺序；
  卡片文案同步为三图描述子串原样保留、另加“另有耗时区间图”
  与 min 哨兵说明，不改写旧子串。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改领域 / Service / Adapter / Bridge / CLI 生产代码：轨迹口径
  全部复用 ADR-204，不改载体 / 合并 / 账本 / 回执。
- 不把区间画成填充带（AreaSeries）：上下界加平均线三条
  LineSeries 已能表达区间与中心，填充带需另证 AreaSeries 动态
  建线的上下界装配语义，不在本轮引入未经验证的 QtCharts 用法。
- 不给轨迹加 min_count 门槛、不加周 / 月快捷区间、不加确认
  对话框（轨迹是只读查看，没有写库副作用需要二次确认）。
- 不改协议仓与 hub 仓：不在另外两仓提交，不动三仓的 main 分支，
  不尝试 git push（本地提交 only，沿用本任务硬约束）。
- 不修基线失败：全量失败与错误仍是既有基线节点，本轮新增失败
  为 0，不借机扩大范围。
- 不做多设备水位同步：轨迹是纯本机只读聚合，不含设备维度、
  不比较水位、不做冲突解决；ADR-185 的决策阻塞至今有效。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新
  `tests/test_phase33_part1_daily_char_history_range_chart.py`
  10 项（组件静态断言 5 项 + 设置页接线 2 项 + Loaded payload
  契约 2 项 + ADR 断言 1 项）与既有 Phase 29 三组、Phase 30 两组、Phase 31 两组、
  Phase 32 两组合计全过；改动文件 ruff check / format 通过；
  新 QML 组件 pyside6-qmllint 退出码 0（仅 Unqualified access
  类 Info，与既有组件同款写法）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen，
  LD_LIBRARY_PATH 指 hidden_files/qtlibs 补 libEGL）与基线逐项
  比对：2736 通过 / 26 失败 / 3 错误（较 Phase 32 收口恰好
  +10，即本轮新测试）；失败与错误节点共 29 个，按节点身份
  全部落在基线 34 个节点之内，新增失败为 0；另有 5 个基线节点
  本轮通过（ui_probe 隔离与场景自检类，含
  test_no_unexpected_warnings——新 QML 组件未引入 QML 警告）。
  其中 test_every_scenario_passes 在基线中为 ERROR、本轮为
  FAILED，属同一节点的形态变化，根因为应用装配 InvalidURL
  环境性错误，与本轮零后端改动无关。

## 后续

- Phase 33-part1 完成；“单字历史轨迹”至此在 CLI 与设置页查看、
  导出双入口之外，有错误率、平均耗时、击键数三张断点语义折线图
  加一张耗时区间图与逐日文本明细：平均值之外，每日时快时慢的
  波动幅度一眼可见，且 min 哨兵 0 不会被画成 0ms。下一次轨迹
  口径、占位天语义、区间图量纲或卡片文案漂移时，报红的是本轮
  测试，而不是悄悄把缺失画成零点或把哨兵画成最快值。
- Phase 33 的收口（part2）属后续轮次：实地审计 part1 既定范围全部
  落地后，以收口门禁宣告 Phase 33 完成；下一阶段候选仍是多设备
  水位同步（须先定设备维度增量口径）与 52dazi 官方格式迁移（仍被
  用户决策阻塞），均不在本轮立项。
