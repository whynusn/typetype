# ADR-461: 快照三卡失败信号按卡拆分（收口 ADR-459 已知局限）

<!-- 状态: accepted | 决策日期: 2026-11-24 | 最后验证: 2026-11-24 -->

> 日期：2026-11-24 ｜ 状态：已接受 ｜ 范围：typetype 客户端字符统计快照三卡（导出 / 导入 / 恢复）失败信号：适配器 `char_stats_adapter.py` + 桥接 `bridge.py` + 设置页区块 `CharStatsSyncSection.qml` + 回归测试 `tests/test_adr461_snapshot_failed_isolation.py` + 5 个既有测试文件适配
> 前置：ADR-135（快照同步 QML 入口）；ADR-452（I15 每卡 busy 标志）；ADR-458（I15b 参数输入绑标志）；ADR-459（I15a 入口走 worker、标志改由信号清）+ 其已知局限“共用失败信号提前清标志角落”；ADR-460（本轮收口 ADR-457 遗留）。本轮收口 ADR-459 的该遗留；ADR-459/460 之后再无已知遗留。

## 背景

ADR-452 给字符统计同步 15 张卡各加了一个进行中标志（按钮禁用 + 行内转圈），ADR-459 把入口移出 GUI 线程后，标志改由结果信号清：成功 / 失败信号处理器首行即清本卡标志。快照三卡（导出 / 导入 / 恢复）一直共用一个失败信号 `charStatsSyncFailed`，QML 侧一个 `onCharStatsSyncFailed` 处理器一次清三卡的标志。

角落：适配器的在飞守卫只拦同名方法（`_inflight_methods` 集合），导出与导入理论上可同时在飞（服务层已有 ADR-459 的 RLock，数据面安全）。此时其一失败，共用信号会清掉另一卡的标志——另一卡仍在跑，按钮却恢复可点，用户可重复触发同一操作。ADR-459 已知局限一节写明“可接受——另一卡完成后自己的成功信号还会再清一次标志”，但这只是“最终会恢复一致”，中间窗口的按钮可点是真实的状态谎言：用户在该窗口点下按钮会撞上适配器在飞守卫、收到“已有相同操作进行中，请稍候”，是一次无意义的失败反馈。

同类问题在仓内已有既定解法：报告导出失败走专用 `charStatsReportExportFailed`（不复用 reportFailed，以免导出失败清空已展示的报告）、按日明细恢复走专用 `charStatsDailyDetailRestoreFailed`（不复用导入侧 failed，以免失败文案写到传输卡状态行）。失败信号按卡隔离是本仓的既有模式，本轮只是把它补到最后三张共用信号的卡上。

## 改动清单

### 适配器 `src/backend/presentation/adapters/char_stats_adapter.py`

- 删 `charStatsSyncFailed = Signal(str)`，新增三路专用失败信号：
  - `charStatsSyncExportFailed = Signal(str)`——导出卡；
  - `charStatsSyncImportFailed = Signal(str)`——导入卡；
  - `charStatsSyncRestoreFailed = Signal(str)`——恢复卡。
- 8 处发射点各走本卡信号：`exportSnapshot`（无服务 + `_dispatch` 的 `on_failed`）→ ExportFailed；`importSnapshot` 同款 → ImportFailed；`previewRestoreSnapshot` 与 `restoreSnapshot`（无服务 + `_dispatch`）→ RestoreFailed。
- 预览与真实恢复共用 RestoreFailed：两步同属恢复卡同一确认流程，与按日明细“导入预览 / 真实导入共用 `charStatsDailyDetailFailed`”同款；恢复卡只有一个 busy 标志（`snapshotRestoreBusy`），两步的失败都只清它，不串卡。
- 信号声明处注释写明拆分原因（ADR-459 已知局限）与预览 / 恢复共用的理由。

### 桥接 `src/backend/presentation/bridge.py`

- 删 `charStatsSyncFailed` 信号与转发，新增三路信号与三路转发（`_connect_char_stats_signals` 内各接各的）。mock bridge 由 `tools/ui_probe/mock_bridge.py` 在运行时从 bridge.py 的 API 面自动生成，新信号自动进入 mock，无需改 fixtures。

### 设置页区块 `src/qml/settings/CharStatsSyncSection.qml`

- 删 `onCharStatsSyncFailed`（一次清三卡），新增三个处理器，各首行只清本卡标志、再写同一条 `statusText`（状态行是整区块共用一行，失败文案仍写它；三卡状态行文案各自独立、不串文案的结论不变）：
  - `onCharStatsSyncExportFailed` → `root.snapshotBusy = false`；
  - `onCharStatsSyncImportFailed` → `root.snapshotImportBusy = false`；
  - `onCharStatsSyncRestoreFailed` → `root.snapshotRestoreBusy = false`。
- 区块头注释（ADR-452/459 的清标志契约说明）同步改写：失败信号按卡拆分，各清本卡标志。
- 布局、按钮、转圈、对话框流程一字未动：纯信号拆分，无可见 UI 变化（截图见验证一节）。

### 测试迁移（5 个既有文件）

- `tests/test_phase7_char_stats_sync_qml_entry.py`：`_capture` 把三路失败信号都接到同一 `failed` 表（本文件断言只关心“失败过 / 没失败过”）；桥接契约与适配器表面断言改列三路新信号；QML 契约断言改列三个处理器；文件头注释同步。
- `tests/test_phase7_delta_export_confirm.py`：`_capture` 接 ExportFailed（只测导出）。
- `tests/test_phase7_restore_qml_entry.py`：`_capture` 接 RestoreFailed（只测恢复）。
- `tests/test_phase7_closure.py`：`_capture` 三路都接 `failed` 表（无服务四入口共 4 条失败的断言不变）；接口表面断言改列三路新信号。
- `tests/test_adr459_char_stats_worker.py`：两处 `charStatsSyncFailed` 接线改接 ExportFailed（在飞守卫测试与桥接对话框取消测试，均为导出流）。
- `tests/test_qml_no_labels_pass3_char_stats.py`（静态契约，QML 侧回归锁）：
  - `HANDLER_FLAGS`：删 `onCharStatsSyncFailed → [三卡]`，新增三路处理器各 → `[本卡]`；处理器总数 55 → 57。
  - `HANDLER_CLEARS_PER_FLAG` 次数不变：snapshotBusy 2（Exported + ExportFailed）、snapshotImportBusy 2（Imported + ImportFailed）、snapshotRestoreBusy 3（Previewed + Restored + RestoreFailed）——清标志总数仍为 94。
  - `test_signal_handlers_clear_own_card_flag_first` 的“首行即清标志 + 处理器内不得清别的卡标志”断言不动：拆分后每处理器只清一卡，该断言正是本轮角落的 QML 侧锁。

### 回归测试 `tests/test_adr461_snapshot_failed_isolation.py`（新文件，4 则）

- `test_import_failure_while_export_inflight_emits_only_import_failed`：真实 `QThreadPool` + ADR-459 同款可控阻塞导出（`_blocking_export`）；导出在飞时导入读不存在的文件失败，断言只发 ImportFailed（ExportFailed / RestoreFailed 为空、exported 为空）；放行导出后断言导出成功、失败表不变、在飞守卫清零。
- `test_restore_preview_failure_while_export_inflight_emits_only_restore_failed`：同款，恢复预览在导出在飞时失败，只发 RestoreFailed。
- `test_no_service_methods_emit_only_own_card_failed`：无服务适配器（同步池）调四入口，断言导出 1 条、导入 1 条、恢复 2 条（预览 + 恢复），各带本卡文案；并断言旧 `charStatsSyncFailed` 属性已不存在。
- `test_bridge_forwards_each_failed_signal_to_own_signal_only`：最小真实 Bridge（ADR-459 同款 `_make_bridge`，同步池）：导入缺失文件 → 桥接只发 ImportFailed；导出到不存在的目录 → 只发 ExportFailed；恢复预览缺失文件 → 只发 RestoreFailed；并断言桥接上旧信号已不存在。

### 文档

- 本 ADR + ADR 索引 README（新增 461 行）。
- ARCHITECTURE.md 不动：无新文件、无目录结构与组件归属变化；信号拆分是组件内接线，由本 ADR + 静态契约测试（`HANDLER_FLAGS`）锁死（ADR-457 决定 9 同款处理）。

## 决定

1. **按卡拆信号，不加组级在飞互斥**：曾考虑把快照三操作视为一组、组内一次只许一个在飞（那样共用信号也不会提前清标志）。不采纳：导出（只读聚合 + 写盘）与导入（max 合并）在服务锁保护下数据面已安全，并发本身不是 bug，禁并发是收紧既有能力；且在飞守卫的拒绝路径本身也要走失败信号——组级互斥下被拒的第二操作仍会发失败信号，若仍共用信号，照样清掉第一卡的标志，角落没修干净。拆信号是根因修复，互斥是多余收紧。
2. **预览与真实恢复共用 RestoreFailed，不再拆**：两步同属恢复卡同一确认流程、共用同一个 busy 标志，拆成两个信号对 QML 没有任何可区分的行为（处理器都只清 `snapshotRestoreBusy`），只会多一个无用的信号名。仓内同款先例是按日明细导入预览 / 真实导入共用 `charStatsDailyDetailFailed`。
3. **旧信号直接删除，不留兼容别名**：`charStatsSyncFailed` 是内部适配器 → 桥接 → QML 的私有信号面，全仓引用点已全数改完（grep 零残留，见验证）；留一个已无生产者、仅供历史测试的别名是死代码，且 QML 若误接它会静默收不到信号。删除由新测试的 `hasattr` 断言锁死。
4. **不碰 `statusText` 的共用**：三卡失败文案仍写同一条整区块状态行——这是既有设计（成功文案也共用它），且失败瞬间只可能有一条失败文案在写，不存在两卡文案互串的窗口。本轮只修“标志提前清”的角落，不扩范围重构状态行。

## 验证

- 目标测试：新文件 4 则 + `test_qml_no_labels_pass3_char_stats.py` + Phase 7 三文件 + closure + ADR-459 文件共 56 passed；改前红：新文件在旧信号面上 4 则全错（`charStatsSyncImportFailed` 等属性不存在）、静态契约在旧 QML 上找不到三路新处理器（改后全绿）。
- 场景：`component-char-stats-sync-busy` 14/14、`component-char-stats-sync-inputs-busy` 15/15，错误 0、警告 0、绑定环 0——mock bridge 自动生成已含三路新信号，QML 新处理器加载无噪声。
- ruff：改动的 9 个 Python 文件 `ruff check` 与 `ruff format --check` 均通过（新文件初版 1 处格式由 `ruff format` 自动修过）。
- 全量测试：**6446 passed / 8 failed（387.85s；上轮 6447/3，+4 恰为本轮新增测试）**；`compare_full_run.py` 比对 `fail_after.txt` 基线：**新增失败 0**（exit 0），8 个失败节点全在 34 节点基线内；基线中 26 节点本轮未复现（既有环境敏感抖动）。8 失败的构成：builtin_default_source 3 则、ott_rule_interpreter JsonDepthGuard 2 则、ui_probe app_run 1 则（TypingPage 旧 deprecation 警告）与 scenario 2 则（同款旧警告 + 2 处既有场景抖动：open-library-subscriptions 钉扎文案定位失败、profile-stats 按月切换目标不在视口内）——无一涉及 CharStatsSyncSection 或新信号；两卡场景（component-char-stats-sync-busy / inputs-busy）在全量场景套件内同样通过。首轮全量（未留输出文件，仅 tail）同为 6446/8，两轮计数一致。
- 截图：本轮无界面变化（纯信号拆分，布局 / 按钮 / 转圈 / 对话框一字未动），无截图。
- 推送导出：已刷新到 HEAD（先验旧 HEAD 两批清单字节一致再重建），状态 prepared_not_pushed；推送本身未做——需用户在场批卡（30 分钟过期）。

## 已知局限与遗留

- 三卡并发在飞仍被允许（决定 1）：导出在飞时用户点导入，导入照常跑；两卡都转圈、各清各的标志，行为与决定一致。
- 无服务时四入口的失败文案仍是各卡自己的“服务不可用”文案，写同一条 `statusText`——后一条覆盖前一条，属既有行为（无服务时用户本就一次只会点一张卡），不修。
- 新主线“布局自己会说话”在客户端的落地范围已覆盖开源文库四页 + 两下钻弹窗 + 设置页 / 打字页 + 导入文本页 / 薄弱字页 + 载文中心；ADR-459/460 的遗留至此全部收口。**下一轮方向待用户定**（2026-11-24 09:00 方向提问已发，主聊天截至本轮尚无回复，本轮未重问）。
