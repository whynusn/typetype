# ADR-125: Phase 5 第六个里程碑——薄弱字练习生成顺序种子控制

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 5-part1（ADR-120）起后端链路就支持 `seed`：同一种子同字集
恒得同一材料，便于复现与复练。但 part2–part5 的 QML 入口从未
透传种子——`generate()` 一直以 5 参调用，Bridge 槽的第 6 参恒为
默认值 `None`，每次生成都是 `Random(None)` 的新顺序。用户想“再练
一遍刚才那份材料”或“把这份顺序分享给别人复现”时没有任何抓手，
这是薄弱字练习子系统最后一个未暴露到界面的后端参数，也是本轮
收口的缺口。

## 决策

- 种子语义以 QML 侧的 `-1` 为哨兵：`-1` 表示每次随机，`>= 0`
  表示固定种子；任何负值在配置层统一归一为 `-1`。哨兵而不
  用可空值，是因为 QML → PySide 的 `Slot(int, …)` 整型槽无法
  干净地传递“无种子”：`-1` 在整型通道内无歧义，且与既有三参
  参数面板的整型风格一致。
- 翻译只发生在 Bridge 槽边界：`generateWeakPractice()` 把
  `seed` 翻译为 `resolved_seed`（`>= 0` 原样透传，否则 `None`）
  再交 Adapter；Adapter / Worker / UseCase / 领域服务继续以
  `None` 表示随机，零改动。翻译点唯一，日后若 QML 改用可空
  类型，只需改这一处。
- 配置：`WeakPracticeConfig` 新增 `seed: int = -1`，`__post_init__`
  只把负值归一为 `-1`，上限不钳制（`Random` 接受任意非负整数；
  QML 面板只开放 0–999999 的常用范围，手写大种子配置仍有效）。
  `_from_dict` 缺失或非法类型时回 `-1`，旧配置无此键时读回
  默认随机，行为与 part5 之前一致，无需迁移分支；
  `update_weak_practice_config()` 新增 `seed` 关键字参数，
  `None` 表示不传（保持现值），与既有三参的“未传保持”规则一致。
- 桥接：`getWeakPracticeParams()` 返回值新增 `seed`（无配置时
  返回 `-1`）；`setWeakPracticeParams` 新增四参重载
  `@Slot(int, int, int, int)`，`seed=None` 时不传种子（保持现值），
  因此三参旧调用不会把已存的固定种子重置为随机；
  QML 的 `persistParams()` 一律四参写回。
- QML：生成器新增 `practiceSeed`（持久化，默认 `-1`）与
  `seedDraft`（输入框编辑缓冲，不直接持久化）。种子行 = 种子
  SpinBox（0–999999，改值即选固定种子）+ 模式切换按钮（固定时
  显示“随机顺序”、随机时显示“固定顺序”，固定时沿用 `seedDraft`
  不必重填）。`generate()` 六参传种子并记 `pendingSeed`，
  `receiveMaterial()` 落地时才记 `usedSeed`——失败不覆盖旧预览
  的种子说明，状态行展示的始终是当前预览实际所用的种子模式：
  有材料时缀“固定种子 #N / 随机顺序”，无材料时缀“固定种子
  #N / 每次随机”。页面零改动，仍在 Phase 4 收口预算 100 行内，
  生成器不新增文件（weakchars 目录仍为 4 个组件）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不把种子写进材料 `to_dict()`：材料是派生视图，种子模式由
  QML 在生成 / 落地时刻的 `pendingSeed / usedSeed` 快照说明，
  不为此扩展后端材料结构与既有 `to_dict` 契约。
- 不做种子预设档与“分享种子”导出：种子值已在状态行明示，
  用户可口头 / 手工复现；预设档与导出是另一套交互，另立项。
- 不做“按种子重排已有材料”：种子只在生成时刻生效，已生成
  的材料不二次洗牌；想换顺序就重新生成。

## 验证

- 目标测试：`tests/test_weak_practice_params.py` 新增种子默认 /
  归一 / 写盘 + reload / 部分更新保持 / 回随机 / Bridge 槽与边界
  翻译静态断言，既有 `_to_dict` 精确断言随种子字段同步更新；
  `tests/test_qml_weak_practice_generator.py` 新增种子控制静态
  测试（属性、输入框范围、改值语义、模式按钮、生成六参调用、
  落地种子快照、状态行文案），生成调用与持久化断言随六参 /
  四参调用同步更新。
- ruff check：本轮改动行无新增项（与 part5 基线同为 21 项既有）；
  ruff format 本轮文件通过；qmllint 仅既有 Warning（`var w`
  提升，part2 起）与 Info 级导入噪声，无错误。
- 全量测试与 part5 基线逐项比对（见提交信息），无新增失败。
