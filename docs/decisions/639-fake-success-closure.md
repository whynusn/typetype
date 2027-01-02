# ADR-639: 假成功收口——剪贴板复制回 bool 并读回验证、薄弱字无服务回失败

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：桥接三路复制槽回 bool（`copyToClipboard` / `copyScoreMessage` / `copyAggregateScore`）+ QML 七处复制调用点门控成功反馈；字符统计适配器薄弱字两路无服务回失败信号
> 前置：设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）；ADR-629 已知局限点名薄弱字无服务假空、ADR-632–638「失败必有信号、成功不得冒充」口径

## 背景

ADR-629–638 把失败信号逐路接进错误行、错误文案统一治理，但复扫「成功反馈」一侧仍有两簇假成功：

1. **剪贴板复制无条件报成功**：`_copy_text_to_clipboard` 空文/无 GUI 应用/无剪贴板时静默 no-op，`setText` 后也不验证是否落地（Wayland 焦点不在本窗口时写入可能不生效，用户粘贴到旧内容）；QML 六处调用点（成绩复制、发文格式、历史行、文本信息卡、个人中心右键、薄弱字材料）调用后无条件 toast「已复制」或切「已复制」按钮文案。载文中心状态文案复制则连失败反馈都没有。
2. **薄弱字无服务假空**：`loadWeakChars` 无服务时同步发空列表，页面显示「暂无薄弱字记录」空态冒充无记录；`generateWeakPractice` 无服务时发空材料冒充生成成功。字符统计适配器其余无服务路径早已发失败信号（「字符统计服务不可用，无法…」），只剩这两路是 ADR-629 当时保留的既有降级口径，其已知局限写明「若将来认为无服务应报错，适配器两路一起改」——本轮即该改动。

## 决定

**成功反馈只认真落地：复制回 bool 并读回验证，无服务回失败信号。**

1. **桥接复制口径**（`presentation/bridge.py`）：`_copy_text_to_clipboard` 回 bool——空文、无应用、无剪贴板回 False，`setText` 后读回 `clipboard.text()` 与原文一致才回 True（失败记日志供诊断）；三路复制槽改 `@Slot(..., result=bool)` 透传结果，聚合成绩无数据/空文回 False。载文自动回写发文格式的内部调用不改行为（失败只记日志，不打扰载文流程）。
2. **QML 七处门控**：成绩/发文格式复制失败改 Info 通知「…复制失败」；历史行/文本信息卡/个人中心右键失败改 Warning toast「复制失败」；薄弱字材料 `materialCopied` 只认返回值，失败保持「复制材料」可重试；载文中心状态文案复制成功保持静默（既有口径，不新增常驻文案，R2），失败补 Warning toast。目标测试锚点锁死全仓 QML 不得再有丢弃返回值的显式复制调用。
3. **薄弱字两路无服务回失败**（`char_stats_adapter.py`）：`loadWeakChars` 发 `weakestCharsLoadFailed`（页面进红色错误行、空态不亮，ADR-629 三态承接现成），`generateWeakPractice` 发 `weakPracticeFailed`（生成器错误行承接现成）；文案与适配器其余无服务路径同款。不改信号与布局（R4 三遍合并：第一遍即上表复扫，第二遍反馈本身变真，第三遍重试入口都是现成控件）。

## 测试

新文件 `tests/test_fake_success_closure.py`（6 则）：空文不碰剪贴板回 False、读回一致才成功/读回旧内容回 False、无应用/无剪贴板回 False、成绩与聚合两路透传结果（含无数据/空文）、薄弱字两路无服务只发失败不发空成功、QML 七处门控锚点 + 全仓无丢弃返回值复制调用。既有 pin 同步 3 处：`test_adr546` 无服务空列表改失败、`test_qml_weak_practice_generator` 已复制置真改认返回值、`test_qml_typing_ended_handler` 成绩复制动作改门控形。

## 截图对照（R5）

脚本 `~/workspace/goals/typetype-ott/hidden_files/screenshots/adr639/capture_adr639.py`，新鲜沙箱 HOME，不走网络（打开薄弱字页后把字符统计服务置空并触发加载）。before 用改前 HEAD `37396bc`（独立 worktree）、after 用当前检出，同名 1 组：

- `weak-chars-no-service-1280.png`：before 页面居中空态「暂无薄弱字记录」，与真无记录同貌；after 只剩红色错误行「字符统计服务不可用，无法加载薄弱字」，空态不亮。

目视复核通过；两版 QML 消息均为 0 条。剪贴板失败 toast 离屏无法真实触发（offscreen 剪贴板恒落地），由目标测试的读回不一致替身锁定。

## 决定

1. **假成功口径落地**：显式复制动作必须回结果、成功反馈必须门控；新写复制调用点不得丢弃返回值（目标测试全仓锚点锁死）。
2. **无服务必回失败**至此覆盖字符统计适配器全部入口，ADR-629 已知局限收口。
3. **文档同步**：ARCHITECTURE.md 未逐槽列复制返回值口径（既有口径），不同步。
4. **CHANGELOG**：Unreleased Fixed 追加一行。

## 验证

- 目标测试 `tests/test_fake_success_closure.py`：**6 passed**；相关既有测试（adr546 / weak_practice_generator / typing_ended_handler / typing_notifier_share / shortcuts / text_load_coordinator）pin 同步后全过；`ruff check`/`ruff format`（改动 Python 文件）通过。
- 全量（`--source=src`，`hidden_files/coverage_adr639_full_run.log`）：**11248 passed / 3 failed**——3 则均为旧 pin（右键复制无条件成功文案、载文页行数预算、薄弱字练习无服务空材料），已同步新口径（行数预算 661→665，ADR-435 同款）并单跑全过；有效全量 **11251 passed / 0 failed**（上轮 11245，+6 为本轮新增）；与空基线比对新增失败 0。src/ 19961 句 100%（0 缺失、0 未走完弧）。
- hub / texts 本轮未动。
- 本阶段有界面变化（薄弱字无服务错误行、复制失败通知），截图对照见上。

## 已知局限

- 读回验证只能证明写入当刻剪贴板内容一致；Wayland 下本窗口失焦后剪贴板所有权转移、内容被清空的情形读回抓不到，用户粘贴为空时仍无反馈——需剪贴板所有权监听，另立项。
- 载文自动回写发文格式失败只记日志不通知：载文成功本身已有明确反馈，为自动副作用加 toast 会打扰正常载文；若用户反馈粘贴不到发文格式，再评估。
- 桥接仍有无 QML 承接的死信号（`aiTextGenerated` 从不发射、`localTextContents*` 无调用方、`zitiSchemeImported`/`readerFontUrlChanged` 无承接），属 API 面清理，另立项。
