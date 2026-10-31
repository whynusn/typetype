# ADR-121: Phase 5 第二个里程碑——薄弱字练习材料生成 QML 入口

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 5-part1（ADR-120）只落地了薄弱字练习材料生成的后端链路，
并明言“QML 入口（薄弱字页按钮与新组件）留待下一轮按 Phase 4
的组件化约定接线”。本轮补上该缺口，使“看到弱字 → 生成练习 →
开始跟打”端到端可用；同时 Phase 4 收口门禁仍在生效
（WeakCharsPage 行数预算 100 行、根级具名函数清零），入口必须
以新组件承载本体、页面只留实例与接线。

## 决策

- 新增 `src/qml/weakchars/WeakPracticeGenerator.qml`（ColumnLayout 根，
  在 `weakchars/qmldir` 注册），生成按钮 + 材料预览 + 开始练习
  三件套整体落在此组件：
  - `generate()`：桥接非空且未在生成中时置 `generating` 并调
    `bridge.generateWeakPractice(10, sortBy, w, 5, 20)`——取前 10 个
    薄弱字、每字 5 遍、每行 20 字，seed 不指定（后端 `Random(None)`
    每次顺序不同）；weighted 时传权重对象否则传空对象，参数规则
    与 `WeakCharsReloader.reload()` 一致；进行中按钮禁用、
    BusyIndicator 转动，重复点击不重复发请求。
  - `receiveMaterial(data)`：页面 Connections 接线调用；写
    `practiceText / practiceChars / totalChars` 并清 `generating`；
    空材料（无薄弱字时后端发空 dict）清掉旧预览，不残留上一轮材料。
  - `startPractice()`：先 `navigateToTyping()` 再调既有
    `bridge.loadFullText(practiceText, "weak_practice", "薄弱字练习")`。
- 不新增后端槽：载入复用既有全文载入路径 `loadFullText`
  （`setup_custom_session("weak_practice")` + `textLoaded` 信号链）。
  顺序取载文中心“先进入打字页再载文”的惯例；跟打页载文接线
  无 active 守卫（见 TypingSignalConnections.qml 文件头：载文结果
  必须始终处理，否则异步载文完成时页面非活跃会丢信号），故即使
  跳转与载文同函数内先后执行，`textLoaded` 也不会丢失。
- 跳转复用 HubActivationHandler 的写法：组件自身是 Item，函数体
  在 Item 作用域内解析 `Window.window`（Connections 不是 Item，
  附加属性无从解析，见 AGENTS.md 陷阱）；`Qt.resolvedUrl` 以本文件
  所在 `weakchars/` 目录为基准，故用 `../pages/TypingPage.qml`
  拼出与 hub 组件相同的绝对 URL。
- 页面改动只 12 行净增（88 → 100 行，恰在预算内，不超预算）：
  实例化组件（桥接 / 排序方式 / 权重对象以绑定供给）+ Connections
  内 `onWeakPracticeGenerated` 直调 `receiveMaterial`；页面不直接调
  `generateWeakPractice / loadFullText`，不定义根级具名函数。

## 实测验证（本轮逐项跑过，非推断）

- 新增目标测试 `tests/test_qml_weak_practice_generator.py`（5 测：组件
  与 qmldir 注册、generate 本体、receive 与载入本体、页面只接线、
  页面预算）全过；`test_qml_weakchars_page.py`、
  `test_qml_phase4_closure.py`、`test_qml_pages_named_functions.py`
  与 part1 的弱字后端测试（service / chain / char_stats_adapter）
  回归全过，合计目标测试 34 测全过。
- `ruff check` 通过；`ruff format --check` 受改测试文件通过
  （本轮未改后端 Python 代码；`src/backend/` 另有 3 处既有 E402，
  均在未改动的薄转发 shim 内，与本轮无关）。
- 全量 pytest：1836 passed / 26 failed / 4 skipped / 3 errors
  （合计 1869 测，较 part1 的 1864 测 +5，即本轮新增 5 测且全过）；
  与 part1 基线逐项比对：FAILED + ERROR 清单 29 项完全一致，
  新增失败 0 项（既有失败仍为 update_checker / rule_interpreter /
  builtin_default_source / container_adapters 等环境性失败与
  ui_probe 抖动家族）。
- QML 语法另经 `pyside6-qmlformat` 解析通过（exit 0）；
  `pyside6-qmllint` 单文件输出仅 Info 级导入提示（RinUI 未进
  lint 导入路径），与既有组件单文件 lint 结果同级；QML 真实加载
  由全量内含的 `tests/ui_probe` 冒烟覆盖。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做生成参数可调面板（字数 / 遍数 / 行长固定为 10 / 5 / 20）：
  参数可调是独立的产品决策（默认值、持久化、与排序的联动），
  须另立项，不在本轮顺手加下拉框。
- 不做分片载入：材料全文载入，分片模式由跟打页既有设置另行
  控制，不在此处拼 `sliceOptions`；全文材料本身只有约 200 字，
  分片收益极小。
- 不把练习材料写盘或记入统计：材料是派生视图，每次按当前薄弱字
  现算（与 ADR-120 一致）；跟打该材料产生的击键统计自然经现有
  `CharStatsService` 累积。
- 不改 `weakPracticeGenerated` 的页面 Connections 守卫：沿用薄弱字页
  既有 `enabled: weakCharsPage.active`（与 `weakestCharsLoaded` 同款），
  生成是本地数据库查询、耗时极短，用户在生成完成前切走页面会丢
  结果——与既有弱字列表行为一致，不在本轮单独立一套无守卫接线。

## 后续

- 下一轮：Phase 5 后续里程碑按 ARCHITECTURE.md“后续方向”表排期
  （远端同步字符统计 / AI Typing Coach / 更细粒度学习分析均未启动）；
  或为生成器加参数可调面板（须另立项决策默认值与持久化）。
