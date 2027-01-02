# ADR-106: Phase 4 个人中心打字趋势子系统组件化——抽成 ProfileTrendChart，页面只留实例（Phase 4-part35）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part34（ADR-105）收尾时设置页七区块已全部组件化，
页面只做编排；个人中心页（ProfilePage）则仍全页内联
（490 行），其中打字趋势区块是自洽最完整的一组：趋势范围
切换、趋势数据派生、横轴标签格式化、柱状图与无数据占位
只消费 appBridge 的趋势属性与槽（typingHistoryDailyTrend /
setTrendRange），此前全仓 grep 已证实 trendChart /
trendRangeSelector / formatAxisLabel 等趋势标识除 ProfilePage
本身外无任何外部引用（ui_probe 场景亦不按名查找趋势节点），
是继设置页之后、按同一模式开启个人中心页组件化的合适首组。
统计卡片与最近成绩两组仍留在页面，不属本轮范围。

## 决策

- 新增 `src/qml/profile/ProfileTrendChart.qml`（qmldir 注册
  `module profile`，根为 Frame，与原页面趋势 Frame 一致；
  桥接经上下文 appBridge 直引，不另设 bridge 属性，与
  settings/ 区块约定一致），行为逐字保留：
  - 趋势范围切换整体迁入：Segmented（id `trendRangeSelector`，
    默认 currentIndex 1 即按天，四项按小时 / 按天 / 按周 /
    按月）切换时按索引映射 hour/day/week/month 调
    `appBridge.setTrendRange`；
  - 趋势数据派生整体迁入：Item（id `trendChart`）以
    `appBridge.typingHistoryDailyTrend` 为源，派生 displayData /
    hasData / maxChars / axisMax / labelStride / plotLeft /
    plotWidth / axisLabelWidth / chartValues / chartCategories；
  - 横轴标签格式化整体迁入：`formatAxisLabel` 按 period 分支
    （hour 取 11–13 位 + “时”、week 取 “-W” 后缀 + “第 N 周”、
    month 取 5–7 位 + “月”，其余取 5–10 位），labelStride > 1
    时隔行留空（首尾除外）；
  - 柱状图整体迁入：ChartView（id `trendChartView`）+
    BarCategoryAxis（透明标签）+ ValueAxis（min 0、max axisMax、
    tickCount 4）+ BarSeries/BarSet，柱宽按条数分档
    （>30 时 0.45，否则 0.72），无数据时 EmptyState 占位
    （文案“暂无趋势数据，多打几局后自动生成”）；
  - 间距常量组件内自给：原页面根属性 `__sm=8`、`__md=16`
    在组件根以 readonly 属性定义，区块体其余部分逐字搬运，
    不改任何派生公式与文案。
- 页面改动只做机械替换：删趋势 Frame 整块，增
  ProfileTrendChart 实例（`Layout.fillWidth: true`，保持原顺序：
  统计卡片之后、最近成绩之前）；页面不再直接导入 QtCharts
  （图表导入随组件迁移），增 `../profile` 导入；页面其余区块
  （本地统计信息、统计卡片、最近成绩）与 onActiveChanged 的
  loadTypingHistory 调用均不受影响。
- 既有测试同步：新增 `tests/test_qml_profile_trend_chart.py`
  （4 测）：组件与 qmldir 注册、范围切换与图表派生及轴标签
  分支、页面只做实例化且无趋势内部标识与 QtCharts 导入；
  页面其余区块（typingHistoryRecords / historyList）不受影响
  的守卫一并写入新测试。

## 不做

- 不改趋势范围映射、派生公式、轴标签分支、柱宽分档、
  图表配置与无数据文案及后端行为；
- 不改统计卡片、最近成绩区块与个人中心页其他逻辑；
- 不碰设置页、载文中心与跟打页。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，76 个目标（75 → 76，
  随 part35 +1），加载失败 0、绑定环 0、警告 0
  （ProfileTrendChart 与 ProfilePage 均加载成功且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_profile_trend_chart.py 4 测通过；与
  tests/test_qml_pages.py 合跑 14 项均通过；ruff 新测试文件
  check 与 format check 均通过。
- 全量 pytest：26 failed、1756 passed、4 skipped、3 errors（合计
  1789 测，较 part34 合计 1785 测 +4，即本轮新增 4 测）；
  失败 / 错误节点集 29 个，与 part34 失败集逐项完全一致，
  无新增失败节点；节点口径比对 `fail_after.txt` 基线（34 个）
  后亦无新增节点，另有 5 个基线节点本轮通过。细节见
  hidden_files/full_run_phase4_part35.txt。
- 页面行数 490 → 321 行；组件本身 185 行（含文件头约定注释
  与间距常量定义）。个人中心页至此趋势区块已组件化，统计
  卡片与最近成绩仍内联。

## 后续

- 个人中心页组件化继续：下一轮按同一模式评估统计卡片或
  最近成绩区块的独立成组（各组自洽性与外部引用须先 grep
  核实，不得为拆而拆）；
- 或按 ADR-101 的后续转入分发瘦身（Phase 4 后段），二者
  不在同一轮内混做。
