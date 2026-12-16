# ADR-459: “布局自己会说话”新主线——I15a 字符统计同步入口走 worker（服务锁 + 桥接 bool + QML 忙标志改由信号清）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端字符统计同步全链路（`domain/services/char_stats_service.py`、`presentation/adapters/char_stats_adapter.py`、`presentation/bridge.py` 的 16 个字符统计对话框槽、`qml/settings/CharStatsSyncSection.qml` 的 15 张卡 busy 契约、81 个测试文件的同步池注入）
> 前置：ADR-437–458（R4 三遍：开源文库四页 + 两下钻弹窗、设置页 / 打字页、导入文本页 / 薄弱字页、载文中心全部收口，I15b / I18(b) / 死属性由 ADR-458 收口）；设计规则 `~/workspace/goals/typetype-ott/files/design-rules-no-labels.md`（R1–R5）。本轮收口 ADR-452/458 一路留下的最后遗留 I15a（字符统计 I/O worker 化）。

## 背景

ADR-452（I15）给字符统计同步 15 张卡加了进行中标志（按钮禁用 + 行内 20px 转圈），ADR-458（I15b）又把 25 个参数输入绑同一标志禁用，但调用本身仍是 GUI 线程同步 I/O：

- 适配器 30 个同步入口在调用内直接调服务 + 读写文件，信号也在调用内同步发出；QML 侧 `Qt.callLater` 里调完桥接即清标志——转圈只闪一帧，慢操作（大文件导出 / 导入、慢盘）期间界面冻结，用户看不到“进行中”，也点不动别的（GUI 线程被占）。
- 一旦把 I/O 移到 worker，GUI 线程的打字 `accumulate` 与 worker 线程的 `flush()` 会并发读写服务缓存（`_cache` / `_dirty` / `_session_cache` / `_session_dirty` / `_daily_pending`）：`flush()` 迭代缓存时 `accumulate` 改它会抛 `RuntimeError`、计数撕裂。移 worker 之前必须先给服务加锁。
- 对话框槽（16 个）不返回值：QML 无法区分“已派发（等信号清标志）”与“对话框取消 / 未选文件（无信号可等）”——后者若等信号，标志卡死。

## 改动清单

### 服务锁（`domain/services/char_stats_service.py`）

- 新增 `threading.RLock` `_state_lock` 与模块装饰器 `_with_state_lock`（`functools.wraps`），装饰 13 个方法：`accumulate`、`warm_chars`、`_flush_daily`、`flush`、`flush_async`、`get_all`、`import_snapshot`、`preview_restore`、`restore_snapshot`、`get_slow_chars`、`get_fastest_char_time`、`get_slow_entries`、`clear`（`get_all()` 只供测试读缓存）。
- 锁顺序固定为服务 → 仓库（仓库自有锁，永不回调服务），不构成环。目标服务测试 64 passed。

### 适配器走 worker（`presentation/adapters/char_stats_adapter.py`）

- 30 个同步入口经 `_dispatch(method_name, task, on_success, on_failed)` 交给 `QThreadPool`（早已走 worker 的 `loadWeakChars` / `generateWeakPractice` 不动，改走同一 `_start_worker`）：调用在 GUI 线程只做无服务守卫与派发，服务调用 + 文件读写全在 worker 线程；成功 / 失败信号一律经主线程发出（跨线程排队）。
- `_start_worker` / `_release_worker` 复用 RegistryAdapter 同款：`setAutoDelete(False)` + `_active_workers` 集合 + `WorkerReleaseProxy` + `retain_worker`（QThreadPool 提交后必须持有 worker 的 Python 引用直到 finished，见 AGENTS.md 已知陷阱）。`self._thread_pool` 缺省 `QThreadPool.globalInstance()`，测试可按属性赋值注入（仓库惯例，不加构造参数）。
- 失败文案原样回传：新增 `_CharStatsFailure` 信封，业务失败经 `succeeded` 通道回传、按原样发失败信号（BaseWorker 的 `failed` 通道会加 `error_prefix`，业务文案不能走它）；任务内意外异常才走 `failed`，前缀兜底“字符统计任务失败”。守卫导出返回 `("exported" | "blocked", payload)`，由 `_on_daily_detail_guarded_result` 按元组分路（初版脚本曾把成功结果写成裸 dict，已修）。
- 同名方法在飞守卫：`_inflight_methods` 集合（与弱字查询的 bool 型 `self._inflight` 不同名，初版脚本曾撞名，已改）；第二发同名调用直接发失败信号“已有相同操作进行中，请稍候”，不排队、不并发（快照导入是 max 合并、恢复是整表替换、守卫导出是查账→写盘→记账，并发同名操作会互相踩状态）；`finished` 恒发（BaseWorker `finally`），守卫不卡死。
- 类首两处“不走 Worker”的信号注释已按新模型改写。

### 桥接对话框槽返回 bool（`presentation/bridge.py`）

- 16 个打开 `QFileDialog` 的字符统计槽全部返回 bool：全部 `@Slot(...)` 重载加 `result=bool`，签名 `-> bool`，派发后 `return True`，方法末 `return False`（取消 / 未选 / 无桥接）。直接 `*To` / `*From` 槽不动。QML 侧已验证能收到 Python `@Slot(result=bool)` 的返回值。

### QML 忙标志改由信号清（`qml/settings/CharStatsSyncSection.qml`）

ADR-452 的旧契约（callLater 里调完即清）只在调用同步时成立；入口走 worker 后信号不再在调用内发出，改：

- 20 个对话框按钮：`var dispatched = appBridge ? appBridge.X(...) : false` + `if (!dispatched) root.<标志> = false`（未派发才立即清）。
- 17 个直通按钮：`if (appBridge) appBridge.X(...)` + `else root.<标志> = false`（无桥接时清标志，否则无信号可清会卡死）。
- 全部 55 个结果处理器首行即清本卡标志（成功 / 失败都清）；共用失败信号 `onCharStatsSyncFailed` 同时清快照三卡（export / import / restore 共用它）。
- 清标志总数 94 = 对话框未派发清 20 + 直通无桥接清 17 + 处理器清 57。ui_probe 的 mock 桥接返回 `undefined`（falsy）即未派发，场景 `component-char-stats-sync-busy` 仍通过，其描述已按新契约改写；`component-char-stats-sync-inputs-busy` 只断言输入禁用，不涉及清标志路径，不动。

### 测试迁移（81 个文件、283 处注入）

- 新增共享 `tests/sync_thread_pool.py`（`SyncThreadPool`：`start()` 内同步跑 `worker.run()`，仓库既有 `test_worker_signal_delivery.py` 文档串同款模式；真正的跨线程投递另由新 ADR-459 测试用真实 `QThreadPool` 覆盖）。
- 注入脚本 `hidden_files/adr459_inject_test_pools.py`：每个 `CharStatsAdapter(` 构造后插 `_thread_pool = SyncThreadPool()`，并在构造文件补 `from tests.sync_thread_pool import SyncThreadPool` 导入；覆盖 5 种形态（257 赋值单行、12 赋值多行、7 带 `# type: ignore` 注释、5 `return`、2 裸链式同行调用）；复查零遗留。注入过程修了两处脚本 bug（守卫导出元组、裸链式双倍缩进）。

## 决定

1. **服务先加锁、再移 worker，不颠倒**：worker 化之前 GUI 线程 `accumulate` 与 worker 线程 `flush()` 的竞态是真实存在的（`flush()` 迭代缓存），先锁后移，两步各自由目标测试锁死（竞态测试 4 线程 × 50 轮 `accumulate` + 1 线程 × 50 轮 `flush`，零错、计数精确）。
2. **业务失败文案走信封 + `succeeded` 通道，不走 `failed`**：BaseWorker 的 `failed` 通道恒加 `error_prefix`，业务文案一旦走它就会被加前缀、与既有测试断言的原样文案冲突；意外异常（bug）才走 `failed` 加兜底前缀。
3. **同名在飞直接拒，不排队**：三路操作（导入 max 合并、恢复整表替换、守卫导出查账→写盘→记账）都不允许多个实例并发；QML 侧 busy 标志是第一道守卫，适配器在飞守卫是第二道；拒绝文案用“请稍候”而不是静默丢弃。
4. **对话框槽返回 bool，QML 按 dispatched 分流，不另加信号**：取消 / 未选不发信号是既有契约（对话框取消本就不应产生同步事件），用返回值分流最薄；直通槽恒派发，不返回值。
5. **忙标志由结果信号清，callLater 只留两条兜底**：信号是操作完成的唯一事实源；callLater 内只在“未派发 / 无桥接”时清标志——这两种情况永无信号可等。
6. **测试注入同步池，不改测试断言**：81 个既有测试文件只加池注入与导入，不改任何断言与调用；真实跨线程行为由新增的 6 个 ADR-459 测试单独覆盖（真实 `QThreadPool` + 事件阻塞 + 信号泵）。

## 验证

- 目标测试：新 `tests/test_adr459_char_stats_worker.py` 6 则全过（真实池异步投递——调用返回时 worker 仍被事件挡住、信号未发、文件未写，worker 线程号 ≠ 主线程；同名在飞第二发立即失败“已有相同操作进行中，请稍候”，第一单完成后守卫清零；服务锁竞态零错、计数精确；桥接对话框槽确认选文件返回 True 且已派发、取消返回 False 且无信号无文件、确认未选返回 False）；静态契约测试 `tests/test_qml_no_labels_pass3_char_stats.py` 按新契约重写后全过（每卡清标志数 = 对话框 20 + 直通 else 17 + 处理器 57，合计 94；`test_no_signal_handler_clears_busy_flags` 改为处理器→标志精确映射断言）；`tests/test_qml_no_labels_pass3_leftovers.py` 不动。相关 char-stats 文件 59 passed。
- 场景：`component-char-stats-sync-busy` 14/14、`component-char-stats-sync-inputs-busy` 15/15，错误 0、警告 0、绑定环 0。
- ruff：改动的 87 个 Python 文件 `ruff check` 与 `ruff format --check` 均通过（注入初版在 2 处裸链式留了双倍缩进，已修）。
- 截图：`hidden_files/screenshots/adr459/` before/after 各 3 张（capture_adr459.py；before 用改前 HEAD `cc01bc0` worktree 跑同一脚本；服务 `build_report` 被人为拖慢 1.5s，进程内补丁、不改仓库代码）。目视复核通过：点“查看学习报告”后 400ms，改前 `reportBusy = False`（同步调用在 GUI 线程跑完才清，界面被拖住 1.5s）、转圈无；改后 `reportBusy = True`、转圈在转、按钮失能，完成后回 False、标志不卡死；静止态布局前后一致。离屏截图中文字符呈方框是离屏环境缺中文字体所致，前后两版同款，非产品问题。
- 全量测试：6418 passed / 26 failed / 3 errors（179.14s；上轮 6437 passed / 4 failed）。`compare_full_run.py` 比对基线：本轮 29 个失败 / 错误节点全在 34 节点基线内，**新增失败 0**；基线中 5 个节点本轮未复现（均为既有 ui_probe 环境性用例）。本轮曾两次在 `test_wenlai_load_preserves_active_state_for_adjacent_segments` 处段错误崩溃（exit 139）：根因是新测试文件 `_ensure_app()` 建了纯 `QCoreApplication`，全量按字母序最先跑、毒化了后继测试的单例应用——offscreen 下 `QGuiApplication.clipboard().setText()` 在 core 应用上段错误；已改建 `QGuiApplication`、最小复现验证通过，第三次全量正常跑完，并记入 AGENTS.md §8 已知陷阱。

## 已知局限与遗留

- 共用失败信号 `charStatsSyncFailed` 的提前清标志角落：快照三卡的操作在飞守卫只拦同名方法，理论上导出与导入可同时在飞；此时其一失败会清掉另一卡的标志（另一卡仍在跑，但按钮恢复可点）。QML 侧三卡共用同一失败信号是既有设计，适配器在飞守卫只拦同名；可接受——另一卡完成后自己的成功信号还会再清一次标志，状态行文案各自独立，不串文案。
- `get_all()` 返回实时 `CharStat` 对象的浅拷贝字典（只供测试读缓存），调用方不得跨线程持有它再写。
- 本轮新发现的仓库级陷阱：测试里建 `QCoreApplication` 会毒化全量进程的剪贴板——`QGuiApplication.clipboard()` 在纯 core 应用下返回非空、但 `setText()` 段错误（offscreen 平台无 core 应用剪贴板集成），而新测试文件按字母序最先跑，单例一旦建成 core 应用，后继 wenlai 剪贴板测试必崩；已在本文件改建 `QGuiApplication`，并记入 AGENTS.md §8 已知陷阱。
- I15a 至此收口：R4 第三遍审计 I1–I20 全部收口，且 ADR-452/453/455/456/457/458 的子遗留已清零；新主线“布局自己会说话”在客户端的落地范围已覆盖开源文库四页 + 两下钻弹窗 + 设置页 / 打字页 + 导入文本页 / 薄弱字页 + 载文中心。**下一轮方向待用户定。**
