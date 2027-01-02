# ADR-123: Phase 5 第四个里程碑——薄弱字练习生成失败路径

<!-- 状态: accepted | 决策日期: 2026-10-31 | 最后验证: 2026-10-31 -->

## 背景

Phase 5-part1（ADR-120）落地了生成链路的成功路径：Worker 的
`succeeded` 经 `CharStatsAdapter._on_weak_practice_generated` 转发为
`weakPracticeGenerated`，QML 生成器 `receiveMaterial()` 复位
`generating` 并落地预览。但失败路径是断的：Worker 的 `failed` 只
走到 `CharStatsAdapter._on_weak_practice_failed` 写一条日志，不发
任何信号。后果是真实的：生成一旦失败（数据库不可用、排序参数
非法等），QML 的 `generating` 永远为真——生成按钮永久禁用、
BusyIndicator 一直转、用户得不到任何反馈，只能切走页面重进。
这是成功路径上线后必须补的另一半契约，不是锦上添花。

## 决策

- `CharStatsAdapter` 新增 `weakPracticeFailed = Signal(str)`；
  `_on_weak_practice_failed` 在原日志之外原样转发失败消息
  （Worker 的 `error_prefix` 已拼好“生成薄弱字练习失败”前缀，
  不在此处二次包装，避免两层前缀叠加）。
- `Bridge` 新增同名 `weakPracticeFailed = Signal(str)`，在
  `_connect_char_stats_signals` 中按既有信号转发惯例（薄适配层，
  见 AGENTS.md Bridge 职责）直连 Adapter 信号，不新增槽——
  生成入口仍是 part1 的 `generateWeakPractice` 一个槽。
- `WeakPracticeGenerator.qml` 新增 `practiceError: ""` 属性与
  `receiveFailure(message)`：只做两件事——`generating = false`
  与记错误文案；刻意不碰 `practiceText / practiceChars /
  totalChars`，上一轮成功材料仍可点“开始练习”，失败不摧毁
  已有成果。空消息时用通用文案兜底。
- 错误展示：`practiceError` 非空时在其下方显示一行
  `systemCriticalColor` 文案（与同目录 WeakCharsCharCard 的
  错误率配色同一 token）；`generate()` 开始时与
  `receiveMaterial()` 成功落地时清掉文案，旧错误不跨轮残留。
- 页面接线：`WeakCharsPage` Connections 新增
  `onWeakPracticeFailed` 直调 `receiveFailure`，不持有任何
  失败处理本体。两个处理器改写为单行形态，使页面从 100 行
  回到 99 行，仍在 Phase 4 收口预算 100 行内（预算测试
  `test_page_stays_within_phase4_budget` 看守）。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做失败重试：重试是新的交互决策（自动重试次数、退避、
  按钮文案），失败文案 + 用户手动再点生成已覆盖恢复路径。
- 不做全局通知：失败只影响薄弱字页内一块面板，走
  `appNotificationManager` 全局弹会打断其他页；页内文案
  已足够，且符合“组件自包含”的 Phase 4 约定。
- 不改成功路径语义：空材料（无薄弱字）仍走
  `weakPracticeGenerated` 空 dict、清旧预览；失败信号只用于
  Worker 真正抛错的情形，两者不混用——空材料不是失败。

## 验证

- 目标测试：`tests/test_weak_practice_chain.py` 新增失败信号
  转发单元测试；`tests/test_qml_weak_practice_generator.py`
  新增失败链静态测试（Adapter 信号定义与转发、Bridge 信号
  与接线、QML `receiveFailure` 本体不碰预览、错误行可见性
  绑定、页面接线与“页面不持有本体”守卫），共 12 测全过；
  ruff check/format 通过。
- 全量测试与 part3 基线逐项比对（见提交信息），无新增失败。
