# ADR-539: `typing_events.py` 剩余盲区目标测试收口（94% → 100%）

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/domain/typing_events.py` 剩余盲区目标测试收口（`tests/test_adr539_typing_events_gaps.py` 新增 11 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-538（`script_safety.py` 收口，其已知局限点名下一处缺口即本轮 `typing_events.py`）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-538 轮，`hidden_files/coverage_adr538_src.txt`）显示 `src/backend/domain/typing_events.py` 94%（362 句 / 122 分支），仅剩 15 处行缺失 + 9 条未走完弧：
- SessionReset 直接 apply（238 行）：`apply_event` 里 `isinstance(event, SessionReset)` 时抛 `TypeError` 从未走过——既有测试只走回放循环内的换新路径（`replay` 遇 SessionReset 时 `continue`），直接 apply 的拒绝语义从未验证。
- 和弦逻辑击键非正数（弧 282->284）：`LogicalKeyCounted` 里 `event.count > 0` 为假时直接返回从未走过——既有测试只用正数 count，非正数（文档注明“不由服务侧产生”，但回放路径可收到）不计入的语义从未验证。
- 未知事件类型（320 行）：`apply_event` 末尾 `raise TypeError(f"未知事件类型…")` 从未走过——既有测试的事件全是已知类型，干净拒绝的语义从未验证。
- 前缀和缺失位打断（381-389 行）：`_recompute_correct_streak` 里 `pos not in prefix` 分支从未走过——既有测试的已打位置全有前缀和条目；超打越过 total_chars 的位置无条目、按打断计的语义从未验证，正确段闭合（382-383 行）与错误段闭合（386-387 行）两条子弧均未验证。
- 纯追加循环越界截断（463 行）：`_apply_text_committed` 纯追加循环里 `pos >= state.total_chars` 时 `break` 从未走过——既有测试的提交从不越过 total_chars，超打的字不落库（但 `char_count` 仍按 `grow_length` 累加）的语义从未验证。
- 调试日志守卫（511 行）：纯追加循环里 `log_debug_enabled()` 为真时写日志从未走过——既有测试全在默认 WARNING 级别下跑，日志守卫的真分支从未验证。
- 替换循环越界截断（553 行）：`grow_length <= 0` 分支循环里 `begin_pos + i >= state.total_chars` 时 `break` 从未走过——既有替换测试从不越界。
- 删除分支假弧（弧 568->575）：`grow_length < 0` 为假（`grow_length == 0` 的替换）时跳过删除循环从未走过——既有测试只走删除（grow<0）或追加（grow>0），替换形态从未验证。
- 回放等价性判不等（629 行）：`states_equal` 里 score 字段有差异时 `return False` 从未走过——既有测试只断言相等，判不等的语义从未验证。
- 选取理由：`typing_events.py` 是 ADR-538 已知局限点名的下一处缺口，94% 近失模块；该模块是事件溯源核心（会话状态 = 事件折叠），每条未测分支都是一处状态折叠语义盲区——超打截断、缺失位打断、非正数击键、未知事件拒绝全是回放等价性的边界口径，值得逐条锁定；9 处盲区全部可在进程内无网络收口；一次收口一处，`src/` 100% 模块数 +1，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr539_typing_events_gaps.py` +11 则**，分八组：
- SessionReset 直接拒绝 ×1：
- `apply_event(state, SessionReset())` → `TypeError`（match“回放循环处理”）。
- 和弦逻辑击键非正数 ×3：
- `LogicalKeyCounted(count=0)` / `count=-3` → `key_stroke_count` 保持 0；对照 `count=2` → +2。
- 未知事件拒绝 ×1：
- `apply_event(state, object())` → `TypeError`（match“未知事件类型”）。
- 前缀和缺失位打断 ×2（直接调用 `_recompute_correct_streak` 锁定防卫语义）：
- prefix `{0: 0, 1: 0}`、char_count=3 → 正确段闭合 2 字 / 1 段，平均连对 2.0、最长连对 2；错误段 0。
- prefix `{0: 1}`、char_count=2 → 错误段闭合 1 字 / 1 段，平均连错 1.0、最长连错 1；正确段 0。
- 纯追加越界截断 ×1：
- total=2、`plain_doc="ab"` 时提交 `"abc"` grow=3 → char_updates 仅前两字，`char_count` 仍按 grow 累加为 3，`is_completed` 为 True（末字正确）。
- 替换越界截断 + 不走删除分支 ×1：
- 承上超打状态（char_count=3 > total=2）再提交 `"xy"` grow=0：begin_pos=1，第二字越界 break，updates 仅 `[(1, "b", True)]`；`grow_length == 0` 故不走删除分支，`last_commit_time_ms` 保持 1100.0；替换路径全量重算后正确段与错误段各闭合 1 字 / 1 段。
- 调试日志守卫 ×1：
- `caplog.at_level(DEBUG, logger="src.backend.utils.logger")` 下提交一字 → caplog 含 `handle_committed_text` 与 `pos=0`。
- 回放等价性判不等 ×1：
- `replay([SessionStarted, KeyCounted()])` 与 `replay([SessionStarted])` → `states_equal` 为 False；同事件重放对照为 True。
2. **生产代码一字不动**：事件折叠语义（超打截断、缺失位打断、非正数忽略、未知拒绝、等价性判定）均未改；只加测试锁定。ARCHITECTURE.md 未动——`typing_events.py` 各节的事实（事件溯源口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 539 行）。

## 验证

- 目标测试：`tests/test_adr539_typing_events_gaps.py` **11 passed**（一次写对）。
- 覆盖率：定向覆盖跑（`tests/test_typing_events.py` + 本文件共 20 则）后该模块仍 94%——定向子集不含覆盖其余分支的 phase 测试，缺失集与全量不同（见已知局限）；全量 `coverage --branch`（`hidden_files/coverage_adr539_full_run.log`，本轮全量 8163 passed）后（`hidden_files/coverage_adr539_src.txt`），该模块**100%**：362 句 / 122 分支，0 缺失、0 未走完。`src/` 整体 80%（19780 句、3458 缺失 −15、5950 分支、764 未走完 −9）。
- 变异探针（`hidden_files/probe_adr539_typing_events_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr539_typing_events_gaps.log`）：
- 变异 M1：SessionReset 直接 apply 不再抛错→1 则失败。
- 变异 M2：逻辑击键条件改 `if True`→1 则失败（count=-3 测试）。
- 变异 M3：未知事件不再抛错→1 则失败。
- 变异 M4a：缺失位不再闭合正确段→1 则失败。
- 变异 M4b：缺失位不再闭合错误段→2 则失败（错误段测试 + 替换测试的闭合断言）。
- 变异 M5：纯追加循环不再截断→2 则失败（越界读 `plain_doc[2]` 抛错：追加测试 + 替换测试共用的超打前置）。
- 变异 M6：调试日志守卫改 `if False`→1 则失败。
- 变异 M7：替换循环不再截断→1 则失败（越界读 `plain_doc[2]` 抛错）。
- 变异 M8：删除分支条件改 `if True`→1 则失败（grow=0 也重锚 `last_commit_time_ms`）。
- 变异 M9：score 差异判定改 `if False`→1 则失败。
- 10 变异全部抓获，0 预期无操作；恢复后 11 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（539 行）；编号 001–539 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr539.txt`）：**8163 passed / 0 failed**（上轮 8152/0，+11 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8163 passed，1 warning）与无覆盖跑（8163 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- 定向覆盖子集（`test_typing_events.py` + 本文件）只能证明新测试本身通过，不能证明模块 100%：该模块的其余分支由各 phase 测试覆盖，须以全量覆盖跑为准；本轮全量已证 100%。
- M4b 与 M5 各抓获 2 则而非预期的 1 则：M4b 的错误段闭合语义同时被替换测试的闭合断言锁定，M5 的超打前置同时被替换测试共用——同一语义被两组测试覆盖是好事（双重锁定），不是误报。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr539_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区，或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
