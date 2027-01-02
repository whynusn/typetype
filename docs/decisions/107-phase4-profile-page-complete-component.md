# ADR-107: Phase 4 个人中心页整页组件化——剩余三区块抽成组件，页面只留编排（Phase 4-part36）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part35（ADR-106）只抽了个人中心页（ProfilePage）的打字趋势
区块，页面仍有 321 行内联：本地统计信息、统计卡片、最近成绩三组。
全仓 grep 已证实三组标识除 ProfilePage 本身外无任何外部引用
（historyList / typingHistoryRecords / todayTypedChars 等只在页面与
后端桥接属性中出现，ui_probe 场景按渲染文本而非节点名断言个人中心，
故抽取不影响场景）；三组各只消费 appBridge 的统计/历史属性与槽，
自洽性完整，是整页收尾的合适一轮。设置页已在 part34 做到“页面只做
编排”，个人中心页按同一模式收尾后，Phase 4 已组件化的页面再添一页。

## 决策

- 新增 `src/qml/profile/ProfileLocalStatsHeader.qml`（qmldir 注册
  `module profile`，根为 Frame，radius 12，与原页面本地统计 Frame
  一致；桥接经上下文 appBridge 直引，不另设 bridge 属性，与
  settings/ 区块及 ProfileTrendChart 约定一致），行为逐字保留：
  Logo（resourceBaseUrl + images/TypeTypeLogo.png，56×56）+
  “本地打字统计”/“打字历史与统计保存在本地”+ “%1 场”计数
  （appBridge.typingHistoryCount，>0 才可见）。
- 新增 `src/qml/profile/ProfileStatsCards.qml`（根为 GridLayout，
  与原页面统计卡片 GridLayout 一致），行为逐字保留：
  六卡片模型（今日字数 / 总字数 / 平均速度 / 最高速度 / 平均键准 /
  总场次）与取值公式（平均速度、最高速度 toFixed(0)，平均键准
  toFixed(1)）、卡片内标签行 icon+spacing 对齐（左 margin 22）；
  唯一等价改动：列数判定由原页面根宽（root.width >= 760 时 3 列
  否则 2 列）改为组件自身 width 判定——组件根宽即布局分配宽，
  与原页面内容宽等价，断点语义不变。
- 新增 `src/qml/profile/ProfileRecentResults.qml`（根为 Frame，
  radius 8，与原页面最近成绩 Frame 一致），行为逐字保留：
  表头行（日期 / 段 / 速度 / 键准 / 字数，id hDate/hSeg/hSpeed/hAcc/
  hChars）+ ListView（id historyList，行高 36、上限 240、下限 60、
  斑马纹、键准 >=98 成功色 / >=95 注意色、右键复制 scoreText 并
  弹“已复制到剪贴板”）+ 无记录 EmptyState（文案“暂无历史记录，
  打完一局后会自动记录”）。
- 间距常量各组件内自给：原页面根属性 `__xs=4`、`__sm=8`、
  `__md=16` 按各组件实际使用项定义（Header 用 __xs/__md，Cards
  与 Recent 用三项全量），页面只留编排用 `__lg=24`。
- 页面改动只做机械替换：ProfilePage 由 321 行缩为 45 行，
  只留 FluentPage 编排（title / horizontalPadding / wrapperWidth /
  active 属性与 onActiveChanged 的 loadTypingHistory 调用 +
  ColumnLayout 内四组件实例，顺序与原页面一致）；页面不再直接
  导入 QtQuick.Controls（QQC）、QtQuick.Window 与 ../components
  （ScrollBar 与 EmptyState 的导入随 Recent 组件迁移）。
- 既有测试同步：part35 测试的“页面仍持最近成绩”守卫已随整页
  收尾失效，改为断言页面实例化 ProfileRecentResults 且不再持有
  typingHistoryRecords/historyList；新增
  `tests/test_qml_profile_page_complete.py`（5 测）：四组件 qmldir
  注册、三组件各自语义与互斥引用、页面只做四区块编排且无任何
  区块残留标识（本地统计/卡片/最近成绩文案、historyList、
  typingHistoryRecords、GridLayout/ListView/Repeater 均不在页面）。

## 不做

- 不改三区块的文案、取值公式、着色阈值、行高与上限、右键复制
  行为及后端行为（列数判定断点值 760 不变，仅判定主体等价替换）；
- 不改打字趋势区块（ProfileTrendChart 原样保留）与 onActiveChanged
  的历史加载调用；
- 不碰设置页、载文中心与跟打页。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，79 个目标（76 → 79，
  随 part36 +3），加载失败 0、绑定环 0；唯一警告 1 条为既有
  Main.qml 的 RinUI Base enabled 覆盖警告，与本轮无关
  （三新组件与 ProfilePage 均加载成功且无消息）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_profile_page_complete.py 5 测通过；与
  tests/test_qml_profile_trend_chart.py、tests/test_qml_pages.py
  合跑 19 项均通过；ruff 新测试文件与修改文件 check 与
  format check 均通过。
- 全量 pytest：28 failed、1756 passed、4 skipped、6 errors（合计
  1794 测，较 part35 合计 1789 测 +5，即本轮新增 5 测）；失败 /
  错误节点剥离后缀后共 34 个，与 fail_after.txt 基线 34 个逐项
  完全一致，无新增失败节点、无基线节点转通过。细节见
  hidden_files/full_run_phase4_part36.txt。注：part35 全量文件
  记 29 个节点是该次 ui_probe 波动（5 个 ui_probe 节点当日通过），
  不是可比基线；本轮以 fail_after.txt 为比对口径。

## 后续

- 个人中心页整页组件化至此完成；Phase 4 下一轮按同一模式评估
  WeakCharsPage（220 行，排序/权重/字符卡片三组）或 UploadTextPage
  （244 行）的整页组件化，二者不在同一轮内混做；
- 或按 ADR-101 的后续转入分发瘦身（Phase 4 后段）。
