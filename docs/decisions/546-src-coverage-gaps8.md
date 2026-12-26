# ADR-546: src/ 三处 90%+ 叶模块剩余单点盲区目标测试收口（+ 两处不可达分支定性）

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：src/ 三处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr546_src_gaps.py` 新增 34 则）+ 两处不可达分支定性 + 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-545（src/ 五处叶模块收口，其摘要点名下一处缺口即本轮三处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-545 轮，`hidden_files/coverage_adr545_src.txt`）显示 `src/` 整体 81%（19780 句、3318 缺失、5950 分支、677 未走完），其中仅余四处 90%+ 叶模块带缺失行/弧：
- `typing_history_gateway.py` 98%（718 句 / 250 分支）：`append_record` 的截断分支（32 行）、`get_count`（41 行）、`_load_normalized` 的非 list 记录回空（3490 行）、`_parse_record_datetime` 的非 str/空串回 None（4250 行）与 fromisoformat 失败回退 date_key（4254-4262 行）、小时/周/月三路趋势里日期非法跳过（1173->1171、1998->1996、2825->2823 弧）与零字场跳过正确率收集（1264->1270、2089->2095、2916->2922 弧）未走过——既有测试只覆盖四粒度趋势聚合主路径与 `_extract_date_key` 正常分支，截断、计数、非 list 回空、日期解析回退、非法日期跳过、零字场跳过六类语义从未验证。
- `char_stats_adapter.py` 90%（735 句 / 132 分支）：`_normalized_weights` 的空权重回 None（348-349 行）与不可转值跳过（352-355 行）、`_on_weak_chars_failed` 的匹配记日志（376-377 行）与 rerun 分发（378-380 行）、`_dispatch_weak_chars_query` 的无服务/无待发回空（383-384 行）、在飞置 rerun 标志（385-387 行）、签名不符回空（391-392 行）与整 worker 路（394-407 行）、`generateWeakPractice` 的 worker 路（441-453 行）、`loadWeakChars` 的无服务发空列表（462-464 行）与去抖返回（468-469 行）、`restoreSnapshot` 的恢复校验失败（629-630 行）、`buildDailyTrend`/`exportDailyTrend` 的服务抛错（775-776、872-873 行）、`exportDailyDetail`（Guarded）的服务抛错（1008-1009、1067-1068 行）与账本损坏（1090-1091 行）、`previewDailyDetailImport`/`importDailyDetail` 的无服务（1345-1348、1383-1384 行）、`previewDailyDetailRestore` 的读文件失败（1427-1428 行）与预览校验失败（1431-1432 行）、`exportDailyCharHistory` 的轨迹损坏（2018-2019 行）未走过——既有测试只覆盖弱字查询/快照/趋势/明细主路径与成功信号，权重归一、失败重跑、去抖、守卫分发、服务抛错转失败信号五类语义从未验证。
- `ai_text_worker.py` 89%（27 句）：`run()` 的任务抛错分支（45-47 行）未走过——既有测试只覆盖成功路径与 chunk 回调，失败信号语义从未验证。
- `ott_sdk/pinning.py` 98%（60 句）：仅余 `pinned_manifest_url` 的二次 `urlparse` 抛错分支（106-107 行）；`text_load_coordinator.py` 99%（413 句 / 122 分支）：仅余 436 行与一条弧。两处经判定不可达，见“已知局限”，不写假测试。
- 选取理由：三处均为 90%+ 近失叶模块，每处缺口都是截断/回空/跳过/守卫/重跑/去抖/抛错转信号语义盲区，全部可在进程内无网络收口；一次收口三处，符合 ADR-532 的做法。`ai_text_worker.py` 为 89%（低于 90% 门槛半格），但只差 3 行且与 ADR-545 的 `ai_text_adapter.py` 同属 AI 文本链路，顺带收口。

## 决定

1. **新测试 `tests/test_adr546_src_gaps.py` +34 则**，分三组：
- 历史网关 ×10：
- `append_record` 超 max_records 时截断到 2 条、新在前（32 行）。
- `get_count` 返回记录条数（41 行）。
- `_load_normalized`：store 返回非 list 的 records 时视为空库（3490 行）。
- `_parse_record_datetime`：None/空串/非 str → None（4250 行）。
- `_parse_record_datetime`：`"2026-07-06 garbage"` 回退 date_key 得 `datetime(2026, 7, 6, 0, 0)`、ISO 串正常解析（4254-4259 行）。
- `_parse_record_datetime`：`"2026-13-40 garbage"`（非法 date_key）与 `"short"`（无 date_key）→ None（4260-4262 行）。
- 小时趋势：日期非法记录整条跳过、零字场计场次但不进正确率均值（1173->1171、1264->1270 弧；10 时桶 sessions 2 / chars 20 / avgAccuracy 100.0，11 时桶 sessions 1 / chars 10 / avgAccuracy 50.0，全天 sessions 合计 3）。
- 周趋势：同款跳过（1998->1996、2089->2095 弧；2026-W28 桶 sessions 3 / chars 30 / avgAccuracy 75.0）。
- 月趋势：同款跳过（2825->2823、2916->2922 弧；2026-07 桶 sessions 3 / chars 30 / avgAccuracy 75.0）。
- 字符统计适配器 ×23：
- `_normalized_weights`：None/空 dict → None；按键排序、值转 float；不可转值跳过、其余保留（348-356 行）。
- `_on_weak_chars_failed`：签名匹配时清 inflight、清 rerun 标志并重分发；签名过期时仍重分发；无 rerun 标志时不重分发（375-380 行与 378->exit 弧；匹配分支的 `log_info` 仅记日志、无可观测行为，见“已知局限”）。
- `_dispatch_weak_chars_query`：无服务或无待发参数时回空、在飞时置 rerun 标志不启动 worker、签名不符时回空不启动 worker（383-392 行）。
- `_dispatch_weak_chars_query`：整 worker 路——假服务返回一字，同步池内跑完、`weakestCharsLoaded` 发出该字、inflight 复位（394-407 行）。
- `generateWeakPractice`：worker 路——假服务返回空字表，同步池内跑完、`weakPracticeGenerated` 发出空练习（text ""、totalChars 0）（441-453 行）。
- `loadWeakChars`：无服务发空列表；去抖定时器未激活时置 pending 参数并启动定时器；同签名且定时器激活时直接返回、不重分发（462-473 行）。
- `restoreSnapshot`：`restore_snapshot` 抛 ValueError 时发 `charStatsSyncRestoreFailed`“快照校验失败”（629-630 行）。
- `buildDailyTrend`：`daily_totals` 抛 ValueError 时发 failed“按日趋势参数非法”（775-776 行）。
- `exportDailyTrend`：`daily_totals` 抛 TypeError 时发 exportFailed“按日趋势参数非法”（872-873 行）。
- `exportDailyDetail`：`export_daily_detail` 抛 TypeError 时发 exportFailed“按日明细参数非法”（1008-1009 行）。
- `exportDailyDetailGuarded`：`export_daily_detail` 抛 ValueError 时发 guardedExportFailed“按日明细参数非法”（1067-1068 行）。
- `exportDailyDetailGuarded`：账本行缺字段（KeyError）时发 guardedExportFailed“按日明细账本损坏”（1090-1091 行）。
- `previewDailyDetailImport`：无服务发 failed“字符统计服务不可用，无法预览按日明细导入”（1345-1348 行）。
- `importDailyDetail`：无服务发 failed“字符统计服务不可用，无法导入按日明细”（1383-1384 行）。
- `previewDailyDetailRestore`：文件不存在时发 failed“无法读取按日明细文件”（1427-1428 行）。
- `previewDailyDetailRestore`：`preview_daily_restore` 抛 ValueError 时发 failed“按日明细校验失败”（1431-1432 行）。
- `exportDailyCharHistory`：服务返回缺 `totals` 键的轨迹时发 exportFailed“单字轨迹损坏”（2018-2019 行）。
- AI 文本 Worker ×1：
- `run()`：任务抛 RuntimeError 时发 `failed`（"AI 生成文本失败：boom"）且 `finished` 恒发（45-47 行）。
2. **不可达定性（不改生产代码）**：
- `pinning.py` 106-107 行：`pinned_manifest_url` 里 `_raw_parts` 成功后的二次 `urlparse` 抛错分支——同一字符串两次解析行为恒同，`_raw_parts` 内抛错时已在 103-104 行返回 None，二次解析不可能抛错；该分支是纵深防御，不删。
- `text_load_coordinator.py` 436 行与剩余一条弧：ADR-545 已定性不可达（`load_random_slice` 二次空集返回），本轮定向覆盖复核仍只余 152 行（他处口径）与 436 行，不删。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr546_src_gaps.py` **34 passed**（首轮 33 passed 一次全过；定向覆盖发现 `char_stats_adapter.py` 余 378->exit 一弧，补 1 则后复核 34 passed；`ruff check` / `ruff format --check` 过，首轮 1 处未用导入已删）。
- 覆盖率：定向覆盖跑（198 则：新测试 33 则 + 五模块既有测试文件 165 则）后三模块的目标行/弧全部命中（`typing_history_gateway.py` 缺失清单里不再出现本轮目标行/弧；`ai_text_worker.py` 余 38 行 `_on_chunk`、他处口径由全量其他测试文件覆盖）；全量 `coverage --branch`（`hidden_files/coverage_adr546_full_run.log`，8330 passed / 3 failed——3 处均为 ADR 索引漂移测试，见下）后三模块两处 100%、一处 99%：typing_history_gateway.py 718 句 / 250 分支、ai_text_worker.py 27 句 / 0 分支全部 100%，char_stats_adapter.py 735 句 / 132 分支 99%（仅余 378->exit 一弧，见“已知局限”；补第 34 则后定向复核该弧已消除——`hidden_files/coverage_adr546_directional2.log` 的缺失清单不再含 378->exit）；pinning.py 98%（仅余 106-107 行，见“已知局限”）、text_load_coordinator.py 99%（仅余 436 行，见“已知局限”）；`src/` 整体 81%（19780 句、3237 缺失、5950 分支、665 未走完，见 `hidden_files/coverage_adr546_src.txt`）。与 ADR-545 轮相比行缺失 −81（3318→3237）、未走完弧 −12（677→665）；本轮缺口清单的目标行/弧除 106-107 与 436 两处不可达外已全部消除。
- 变异探针（`hidden_files/probe_adr546_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr546_src_gaps.log`）：
- 变异 M1：`append_record` 截断判改 `if False`→1 则失败。
- 变异 M2：`get_count` 返回改恒 0→1 则失败。
- 变异 M3：`_load_normalized` 非 list 判改 `if False`→1 则失败。
- 变异 M4：小时趋势 `if dt` 改 `if True`→1 则失败（AttributeError）。
- 变异 M5：小时趋势 `if chars > 0` 改 `if True`→1 则失败（ZeroDivisionError）。
- 变异 M6：`_parse_record_datetime` 非 str 判改 `if False`→1 则失败。
- 变异 M7：`_parse_record_datetime` 回退返回改恒 None→1 则失败。
- 变异 M8：月趋势 `if chars > 0` 改 `if True`→1 则失败（ZeroDivisionError）。
- 变异 M9：周趋势 `if dt` 改 `if True`→1 则失败（AttributeError）。
- 变异 M10：`_normalized_weights` 空权重判改 `if False`→5 则失败（同一守卫被多测试共享）。
- 变异 M11：`_normalized_weights` 值转 float 改 str→1 则失败。
- 变异 M12：`_on_weak_chars_failed` 匹配判改 `if False`→**预期无操作**（34 全过）：该分支唯一作用是记一条日志（见“已知局限”）。
- 变异 M13：`_dispatch_weak_chars_query` 无服务/无待发判改 `if False`→1 则失败。
- 变异 M14：`_dispatch_weak_chars_query` 在飞判改 `if False`→1 则失败。
- 变异 M15：`_dispatch_weak_chars_query` 签名不符判改 `if False`→1 则失败。
- 变异 M16：`generateWeakPractice` 启动 worker 改 pass→1 则失败。
- 变异 M17：`loadWeakChars` 无服务发空列表改发一字→1 则失败。
- 变异 M18：`loadWeakChars` 去抖判改 `if False`→1 则失败。
- 变异 M19：`restoreSnapshot` 恢复调用改回 `{}`→1 则失败。
- 变异 M20：`buildDailyTrend` 服务抛错捕获缩为仅 TypeError→1 则失败。
- 变异 M21：`exportDailyDetailGuarded` 账本损坏捕获缩为仅 ValueError→1 则失败。
- 变异 M22：`previewDailyDetailImport` 无服务文案改 "other"→1 则失败。
- 变异 M23：`previewDailyDetailRestore` 读文件捕获缩为仅 JSONDecodeError→1 则失败。
- 变异 M24：`exportDailyCharHistory` 轨迹损坏捕获缩为仅 AttributeError→1 则失败。
- 变异 M25：`importDailyDetail` 无服务文案改 "other"→1 则失败。
- 变异 M26：`AiTextWorker.run` 捕获缩为仅 ValueError→1 则失败。
- 26 变异 25 抓获、1 预期无操作（M12）；恢复后 34 全过，生产代码零改动（恢复后 git status 仅剩本轮新增 3 文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（546 行）；编号 001–546 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr546.txt`）：**8334 passed / 0 failed**（上轮 8300/0，+34 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8330 passed / 3 failed）与无覆盖跑（8334 passed，1 warning）结果一致：覆盖跑的 3 failed 均为 ADR 索引漂移测试（本轮新增 ADR 文件后、regen --apply 之前，`test_adr480_adr_index_generator.py` 2 则 + `test_adr531_regen_index_coverage_gaps.py` 1 则），regen --apply 后复核 35 全过；通过数差 4 = 3 漂移测试 + 1 则后补测试；唯一 warning 为既有 tarfile DeprecationWarning，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `pinned_manifest_url` 的二次 `urlparse` 抛错分支（106-107 行）不可达：同一 URL 两次解析行为恒同，`_raw_parts` 内抛错时已提前返回 None；分支是纵深防御，本轮不删、不改生产代码。
- `text_load_coordinator.py` 的 436 行（`load_random_slice` 二次空集返回）不可达，见 ADR-545 已知局限；本轮定向覆盖复核仍只余该行与他处口径的 152 行，不删。
- `_on_weak_chars_failed` 的签名匹配记日志分支（376-377 行）只有日志作用：变异探针 M12（匹配判改 `if False`）33 全过，已证实掏空后行为不变；本轮不删该日志、不改生产代码。
- `_normalized_weights` 的 M10 一变抓 5 则：同一 `if not weights` 守卫被空权重测试、去抖测试与两路分发测试共享，属同一语义点的多重锁定，不是误报。
- `src/` 整体仍约 81%：下一处缺口须以本轮全量覆盖表再选（如 88%+ 近失模块的下一处单点盲区：`ott_sdk/normalize.py` 88% 12 行 / 8 弧、`ott_sdk/manifest.py` 88% 19 行 / 19 弧、`ott_sdk/rule.py` 87% 24 行 / 16 弧、`ott_sdk/refresh_policy.py` 88% 3 行 / 3 弧、`text_slice_progress_store.py` 88% 4 行 / 1 弧、`ai_text_worker.py` 余 `_on_chunk` 一行由全量他处覆盖；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
