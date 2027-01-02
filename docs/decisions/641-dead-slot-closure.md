# ADR-641: 死槽收口——无调用方桥接槽删除、槽盘点断言锁死

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：桥接 14 个无 QML/JS 调用方、无桥接内部 `self.` 分派、无 Python 调用方的 Slot
> 前置：ADR-640 已知局限点名「桥接槽的死 API 面未清理，须逐槽核内部调用方，另立项」——本轮即该清理

## 背景

全仓盘点桥接 190 个 Slot 的调用方（QML/JS 引用、桥接内部 `self.<槽>(` 分派、Python 源码引用）：42 个无 QML 直调。其中 21 个有内部，分派（导出/导入 `*To`/`*From` 程序化变体等）、7 个是带无适配器失败守卫或统一入口语义的程序化 API（练单器四槽、`startFileTextSession`、`getRegistryIndex`、`refreshRepo`），余下 14 个三方皆无——没人能调到，却要为它维护转发、失败路由与测试 pin：

1. `getScoreMessage` / `getScorePlainText`：成绩复制走 `copyScoreMessage`（内部 `_build_current_score_plain_text`），两槽无人调。
2. `isLastSlice` / `shouldRetype` / `getLastSliceStats`：片导航与重打走 `loadNextSlice` / `handleSliceRetype`，状态查询无人调。
3. `buildAggregateScore` / `copyAggregateScore`：聚合成绩无界面承接（快捷键测试甚至断言 QML 不得调用它）。
4. `getTextSliceProgress` / `saveTextSliceProgress`：进度恢复走 `prepare/applySliceProgressRestore`，直查/直写槽无人调。
5. `setRegistryPrimaryUrl` / `setRegistryMirrorUrl` / `setRegistryUrls`：ADR-013 兼容占位，槽内注释明写「清理 QML 引用后删除」，引用早已清完。
6. `refreshFederatedRepo`：组头刷新走源级 `refreshFederatedSource`，repo 级槽无人调。
7. `loadTypingHistory`：历史刷新由 `typingHistoryChanged` 信号驱动，槽只是手动再发两信号，无人调。

死槽的危害与 ADR-640 死信号同款：不在运行时，在读代码的人——误以为有入口承接、为它维护无适配器守卫与覆盖 pin、新增失败路径时逐个判断它算不算承接。R3 三重收益：UX 不变（无可见行为变化）、DX 提升（API 面只剩真调用方）、AX 提升（盘点断言锁死，agent 不再误判调用关系）。

## 决定

**桥接槽只留有调用方的：14 个死槽删除，盘点断言锁死。**

1. **桥接**（`presentation/bridge.py`）：删 14 个 Slot 定义与槽体（-91 行）。下游适配器/配置/用例方法（`update_registry_url`、进度用例 `get/save_progress`、适配器聚合与刷新方法等）保留——它们是有独立测试的单元，不因桥接入口删除而连带删除。
2. **盘点断言锁死**：新测试全仓盘点桥接 Slot——每个必须有 QML/JS 引用、桥接内部 `self.` 分派，或登记在程序化 API 白名单（7 槽，注明守卫语义），否则红；白名单不许留已删槽名。
3. **文档同步**：`docs/reference/bridge-slots.md` 删死槽 9 行（其余 5 槽本就未登记）；`docs/reference/qml-pages.md` 三行删死槽引用；CHANGELOG Unreleased 追加 Removed 一行。ARCHITECTURE.md 未逐槽列此十四路，不同步。

不删的边界：7 个程序化 API 槽带 ADR-634/636 无适配器失败守卫或统一入口语义，删改须连守卫测试一起评估，不在本轮口径；盘点断言以白名单显式登记，新增无调用方槽必须先过这一关。

## 测试

新文件 `tests/test_dead_slot_closure.py`（3 则）：桥接槽全盘点无孤儿、死槽名字在桥接槽表中绝迹、程序化白名单仍全部存在。既有 pin 同步：纯转发测试随死槽删除（adr583 9 则、adr584 10 则、adr585 1 则、test_backend 兼容占位 1 则）；成绩纯文本前缀 5 则改锚 `_build_current_score_plain_text`（`copyScoreMessage` 仍用，覆盖不丢）；假成功聚合段、注册表无适配器 repo 级刷新段、快捷键聚合断言随槽删除；mock 桥槽计数 190 改 176。

## 截图

本阶段无界面变化（删的都是无调用方的槽，QML 一字未动），不附截图。

## 验证

- 目标测试（新盘点 + 死信号 + adr576/583/584/585 + 注册表无适配器 + 假成功 + 快捷键 + mock 桥）：**332 passed**（首跑 331 passed / 1 failed，为残留 `refreshRepoEntries` 断言，删后单跑通过）；`ruff check` 改动文件通过（顺带删假成功测试一处闲置 import），改动 Python 文件 `ruff format --check` 通过。
- 全量见提交信息（与空基线比对，新增失败 0）。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言只查名字引用：QML 里同名字符串/注释会误判为有调用方，动态拼名调用抓不到——本轮人工核查 42 个无 QML 直调槽的分类无此情形。
- 7 个程序化 API 槽仍无 QML 调用方，靠白名单登记；其守卫语义是否值得保留，待将来连守卫测试一起评估。
