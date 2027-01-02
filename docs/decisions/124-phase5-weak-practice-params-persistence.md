# ADR-124: Phase 5 第五个里程碑——薄弱字练习生成参数持久化

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 5-part3（ADR-122）把生成参数（字数 / 每字遍数 / 每行字数）
做成面板可调，但明确留了尾巴：三个属性只属于生成器组件、会话内
有效，重启即丢；当时的“不做的事”写明参数持久化须另立项。
用户每次打开薄弱字页都要把三组 SpinBox 重新拨回自己惯用的值，
这是 part3 完成后最直接的可感知缺口：参数是用户偏好，不是单次
生成的一次性输入，理应跨启动保留。

## 决策

- 配置段：`config.json` 新增独立 `weak_practice` 段，不复用 `ui`
  字典。`ui` 段有 RinUI AppUIConfigManager 运行期直写的并发语义
  （`_ui_dirty` 标志与磁盘值沿用规则），练习参数走它会沾上主题
  切换的 lost-update 风险；独立段遵循 `TextSessionConfig` 的既有
  模式：`WeakPracticeConfig` dataclass（默认值 10 / 5 / 20）+
  `_from_dict` / `_to_dict` + `reload()` 同步，RuntimeConfig 仍是
  唯一序列化者（见 AGENTS.md）。
- 钳制而非回默认值：`__post_init__` 把越界值贴到 QML 面板范围
  最近边界（字数 1–50、遍数 1–20、行长 5–100），非法类型由
  `_safe_int` 先回默认值。旧配置无此段时读回默认值，行为与
  part3 会话内一致，无需迁移分支。
- 写盘去重：`update_weak_practice_config()` 只接受关键字参数、
  未传字段保持现值；与现值相等时直接返回不写盘。QML 的参数变更
  处理器在读回与初始绑定时也会触发写调用，去重保证启动时不产生
  多余写盘。
- 桥接：Bridge 新增 `getWeakPracticeParams()`（`QVariantMap` 返回
  `charCount / repetitionsPerChar / lineLength`，无配置时返回默认值）
  与 `setWeakPracticeParams(int, int, int)` 两个槽，写法与既有的
  `loadSliceMetricsPrefs / saveSliceMetricsPrefs` 对齐；不设属性与
  通知信号——薄弱字页单实例，参数只在生成器创建时读回一次，不
  存在跨实例同步需求。
- QML：生成器新增 `loadPersistedParams()`（`Component.onCompleted`
  调用一次，桥接为空或返回空时静默保留默认值，缺失键只跳过该项）
  与 `persistParams()`；三组参数各设变更处理器，变更即写回。
  读回批量赋值期间 `_restoringParams` 标志抑制写回，否则一次启动
  要连写三次中间值。SpinBox 处理器本身不动，仍是直写属性；
  页面零改动，仍在 Phase 4 收口预算 100 行内。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做参数预设档（“轻量 / 标准 / 强化”）：预设是另一套交互
  （档位定义、档位与自定义值的互斥语义），ADR-122 已将其列为
  另立项，本轮只解决“上次的值还在”这一件事。
- 不做参数与排序的联动校验：排序方式变化不重置参数（参数是生成
  规模，排序是取字顺序，两者正交），与 ADR-122 的决定一致。
- 不做失败重试与全局通知：与 ADR-123 的边界一致，不顺带扩展。

## 验证

- 目标测试：新增 `tests/test_weak_practice_params.py`（配置段往返、
  钳制、非法类型、写盘 + reload、部分更新、无变化不写盘、Bridge
  槽静态接线）与 `tests/test_qml_weak_practice_generator.py` 新增
  读回 / 写回静态测试（读回抑制标志、三路变更处理器、创建时调用、
  页面不持有本体）；`tests/test_qml_weak_practice_generator.py`
  原“参数不写盘”断言随本里程碑改为持久化断言。
- ruff check：本轮文件通过（全仓 4 个 E402 为基线既有，与本轮无关）；
  ruff format 全仓通过。
- 全量测试与 part4 基线逐项比对（见提交信息），无新增失败。
