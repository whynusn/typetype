# ADR-076: Phase 4 通知与发文格式组件化——跟打页通知辅助与发文组装抽成 TypingNotifier / TypingShareFormatter（Phase 4-part5）

<!-- 状态: accepted | 决策日期: 2026-10-29 | 最后验证: 2026-10-29 -->

## 背景

Phase 4-part1 至 part4（ADR-072/073/074/075）抽出状态条、快捷键与
字体配置后，`TypingPage.qml` 仍混写着两个内聚完整的辅助子系统：
一是通知辅助 `_notifyError` / `_notifySuccess`（载文 Connections 的
4 处错误通知、成绩复制与发文复制的 2 处成功通知共 6 个调用点共用），
二是 ToolLine `onRequestSendText` 内约 45 行的发文格式组装逻辑
（标题去重、段号三路判定、段/字数元信息、首行与段尾格式）。两者
都不属于页面布局编排，适合按同一模式整体抽出：本轮后页面不再残留
`_notify*` 定义、发文组装中间变量与 `Severity` / `appNotificationManager`
的直接引用，只剩两个组件实例与转发调用。

## 决策

- 新增 `src/qml/typing/TypingNotifier.qml`（qmldir 注册），原两个
  页面级通知函数整体迁入，行为逐字保留：
  - `notifyError(title, message)`：`Severity.Error`、duration -1、
    `{ showCopy: true }` 不变。
  - `notifySuccess(message, duration)`：标题为空、`Severity.Success`、
    时长由调用方传入不变。
  - 抽取同时是 AGENTS.md 陷阱的正面落地：Connections 不是 Item，
    不能在信号处理器里直接写 `Window.window`；组件自身是 Item，
    函数体在其作用域内解析 `Window.window`，页面 Connections 只调
    组件函数，不再在 Connections 作用域内碰 `Window.window`。
- 新增 `src/qml/typing/TypingShareFormatter.qml`（qmldir 注册），原
  `onRequestSendText` 的组装逻辑整体迁入纯函数
  `buildSendText(title, text, sliceMode, isWenlaiActive, sliceIndex,
  totalSliceCount, wenlaiSegmentLabel, textId)`，行为逐字保留：
  - 标题空时回退“未命名文本”；分片/晴发文模式下去掉标题末尾
    ` X/Y`（含“（乱序）”）后缀；段号三路判定（分片→sliceIndex、
    晴发文→wenlaiSegmentLabel 解析、有 textId→用它，否则 1）；
    元信息 `[段 X/Y N字]` / `[段 X N字]`、首行与
    `-----第X段-TypeType` 段尾格式不变；组装格式仍参考 TypeSunny
    的 sender_content。
- 组件接口收敛为**参数与函数**，不直接碰 `appBridge` / `upperPane` /
  `toolLine`（与 ADR-072/073/074/075 惯例一致）：通知的标题/消息/
  时长、发文的全部输入一律由调用方以参数传入；复制到剪贴板与
  成功通知仍在页面 `onRequestSendText` 内完成（调用方职责不变）。
- 调用方改动只做机械替换，不改语义：载文 Connections 的 4 处错误
  通知与 2 处成功通知改调 `typingNotifier`；`onRequestSendText`
  缩为守卫 + `typingShareFormatter.buildSendText(...)` 传参 +
  `copyToClipboard` + 成功通知。
- `TypingPage` 行数 585 → 553 行；页内不再残留 `_notify*` 定义、
  `metaParts` / 段尾格式字符串与 `Severity` / `appNotificationManager`
  的直接引用。

## 不做

- 本轮不动载文 Connections 的信号处理本身（`applyLoadedText`、
  `loadErrorMessage` 赋值、`handleTextLoadFailed` 调用仍在页面），
  也不动分片结果处理 `onTypingEnded` 与 `onActiveChanged` 焦点恢复。
- 不把通知管理器收进全局单例：通知仍经 `Window.window` 解析，
  与 HistoryArea / TextInfoCard 等组件的既有用法一致。

## 验证

- `ui_probe` 冒烟：43 个目标，加载失败 0、绑定环 0、警告 0
  （改动后 TypingPage 实例化新组件，冒烟覆盖页面加载）。
- `tools/ui_probe/lint.py` 全树扫描：退出 0，无违规。
- 新增 `tests/test_qml_typing_notifier_share.py`（7 测）：组件与
  qmldir 注册、通知接口与逐字行为、发文函数签名与全部分支
  （标题回退/后缀去重/段号三路/元信息/首行段尾）、组件不引
  appBridge、页面实例与 6 处通知调用点全量改经组件、发文调用
  传参齐全、页内无通知/组装块残留；连同既有 typing 组件测试
  共 25 测通过。
- ruff：新增测试文件 check 与 format check 均通过；全仓扫描
  4 个错误均为既有 E402（mini-client 示例与 integration 薄转发
  文件，本轮未动），新增/改动文件无告警；全仓 format check
  332 文件通过；新 QML 文件 qmlformat 干净。
- 全量 pytest：1617 通过、4 跳过、26 失败、3 错误；失败集按
  测试名与 `fail_after.txt` 基线逐项比对——无新增失败，全部
  26 个失败与 3 个错误均在基线内（update_checker 等失败同源于
  环境代理 InvalidURL，属既有环境性失败），另有 5 个基线项
  本轮未复现（属既有波动）。

## 后续

- 跟打页通知与发文格式组件化至此收尾；下一 Phase 4 批次按同一模式
  处理跟打页重做中的更大单元（如载文 Connections 收敛或分片结果
  处理抽取），不再以通知/发文格式为单位开新批次。
