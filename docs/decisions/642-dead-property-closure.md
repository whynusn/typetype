# ADR-642: 死属性收口——无读取方桥接属性删除、属性盘点断言锁死

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：桥接 8 个无 QML/JS 读取方的 Property + 只为它们存在的 6 个 notify 信号（桥接/适配器/转发）
> 前置：ADR-640 信号盘点、ADR-641 槽盘点已锁死两面；属性面是同一假 API 面的第三面——且 6 个信号正是靠死属性的 notify 才通过 ADR-640 盘点

## 背景

全仓盘点桥接 78 个 Property 的读取方（QML/JS 引用）：8 个无人读——

1. `textLoading`：载文忙碌由各来源面板自管状态承接，桥接属性无人读。
2. `defaultTextSourceKey`：启动来源走 `startupTextSourceKey`（本地优先逻辑在适配器），默认 key 本身无人读。
3. `textSourceOptions`：来源下拉早已由载文中心 tab 取代。
4. `backspace` / `correction`：成绩区只显示速度/击键/码长/键准；退格/回改计数进成绩文本与历史行，不走桥接属性。
5. `reposLoading`：订阅列表忙碌由 `federatedEntriesLoading` 承接。
6. `refreshingFederatedRepo`：组头动画走源级 `refreshingFederatedSources` 集合，repo 级单值属性无人读（ADR-641 删 repo 级刷新槽的同款残留）。
7. `typingHistoryTotalChars`：个人中心不显示总字数，其余汇总属性都有读取方。

更关键的是连带面：`textLoadingChanged` / `textSourceOptionsChanged` / `backspaceChanged` / `correctionChanged` / `reposLoadingChanged` / `refreshingFederatedRepoChanged` 六个信号无 QML handler，只因作死属性的 notify 才通过 ADR-640 的信号盘点——发射了没人听，还要维护适配器信号、桥接转发与 typing 适配器的信号去重缓存（`_last_backspace_count` / `_last_correction_count` / `_reset_signal_cache` 整套只为这两个信号存在）。死属性的危害与 ADR-640/641 同款：不在运行时，在读代码的人。R3 三重收益：UX 不变（无可见行为变化）、DX 提升（API 面只剩真读取方）、AX 提升（盘点断言锁死，agent 不再误判承接关系）。

## 决定

**桥接属性只留有读取方的：8 个死属性删除，6 个独占 notify 信号连链删除，盘点断言锁死。**

1. **桥接**（`presentation/bridge.py`）：删 8 个 Property、6 个 Signal 定义、5 处转发 connect（typing 两路、text 一路、registry 两路）、`_on_config_updated` 的 `textSourceOptionsChanged` 发射（`defaultTextSourceKeyChanged` 保留，仍是 `startupTextSourceKey` 的 notify）。
2. **适配器**：`typing_adapter` 删两信号、全部发射点、信号去重缓存与 `_reset_signal_cache`（含 4 处调用）；`text_adapter` 删 `textLoadingChanged`，`_set_text_loading` 只维护状态；`registry_adapter` 删 `reposLoadingChanged` / `refreshingRepoChanged`，`_set_repos_loading` / `_set_refreshing_repo` 只维护状态（`_refreshing_repo` 仍被防重入与超时守卫读，状态保留）。
3. **盘点断言锁死**：新测试全仓盘点桥接 Property——每个必须有 QML/JS 引用，否则红；死属性/死信号名字在桥接与三适配器中绝迹；下游状态（`text_loading` / `repos_loading` / `refreshing_repo`）置位复位如实。
4. **文档同步**：`docs/reference/bridge-slots.md` 删死属性 5 行、死信号 3 行、对应 Properties 一行去 `reposLoading`（其余死属性本就未登记）；CHANGELOG Unreleased 追加 Removed 一行。ARCHITECTURE.md 未逐属性列此八路，不同步。

不删的边界：下游适配器状态与访问器（`text_loading`、`repos_loading`、`refreshing_repo`、`get_default_source_key`、`get_source_options`、typing 计数）保留——它们是被内部守卫或独立测试覆盖的单元，不因桥接入口删除而连带删除（ADR-641 同款口径）。

## 测试

新文件 `tests/test_dead_property_closure.py`（3 则）：桥接属性全盘点无孤儿、死属性与死信号绝迹、下游状态仍如实。既有 pin 同步：死属性纯转发测试删除（adr575 9 则、adr585 1 则）；死信号捕获改锚活信号/状态（adr565 四则合并为一则活信号测试、handleCorrection 改认 keyStroke、adr566 三则去死信号计数、adr572 改状态幂等、adr574 只剩来源 key 信号）；载文 loading 信号捕获改直接断言 `text_loading` 状态（text_adapter 两则、text_loading_closure 一则、adr552 一则）；两个 registry fake 删死信号定义；mock 桥计数 78 属性改 70、159 信号改 153；ui_probe 场景 `app_profile_stats` 的入库断言改锚活属性 `typingHistoryTotalCorrectChars`（并合并原被同名键遮蔽的 `typingHistoryCount` 断言）。

## 截图

本阶段无界面变化（删的都是无读取方的属性与无人听的信号，QML 一字未动），不附截图。

## 验证

- 目标测试（新盘点 + 死信号 + 死槽 + adr552/563/565/566/572/574/575/585 + text_adapter + text_loading_closure + ott_bridge_federation + registry_adapter + mock 桥）：**501 passed**（首跑受影响集 25 failed，均为上述 pin，同步后全过）。
- 全量首跑 11218 passed / 1 failed——失败为上述场景断言仍引用已删属性，改锚后场景单跑通过；有效全量见提交信息（与空基线比对，新增失败 0）。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言只查名字引用：QML 里同名字符串/注释会误判为有读取方，动态拼名读取抓不到——本轮人工核查 8 个无引用属性无此情形（与 ADR-640/641 同款局限）。
- 桥接 API 面三面（信号/槽/属性）至此全部有盘点断言；适配器内部信号仍只靠转发链间接覆盖，无独立盘点。
