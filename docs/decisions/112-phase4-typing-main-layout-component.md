# ADR-112: Phase 4 跟打页主布局组件化——最后的内联 ColumnLayout 抽成 typing/ 组件，页面不再持有布局本体（Phase 4-part41）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4-part40（ADR-111）收尾跟打页信号接线时已点名：跟打页
（TypingPage，516 行）与载文中心页（691 行）的剩余内联为核心本体，
留待后段评估；下一轮评估跟打页布局编排或载文中心核心本体，
二者不在同一轮内混做。本轮评估跟打页后确认：页面的逻辑子系统
此前已全部组件化（part1–part15、part40），页面仅剩最后的内联
ColumnLayout 本体未抽取——ToolLine / AI 生成条 / 进度条 / 暂停条 /
左侧 Flickable（上 pane / 成绩区 / 字帖条 / 下 pane / 分片状态条 /
历史区）/ 底部合计条；其余皆为组件实例、信号接线与页面别名。
布局抽取后，跟打页的组件化在布局层正式收口；载文中心页
核心本体仍是核心本体，留待后段评估，不在本轮混做。

布局抽取的难点不在顺序与尺寸（逐字搬运即可），而在页面其余
接线仍以原名直引布局内对象：upperPane / lowerPane / toolLine /
historyArea 在载文结果、pane 文本、历史记录、桥接同步、快捷键、
激活恢复等十余处接线中出现；若只把对象迁入组件而不透出，
全部接线都要改名，改动面与回归风险远大于布局本身。

## 决策

- 新增 `src/qml/typing/TypingMainLayout.qml`（qmldir 注册
  `module typing`，根为 Item、内层 ColumnLayout 撑满父项），
  布局本体逐字保留：顺序、尺寸、边距与可见性条件均与原内联一致。
- 输入一律由页面以属性供给，组件内不新增桥接直引（与
  SliceStatusBar / TypingTotalsBar 的展示组件约定一致）：
  字体三件套（fontSize / fontFamily / lineHeight，页面以
  typingFontConfig 供给）；状态布尔与数值（wenlaiLoading /
  aiTextLoading / typingProgress / progressVisible /
  typingPaused / lowerPaneEnabled，其中 progressVisible 为页面
  以 `charNum !== "0/0"` 判定、lowerPaneEnabled 为
  `!aiTextLoading`）；字帖三件套（zitiVisible / zitiSchemeText /
  zitiHintText，页面以桥接 zitiEnabled 与
  typingZitiHint.currentHint 派生）；分片九件套（sliceVisible /
  slicePrimaryText / sliceSecondaryText / sliceCriteriaText /
  slicePassCount / sliceMode / sliceIndex / totalSliceCount，页面以
  桥接分片字段与 typingSliceStatus 派生文本供给）；底部合计两件套
  （totalsTitleText / totalsStatsText，页面以桥接 windowTitle 与
  今日 / 总字数拼好后传入）。
- 输出以属性别名转发：toolLine / upperPane / lowerPane /
  historyArea 指向布局内对应对象，绑定链为直接 QML 属性读取，
  不经 JS 库函数指针（AGENTS.md 陷阱）。页面以同名别名承接，
  其余接线代码逐字不变——这是本轮刻意保留的最小改动面。
- 动作以四路信号转发，页面接线执行原内联本体与守卫：
  aiTextRequested（ToolLine 的 AI 推荐请求，页面守卫桥接非空后
  调 requestAiText）；prevSliceRequested / randomSliceRequested /
  nextSliceRequested（分片状态条段间导航，页面守卫桥接非空后调
  对应 load*Slice）。
- TypingPage 由 516 行缩为 425 行：内联 ColumnLayout 替换为
  TypingMainLayout 实例与输入供给、信号接线；页面只留组件实例、
  信号接线与四行 pane 别名，不再持有任何布局本体。

## 陷阱与修正（本轮实测，须逐字保留）

- 自命名绑定环：页面别名与实例属性同名时，实例内以裸名写
  `lowerPane: lowerPane` / `toolLine: toolLine`，Qt 会把右值解析
  为实例自身的同名属性而报 Binding loop（冒烟初版 3 环）。
  修正：唯二同名实例绑定显写布局实例
  （`lowerPane: typingMainLayout.lowerPane` /
  `toolLine: typingMainLayout.toolLine`），其余以裸名直引的
  JS 接线（非绑定）不受影响，不改。
- 独立冒烟零宽陷阱：组件根若直接用 ColumnLayout，独立冒烟
  加载时根项无确定尺寸，下 pane 文本区占位与历史表头委托
  以零宽求值，冒烟多出 1 绑定环与 2 警告。修正：根改为 Item、
  内层 ColumnLayout 以 `anchors.fill: parent` 撑满，独立加载
  即有确定尺寸；修正后冒烟与基线完全一致（仅目标数 +1）。
- 子组件内部既有的上下文直读（ScoreArea / HistoryArea /
  UpperPane / LowerPane 各自直读桥接）不在本轮改动范围；
  本组件自身不新增任何桥接直引，代码行去注释后无
  appBridge / typingPage / Window.window。

## 不做

- 不改布局顺序、尺寸、边距、可见性条件与各子组件本体；
- 不改页面其余接线的动作、守卫与调用顺序（分片结果收集、
  激活两步调用顺序、工具栏六路转发均逐字保留）；
- 不碰载文中心页核心本体（ColumnLayout / GridLayout 与
  薄转发函数区）——留待 Phase 4 后段评估。

## 验证

- ui_probe 冒烟：90 个目标（89 → 90，新组件 +1），加载失败 0、
  绑定环 0、警告 1（Main.qml 的 Member enabled 既有警告，
  与基线完全一致）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0。
- 新增 tests/test_qml_typing_main_layout.py（组件与 qmldir 注册、
  输入 / 别名 / 信号、页面实例与接线、页面零布局本体）。
- 既有测试改指组件的断言同步迁移：桥接同步、工具栏请求、
  状态条、字体配置、分片状态、页面级、分片状态条（共 7 份），
  其余断言不变；目标测试与分片状态条合跑均通过。
- 新增测试文件与改动测试文件 ruff format 通过，新测试文件
  ruff check 通过（既有测试文件的 FURB167 风格与基线一致，未新增）。
- 全量 pytest：28 failed、1779 passed、4 skipped、6 errors
  （合计 1817 测，较 part40 合计 1814 测 +3，即本轮新增 3 测）；
  失败节点 34 个与 fail_after.txt 基线 34 个逐项完全一致，
  无新增失败。细节见 hidden_files/full_run_phase4_part41.txt。

## 后续

- 跟打页布局层收口；页面现只剩组件实例、信号接线与 pane 别名。
- Phase 4 下一轮评估载文中心核心本体，不与本轮混做。
