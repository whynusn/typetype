# ADR-122: Phase 5 第三个里程碑——薄弱字练习生成参数可调面板

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 5-part2（ADR-121）把生成参数固定为 10 / 5 / 20，并在“不做的事”
中明言：参数可调是独立的产品决策（默认值、持久化、与排序的联动），
须另立项。本轮即该立项：用户在薄弱字页能直接调“取几个字、每字几遍、
每行几字”，生成语义与后端链路不变；同时 Phase 4 收口门禁仍在生效
（WeakCharsPage 行数预算 100 行、根级具名函数清零），参数本体必须
落在生成器组件内，页面零改动。

## 决策

- `src/qml/weakchars/WeakPracticeGenerator.qml` 新增三个 int 属性，
  默认值与 part2 固定值一致，不改后端默认值口径：
  - `practiceCharCount: 10`（取前几个薄弱字），SpinBox 范围 1–50；
  - `repetitionsPerChar: 5`（每字遍数），SpinBox 范围 1–20；
  - `lineLength: 20`（每行字数），SpinBox 范围 5–100、步进 5。
- 面板形态：三个“标签 + SpinBox”横排 RowLayout，置于生成按钮行
  上方；SpinBox 用 RinUI 裸 `SpinBox`（与 NetworkSection /
  SliceSettingsPanel 同款），`onValueChanged` 直写属性，`generate()`
  调用时现取属性，不提前缓存、不另设中间状态。
- `generate()` 改为
  `bridge.generateWeakPractice(practiceCharCount, sortBy, w,
  repetitionsPerChar, lineLength)`；后端槽签名（ADR-120 链路：
  `n / sort_mode / weights / repetitions / line_length`，默认值
  10 / error_rate / None / 5 / 20）本就接受这三个参数，本轮不改
  任何后端 Python 代码，不新增后端槽。
- 空态文案同步参数化：无材料时显示“按当前排序取前 %1 个薄弱字，
  每字练 %2 遍”，随属性变化，不再写死 10 / 5。
- 范围取值的依据：字数上限 50（后端按排序取前 N 字，实际弱字不足
  时只取已有字数、空则空材料，故上限只是规模帽，不会凭空造字）；
  遍数上限 20（再高则单字重复主导整段，失去“针对性复练”意义）；
  行长下限 5 / 上限 100（与跟打页分片字数同一量级，步进 5 与
  SliceSettingsPanel 的段字数步进一致）。范围由 SpinBox from/to
  强制，用户手输超限值时 SpinBox 自身钳制，不在 generate() 里
  再写第二套钳制——单一钳制点，避免两处范围漂移。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做参数持久化：三个属性只属于生成器组件、会话内有效，页面
  不持有、切走页面即回到默认值。持久化须接设置存储（RuntimeConfig
  新字段 + 桥接读写 + 设置页入口），是独立的存储决策，不在本轮
  顺手加——否则一个 QML 面板会拖进 config schema 变更。
- 不做参数与排序的联动校验：排序方式变化不重置参数（参数是生成
  规模，排序是取字顺序，两者正交）；weighted 权重对象仍按 part2
  规则透传，与参数无关。
- 不改材料生成算法：堆式消相邻重复、seed 确定性、空输入空材料
  均沿用 ADR-120；参数只改变输入规模，不改变生成不变量。

## 实测验证（本轮逐项跑过，非推断）

- 新增目标测试 `tests/test_qml_weak_practice_generator.py` 的
  `test_generator_parameter_panel`（三组标签 / 绑定 / 范围 / 步进、
  参数不上浮页面、空态文案参数化），并同步更新
  `test_generator_holds_generate_body` 的调用断言（固定值调用 →
  属性传参调用）；目标测试合跑 33 测全过（含生成器 6 测、
  薄弱字页、Phase 4 收口、页面具名函数与 part1 后端链路回归）。
- `ruff check` / `ruff format --check` 通过（本轮未改后端 Python，
  仅测试文件受 format 约束）。
- 全量 pytest：1837 passed / 26 failed / 4 skipped / 3 errors
  （较 part2 的 1836 passed +1，即本轮新增 1 测且全过）；与 part2
  基线逐项比对：26 FAILED + 3 ERROR 全部同名一致，新增失败 0 项
  （既有失败仍为 update_checker / rule_interpreter /
  builtin_default_source / container_adapters 等环境性失败与
  ui_probe 抖动家族）。
- QML 语法经 `pyside6-qmlformat` 解析通过；`pyside6-qmllint`
  单文件输出仅 Info 级（RinUI 未进 lint 导入路径，与 part2 同级）；
  QML 真实加载由全量内含的 `tests/ui_probe` 冒烟覆盖。

## 后续

- 参数持久化（接 RuntimeConfig + 桥接读写）或参数预设（如“轻量 /
  标准 / 强化”三档）均须另立项，不在本轮顺带决策。
- Phase 5 后续里程碑仍按 ARCHITECTURE.md“后续方向”表排期
  （远端同步字符统计 / AI Typing Coach / 更细粒度学习分析均未启动）。
