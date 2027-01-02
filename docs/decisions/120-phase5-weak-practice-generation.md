# ADR-120: Phase 5 首个里程碑——薄弱字练习材料生成（后端链路）

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 4 已由 ADR-119 宣告完成（页面层组件化 + 跟打页重做 + 分发
瘦身），并明言“下一阶段按新需求立项，不沿用 Phase 4-part 编号”。
ARCHITECTURE.md “后续方向”表的高优先级项正是“基于薄弱字自动
生成练习材料”：薄弱字页至今只展示统计（`loadWeakChars`），用户
看到弱字却没有一键可练的材料。本轮落地该子系统的后端链路：
从已有薄弱字统计出发，离线生成可直接跟打的练习文本；QML 入口
（薄弱字页按钮与新组件）留待下一轮按 Phase 4 的组件化约定接线，
本轮不改任何 QML，避免触动 Phase 4 收口门禁（页面行数预算）。

## 决策

- 新增纯领域服务 `src/backend/domain/services/weak_practice_service.py`
  （`WeakPracticeService` + `WeakPracticeOptions` + `WeakPracticeMaterial`，
  无 Qt、无 IO、无数据库）：
  - 输入为薄弱字统计列表，输出仅由薄弱字组成的练习行；每个薄弱字
    恰好出现 `repetitions_per_char` 次（默认 5，覆盖保证），行按
    `line_length`（默认 20 字）切分。
  - 生成前按码点排序输入字集，同一 seed 下同一字集恒得同一材料
    （输入查询顺序不影响输出，便于复现与测试）；空输入返回空材料
    而非抛错，对应 UI 空态。
  - 相邻重复用堆式重排消除（每步取剩余最多且不等于上一字的字）：
    逐字贪心换位在尾部会失效（剩余全为同字时已无可换），本轮实测
    暴露该失败后改用堆式；各字次数相等时恒可做到零相邻重复。
    只有一种不同字时无法消除，属必然结果，不引入填充字——填充会
    稀释薄弱字密度。
- 编排走 UseCase（AGENTS.md 决策规则：有编排逻辑必须走 UseCase）：
  新增 `src/backend/application/usecases/generate_weak_practice_usecase.py`
  （`GenerateWeakPracticeUseCase`：取前 N 薄弱字 → 交领域服务生成），
  Worker 只做调用与结果整形，不持有编排逻辑。
- 新增 `src/backend/workers/weak_practice_worker.py`
  （`WeakPracticeWorker`，沿用 `WeakCharsQueryWorker` 模式：后台执行，
  避免薄弱字查询阻塞 UI 线程），结果以 `to_dict()` 交 QML。
- `CharStatsAdapter` 新增 `weakPracticeGenerated` 信号与
  `generateWeakPractice` 槽（无服务时发空材料，与 `loadWeakChars`
  的空服务行为一致）；`Bridge` 新增同名信号转发与槽
  （`generateWeakPractice(n, sortMode, weights, repetitions, lineLength, seed)`），
  `docs/reference/bridge-slots.md` 与 ARCHITECTURE.md 薄弱字链路同步更新。

## 实测验证（本轮逐项跑过，非推断）

- 新增目标测试 12 测全过（领域服务 8 测：覆盖次数、行切分、
  空输入、单字、seed 确定性、输入顺序无关、20 个 seed 零相邻重复、
  选项校验、to_dict 形态；编排链 4 测：UseCase 取字调用、Worker 整形、
  Adapter 空服务与转发），另 `test_char_stats_adapter.py` 与
  `test_qml_weakchars_page.py` 回归 8 测全过（合计目标 20 测全过；
  本轮未改 QML，弱字页测试仅作回归）。
- `ruff check` 通过；`ruff format` 后全量受改文件通过。
- 全量 pytest：1831 passed / 26 failed / 4 skipped / 3 errors（合计
  1864 测，较 part48 的 1852 测 +12，即本轮新增 12 测且全过；passed
  另 +5 来自 5 个旧失败/错误项本轮转过，属 ui_probe 抖动）；与 part48
  基线逐项比对：产品代码失败集完全一致（update_checker /
  rule_interpreter / builtin_default_source / container_adapters 等既有
  环境性失败），唯一新增失败项是 `test_every_scenario_passes` 由 ERROR
  转 FAILED——原因与 part48 同源（全部 13 个场景装配失败于环境 URL
  解析 `InvalidURL: Invalid port: ':1]'`，与本轮改动无关），属 ADR-119
  已记录的 ui_probe 抖动家族。细节见
  `hidden_files/full_run_phase5_part1.txt`。

## 不做的事（有意不做，勿当成遗漏补做）

- 不改任何 QML：薄弱字页入口按钮与“生成练习并载入跟打”接线是
  下一轮的独立里程碑（新 weakchars 组件 + 页面实例化，沿用
  Phase 4 约定，页面行数预算仍为 100 行）。
- 不用 AI / 联网生成例句：本轮目标是零额外服务器资源的本地工具，
  纯薄弱字复现练习已满足“针对性复练”；自然语例句生成若要做，
  须另立项评估语料来源与离线成本。
- 不把练习材料写盘或记入统计：材料是派生视图，每次按当前薄弱字
  现算；跟打该材料产生的击键统计自然经现有 `CharStatsService`
  累积，不另设通道。

## 后续

- 下一轮：薄弱字页“生成练习”入口（新 weakchars 组件承载按钮与
  参数，页面只做实例化与 `weakPracticeGenerated` 接线）+ 载入跟打
  的会话接线。
- Phase 5 后续里程碑按 ARCHITECTURE.md “后续方向”表排期（远端同步
  字符统计 / AI Typing Coach / 更细粒度学习分析均未启动）。
