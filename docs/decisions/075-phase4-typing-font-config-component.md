# ADR-075: Phase 4 字体配置组件化——跟打页 FontLoader 与 FontMetrics 抽成 TypingFontConfig（Phase 4-part4）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1/part2/part3（ADR-072/073/074）抽出状态条与快捷键
后，`TypingPage.qml` 仍有约 35 行字体配置与页面混写：内置默认
字体与用户自选字体两个 FontLoader，加共享 FontMetrics（字号 /
字体族 / 行高）。ADR-074 后续已点名它为下一单元：它是跟打页
内聚完整、依赖清晰的又一个子系统，适合按同一模式整体抽出：
本轮后页面不再残留 FontLoader / FontMetrics 块，只剩布局编排
与各 Pane / 组件实例及转发接线。

## 决策

- 新增 `src/qml/typing/TypingFontConfig.qml`（qmldir 注册），原
  两个 FontLoader 与 FontMetrics 整体迁入，视觉与行为逐字保留：
  - 内置字体源 `resourceBaseUrl + "fonts/LXGWWenKai-Regular.ttf"`
    不变（应用级上下文属性，与 ToolLine 等组件用法一致）。
  - 用户字体路径转 `file:///` 的处理不变（Windows 反斜杠替换、
    绝对路径判别），操作对象由原 `appBridge.readerFontPath`
    改为组件传入属性。
  - 字体族回退链不变：用户字体就绪 > 内置字体就绪 >
    `monospace`；共享字号初始 40 不变。
- 组件接口收敛为**属性**，不直接碰 `appBridge`（与
  ADR-072/073/074 惯例一致）：可写属性 `sharedFontSize` 与
  `readerFontPath`（调用方绑定 `appBridge ? appBridge.readerFontPath
  : ""`）；只读派生属性 `fontFamily`（原 `fontMetricsText.font.family`
  的等价物）与 `lineHeight`（原 `fontMetricsText.height` 的等价物，
  即当前字号下的 FontMetrics 行高）。
- 调用方改动只做机械替换，不改语义：缩放钳制仍在 TypingPage
  的 TypingShortcuts 信号接线处（上限 72 / 下限 8 / 步进 2）；
  UpperPane / LowerPane 的字号、字体族、行高绑定一律改经
  `typingFontConfig`（含 UpperPane 首选高度原先无 `> 0` 守卫的
  `lineHeight * 4`，逐字保留）。
- `TypingPage` 行数 613 → 约 585 行；页内不再残留 FontLoader /
  FontMetrics / 字体 id 与字体文件名。

## 不做

- 本轮不动 UpperPane / LowerPane / ScoreArea 等已有组件，也不
  动 TypingPage 的载文 Connections、分片派生函数与
  onActiveChanged 焦点恢复。
- 不把缩放状态收进 TypingShortcuts：字体配置仍属本组件，
  快捷键组件只发缩放方向信号，钳制逻辑留在调用方（ADR-074
  惯例不变）。

## 验证

- `ui_probe` 冒烟：新组件与改动后页面均 0 错误 0 警告（见提交
  信息中的具体目标数）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 `tests/test_qml_typing_font_config.py`（6 测）：组件与
  qmldir 注册、接口属性与回退链、Windows 路径处理、组件不引
  appBridge、页面实例绑定、上下 Pane 引用全量改经组件、页内
  无字体块残留；既有 `tests/test_qml_typing_shortcuts.py` 跟随
  新结构更新断言（缩放钳制改查 `typingFontConfig.sharedFontSize`，
  组件禁引列表改查 `typingFontConfig`），意图不变。
- ruff：本地 ruff 0.17.2 全仓扫描 379 项，与 HEAD 基线持平，无新增
  （既有告警含兄弟测试同款的 re.M/re.S 别名规则等，本轮不顺带重构
  全仓风格）；改动 Python 文件 format check 通过，新 QML 文件
  qmlformat 干净。
- 全量 pytest 与 `fail_after.txt` 基线逐项比对（见提交信息）。

## 后续

- 跟打页字体配置组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页重做中的更大单元（如载文 Connections 收敛或分发
  瘦身），不再以字体配置为单位开新批次。
