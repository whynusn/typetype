# ADR-646: Python 死面收口——私有死函数/假参数/写-only 属性删除、盘点锁死

<!-- 状态: accepted | 决策日期: 2026-12-09 | 最后验证: 2026-12-09 -->

> 日期：2026-12-09 ｜ 状态：已接受 ｜ 范围：src/tools/scripts 全仓 Python 私有函数、模块常量、类、私有属性四面盘点与死面删除
> 前置：ADR-640–644 锁死桥接/适配器/模型/worker/监听五面，ADR-645 补齐 QML 四面；Python 私有面（下划线函数/属性）此前无盘点，本轮补齐

## 背景

全仓盘点 Python 四面（私有函数/方法、UPPER 模块常量、顶层类、私有属性赋值-读取），逐个核生产调用方/读取方（测试引用不算活）。发现四类死面：

1. **6 个只有测试在调的私有函数**：`Bridge._load_random_slice`（与 `loadRandomSlice` 槽内联逻辑逐行重复的无守卫副本）、`Bridge._compute_resume_slice`（恢复片算法，生产恢复走保存的 `current_slice`，从未调用；且无 `@staticmethod`/无 self，只能经类调用）、`Bridge._reload_current_slice`（一行转发，无调用方）、`char_stats_service._cjk_run_segments` 与其唯一依赖 `_is_cjk`（慢字分组早已改走 phrase_positions）、`RegistryAdapter._set_refreshing_authority`（自述「兼容旧调用」的 shim，旧调用已不存在，新代码走 `_begin/_end_refreshing_authority`）。
2. **1 个假参数 + 1 份重复常量**：`ScriptSandbox(allowed_modules=...)` 存入 `self._allowed` 后从不读取——传更窄的白名单不会收紧任何东西，沙箱白名单的单一事实源是 runner 子进程的 `ALLOWED_MODULES`；连带 `ott_script_client.ALLOWED_MODULES` 是与 runner 逐项相同的重复定义（且与 ott_sdk.script_safety 的版本已漂移：后者多 `BeautifulSoup`/`http`）。安全相关参数假生效比没有更危险，删除参数与重复常量，白名单只剩 runner + sdk 两处真源。
3. **2 个写-only 私有属性**：`_FeistelPermutation._domain`（算完从不读，encode 走 `_range`/`_half_mask`）、`Bridge._pending_restore_key`（四处赋值、生产零读取，恢复状态由 `_pending_restored_progress` 承接）。
4. **2 个无人引用的 SDK 取值集常量**：`TRUST_VERDICTS`、`SIGNATURE_STATUSES` 全仓只有定义。它们是协议取值集文档，不删——改接真校验：`TrustDecision.__post_init__` 校验 verdict ∈ TRUST_VERDICTS、next_state ∈ TRUST_STATES；`RegistryIndex.__post_init__` 校验 signature_status ∈ SIGNATURE_STATUSES（非法抛 RegistryError，与注册表严格解析口径一致）。

保留例外（登记理由）：`NoopCharStatsRepository` 文件头已标注 test-only 占位；`WaylandClipboardReader` 是未装配的 Wayland 剪贴板读取实现（生产剪贴板走 Qt 直读），装配与否是独立产品决策、列下一轮候选，本轮不删不装。写-only 属性例外 4 个：`_active_worker` 保活 worker 防 GC、`_sandbox_gate` 挂实例供内省、`_seeded`/`_text_session_usecase` 经 getattr 字符串形读取。

R3 三重收益：UX 不变（删的都是生产无调用方/从不生效的面，可见行为一字未动；SDK 校验只拒绝此前不可能出现的非法值）、DX 提升（假参数消失，后来者不再误以为传参能收紧沙箱；重复白名单消失）、AX 提升（四面盘点断言锁死，agent 新增私有死面即报红，例外名单过期也报红）。

## 决定

**删除上述死面、SDK 常量接真校验；Python 四面盘点断言锁死。**

1. **删除**：6 个私有函数、ScriptSandbox 的 `allowed_modules` 参数与 `ott_script_client.ALLOWED_MODULES` 重复常量、2 个写-only 属性。直接测死函数的测试同步删除（`test_slice_progress_redesign.py` 整文件、slow_entries 3 则、adr583 的 f5/h1–h3/p1、adr572 的 shim 测试、bridge_injection 等对 `_pending_restore_key` 的赋值/断言行）；测活路径的同名测试（coordinator 的 load_random_slice 等）不动。
2. **接线**：`TrustDecision` / `RegistryIndex` 的 `__post_init__` 取值集校验（见背景 4）。
3. **盘点断言锁死**（新测试 6 则）：每个私有函数必须有生产引用；每个 UPPER 模块常量必须有生产读取方；每个顶层类必须生产装配或登记未装配例外（例外须仍存在且仍未装配）；私有属性不得写-only（4 个例外登记且须仍在）；本轮死名在原文件绝迹；SDK 取值集校验三路抛错。
4. **文档同步**：CHANGELOG Unreleased 追加 Removed 一行；ADR 索引由 `scripts/regen_adr_index.py` 重生。ARCHITECTURE.md 与 reference 未逐项列这些面，不同步。

不删的边界：公开函数/类是程序化 API 面（如 container 的 create_*、app_paths 的 *_path），生产引用为 0 不等于死面，不在本轮口径；枚举成员（SessionPhase.CLOSED、TextKind 五个未用成员）是协议取值集，经 `TextKind(kind)` 字符串构造可达，不删。

## 测试

新文件 `tests/test_dead_python_surface_closure.py`（6 则）。目标测试（新盘点 + slow_entries + adr572 + adr583 + bridge_injection + ott_sdk_trust + ott_sdk_registry）152 passed。

## 截图

本阶段无界面变化（删的都是生产无调用方的私有面与假参数，布局与文案一字未动），不附截图。

## 验证

- 目标测试：**152 passed**。
- 全量与空基线比对结果见提交信息（新增失败 0 才提交）。
- hub / texts 本轮未动。

## 已知局限

- 盘点断言按名字计数：同名私有函数跨文件互相掩盖（一处活、一处死时报不出），字符串/注释会误判为有引用，动态拼名抓不到——本轮 6 个死函数均经人工逐处核实无此情形（与 ADR-640–645 同款局限）。
- 写-only 判定是「属性 token 总数 − 赋值数 ≤ 0」的近似：`+=` 等增广赋值同时是读与写，计数口径下可能误判；本轮例外与删除项均经人工核实。
- `WaylandClipboardReader` 未装配是本轮盘点发现的真问题：Wayland 下 Qt 剪贴板失焦读取可能拿不到文本，reader 的 wl-paste 路径从未进生产。装配需核 container 剪贴板注入点与 ScoreGateway/TypingAdapter 的 text() 契约，列下一轮候选。
