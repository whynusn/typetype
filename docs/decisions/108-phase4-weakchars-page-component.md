# ADR-108: Phase 4 薄弱字页整页组件化——排序/权重/卡片三组抽成组件，页面只留状态与接线（Phase 4-part37）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part36（ADR-107）收尾个人中心页时已在“后续”中点名薄弱字页
为下一轮：WeakCharsPage 220 行内联，排序条、权重面板、单字卡片三组
自洽（各只消费页面状态与模型角色，不直引其它页面状态）；全仓 grep
已证实三组标识除 WeakCharsPage 本身外无任何外部引用（weakChars /
WeakChars 只在页面与后端桥接属性中出现，ui_probe 场景不按节点名
断言薄弱字页，故抽取不影响场景）；三组是薄弱字页的全部视觉区块，
整页收尾后 Phase 4 已组件化的页面再添一页。

## 决策

- 新增 `src/qml/weakchars/WeakCharsSortBar.qml`（qmldir 注册
  `module weakchars`，根为 RowLayout，与原页面排序行一致），行为
  逐字保留：排序方式文案 + 下拉（按错误率 / 按错误次数 / 加权评分，
  宽 140）+ 右侧填充；排序值由页面持有并传入，索引由 sortBy 派生
  （error_count→1、weighted→2，其余→0），切换且与当前值不同时只发
  sortChanged 信号，页面负责改值与重载——与原页面
  onCurrentIndexChanged 分支等价。
- 新增 `src/qml/weakchars/WeakCharsWeightPanel.qml`（根为 RowLayout，
  与原页面权重行一致），行为逐字保留：错误率 / 出现频率 / 错误次数
  三组权重下拉（模型 0~1 步进 0.1、初始索引 6/2/2、宽 56）与字段
  赋值（error_rate/total_count/error_count）；权重对象由页面持有并
  传入（共享同一 var 对象，字段赋值直接改页面对象），任一权重变化
  只发 weightChanged 信号，页面负责重载——与原页面三组
  onCurrentIndexChanged 分支等价。
- 新增 `src/qml/weakchars/WeakCharsCharCard.qml`（根为 Frame，
  radius 8、高 72，与原页面 Repeater 委托一致），行为逐字保留：
  六个模型角色改为同名组件属性（ch/errorCharCount/charCount/avgMs/
  errorRate/lastSeen），由页面委托按 model.<角色> 供给；字色 / 徽章
  severity / 进度条色的错误率阈值（>20 严重、>10 注意）、字宽 48、
  “已打 %1 次”/“平均 %1 ms”/“错误率: %1%”文案与 lastSeen 为空隐藏
  均不变。
- 权重面板可见性由页面按 sortBy === "weighted" 绑定，等价于原页面
  仅在排序切换分支内改 visible（初始 sortBy 为 error_rate 时均不可见）。
- 页面改动只做机械替换：WeakCharsPage 由 220 行缩为 84 行，只留
  sortBy/sortWeights 状态、reloadWeakChars（取前 10 条，weighted 时
  传权重对象否则传空对象）、weakCharsModel、weakestCharsLoaded 追加、
  onTypingEnded 与 onActiveChanged 重载、无记录 EmptyState（文案
  “暂无薄弱字记录，开始打字练习吧！”不变）与三组件实例化；页面不再
  直接导入 QtQuick.Controls（QQC，原页面未使用 QQC 类型）。

## 不做

- 不改排序模型、权重模型与初始值、取数条数、卡片文案、着色阈值、
  尺寸与后端行为（可见性绑定与索引派生为等价替换，语义不变）；
- 不改无记录 EmptyState 归属（仍在页面，因其直接依赖 weakCharsModel
  计数，非独立子系统）与桥接接线；
- 不碰上传页（UploadTextPage，ADR-107 后续的另一候选，留待下轮）
  与其它已组件化页面。

## 验证

- ui_probe 冒烟：新组件自动纳入目标，82 个目标（79 → 82，随 part37 +3），
  加载失败 0、绑定环 0、警告 0（三新组件与 WeakCharsPage 均加载成功
  且无消息；Main.qml 仅有 debug 级消息，不计入警告）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_weakchars_page.py 6 测通过；与
  tests/test_qml_profile_page_complete.py、
  tests/test_qml_profile_trend_chart.py、tests/test_qml_pages.py、
  tests/test_char_stats_sorting.py 合跑 35 项均通过；ruff 新测试文件
  check 与 format check 均通过。
- 全量 pytest：26 failed、1767 passed、4 skipped、3 errors（合计
  1800 测，较 part36 合计 1794 测 +6，即本轮新增 6 测）；失败 /
  错误节点 29 个全部属于 fail_after.txt 基线 34 个，无新增失败
  节点；基线中 5 个 ui_probe 节点本轮通过，属既有 ui_probe 环境
  波动（part35 全量亦记 29 个节点），不是可比口径变化。细节见
  hidden_files/full_run_phase4_part37.txt。

## 后续

- 薄弱字页整页组件化至此完成；Phase 4 下一轮按同一模式评估
  UploadTextPage（244 行，标题 / 内容 / 文件预览与手动输入 / 上传
  按钮组）的整页组件化，或按 ADR-101 的后续转入分发瘦身
  （Phase 4 后段）；二者不在同一轮内混做。
