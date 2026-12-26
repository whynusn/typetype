# ADR-535: `src/` 七处 90%+ 模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/domain/metrics.py`、`src/backend/domain/services/weak_practice_service.py`、`src/backend/application/usecases/slice_progress_usecase.py`、`src/backend/ott_sdk/snapshot.py`、`src/backend/ott_sdk/execution.py`、`src/backend/ports/key_codes.py`、`src/backend/ott_sdk/dsl_engine.py` 七处剩余单点盲区目标测试收口（`tests/test_adr535_src_coverage_gaps2.py` 新增 26 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-534（`src/` 三处 99% 模块收口，其已知局限点名下一处缺口即本轮七处）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-533 轮，`hidden_files/coverage_adr533_src.txt`）显示 `src/` 整体 80%；七处模块各仅剩最后 1–2 处盲区，均为 90%+ 近失模块：
- `domain/metrics.py` 98%，仅剩 319->321 一处分支：`build_history_record` 里 `metric.history_key is not None` 的 False 弧从未走过——既有测试只用默认注册表（全部指标都有 history_key），`history_key=None` 的指标从未进过该函数。
- `domain/services/weak_practice_service.py` 99%，仅剩 146->145 一处分支：`_rates_by_char` 里 `stat.char` 为空跳过后继续循环的弧从未走过——既有测试只喂正常统计，空 char 统计从未出现。
- `application/usecases/slice_progress_usecase.py` 97%，缺 128 行与 131->126 一处分支：`find` 标题扫描里非 dict 条目的 `continue`（128 行）从未走过；“后候选更旧、best 不变”的回环弧（131->126）从未走过——既有 FakeStore 数据全是 dict 条目，且扫描命中即取第一条。
- `ott_sdk/snapshot.py` 98%，缺 164 行：`_snapshot_sort_key` 里非 str `entry_id` 转 str 从未走过——既有排序测试只用 str entry_id。
- `ott_sdk/execution.py` 96%，缺 131 行：`plan_rule_execution` 里非 dict `headers` 归一化为空 dict 从未走过——既有测试只用 dict 或缺省 headers。
- `ports/key_codes.py` 99%，缺 172 行：`KeyCodes.punct_key_chars` 从未被调用——生产代码里也无调用方（`bridge.py` 只用 `is_punctuation`），属未被使用的公开 API。
- `ott_sdk/dsl_engine.py` 96%，缺 156、159 行：`run_pipeline` 里步骤形态校验（非 dict / 缺 `fn` / `fn` 非 str 走 156 行、args 非 list 走 159 行）的 `raise DslEngineError` 从未走过——既有测试只覆盖空步骤、超量步骤与传输上限。
- 选取理由：七处均为 90%+ 近失模块，盲区合计 8 处行/弧，全部可在进程内无网络收口（无 Qt 事件循环依赖）；一次收口七处，`src/` 100% 模块数 +7，符合 ADR-532“多处同类缺口一轮收口”的做法。

## 决定

1. **新测试 `tests/test_adr535_src_coverage_gaps2.py` +26 则**，分七组：
- metrics history_key 为 None ×2（`build_history_record`）：
- 注册表只含 history_key=None 的指标 → 返回 `{}`（不产生任何键，也不插入 date / slowChars）；
- 对照：None 键指标与正常指标混用时只渲染有键指标。
- weak_practice 空 char 跳过 ×3（`WeakPracticeService._rates_by_char`）：
- 空 char 统计跳过后继续循环：chars 带 `""` 使跳过可观测（守卫被删则 `""` 按 99.0 计入，守卫在位按缺失计 0.0）；
- 对照：同一字多次取最高错误率、统计中没有的字按 0 计。
- slice_progress 标题扫描 ×3（`SliceProgressUseCase.find`，本地 `_DictStore` 直供 load 数据）：
- store 数据混入非 dict 值：跳过后仍按标题前缀命中后继 dict 条目；
- 两条同前缀候选、先新后旧：best 不变，返回较新者；
- 对照：后遇候选更新时 best 替换为后者。
- snapshot 非 str entry_id ×2（`_snapshot_sort_key` / `sort_snapshots`）：
- entry_id 为 int 7 → 排序键 `(1.5, "7")`；
- 对照：int entry_id 混排不抛 TypeError，按 captured_at 倒序。
- execution 非 dict headers ×4（`plan_rule_execution`，参数化 str / list / int 三形态）：
- 非 dict headers 一律归一化：不抛错、计划照常产出；steps 存在故 requires_content_type 为 True，空 headers 未声明 Content-Type 故 content_type_ok 为 False；
- 对照：dict headers 声明 Content-Type 时仍走正常通过路径。
- key_codes 标点键字符集 ×8（`KeyCodes.punct_key_chars`，7 条映射参数化 + 非标点键返回 `""`）：
- 7 条 PUNCTUATION_KEY_MAP 映射逐条锁定；非标点键（999）返回空字符串。
- dsl_engine 步骤形态校验 ×4（`run_pipeline`）：
- 步骤非 dict、缺 `fn`、`fn` 非 str、args 非 list，各报 `DslEngineError`。
2. **生产代码一字不动**：七模块的归一化、校验、扫描、排序、规划语义均未改；只加测试锁定。ARCHITECTURE.md 未动——七模块各节的事实（指标注册表口径、薄弱字费率口径、分片进度查找口径、快照排序口径、规则执行门控口径、标点键映射、DSL 管道口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 535 行）。

## 验证

- 目标测试：`tests/test_adr535_src_coverage_gaps2.py` **26 passed**。
- 覆盖率：全量 `coverage --branch`（`hidden_files/coverage_adr535_full_run.log`，本轮全量 8119 passed）后（`hidden_files/coverage_adr535_src.txt`），七模块**全部 100%**：`metrics.py` 51 句 / 14 分支、`weak_practice_service.py` 82 句 / 22 分支、`slice_progress_usecase.py` 65 句 / 28 分支、`snapshot.py` 80 句 / 36 分支、`execution.py` 41 句 / 12 分支、`key_codes.py` 78 句 / 0 分支、`dsl_engine.py` 78 句 / 32 分支，0 缺失、0 未走完。`src/` 整体 80%（19780 句、3489 缺失、5950 分支、788 未走完；缺失 −6、未走完 −8）。
- 变异探针（`hidden_files/probe_adr535_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr535_src_gaps.log`）：
- 变异 M1：metrics `if metric.history_key is not None:`→`if True:`→2 则失败（ghost 测试：`out[None]` 被写出）。
- 变异 M2：weak_practice 删 `if stat.char:` 守卫→1 则失败（`""` 按 99.0 计入）。
- 变异 M3：slice_progress 删非 dict 跳过→1 则失败（`.get` 抛 AttributeError）。
- 变异 M4：slice_progress 候选比较 `>`→`<`→2 则失败（后遇更旧候选反被采纳）。
- 变异 M5：slice_progress 比较改为 `if best is None:`→1 则失败（后遇更新候选不再替换）。
- 变异 M6：snapshot 删非 str entry_id 转 str→1 则失败（`(1.5, 7) != (1.5, "7")`）。
- 变异 M7：execution 删非 dict headers 归一化→1 则失败（headers=123 时 `declares_content_type` 抛 TypeError）。
- 变异 M8：key_codes `.get(key_code, "")`→`.get(key_code)`→1 则失败（非标点键返回 None）。
- 变异 M9：dsl_engine 删步骤形态校验→2 则失败（非 dict 步骤抛 AttributeError 而非 DslEngineError）。
- 变异 M10：dsl_engine 删 args 非 list 校验→**预期无操作**（26 全过）：dict args 经 `resolve_refs` 折成键列表后 `add` 缺参抛 TypeError，`evaluate_with_budget` 统一转为 DslEngineError；159 行是纵深防御，行为上被下游兜底——测试仍覆盖该行（行覆盖以覆盖率实测为准），与 ADR-533 的 `>`→`>=` 无操作变异同款。
- 9 变异抓获 + 1 预期无操作；恢复后 26 全过。探针说明：M2 的 chars 带 `""` 是关键——只传 `["a"]` 时空 char 统计的跳过不可观测（返回 dict 按 chars 过滤），删守卫也抓不到；M10 的无操作性由 `evaluate_with_budget` 的 `except Exception → DslEngineError` 统一转换保证。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（535 行）；编号 001–535 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr535.txt`）：**8119 passed / 0 failed**（上轮 8093/0，+26 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8119 passed，1 warning）与无覆盖跑（8119 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `punct_key_chars` 在生产代码中无调用方：本轮只锁定其映射行为，不判定该 API 是否应保留或删除；若后人确认无用，可删 API 与本轮对应测试。
- `dsl_engine.run_pipeline` 159 行的 args 非 list 校验是纵深防御：行为上被 `evaluate_with_budget` 的 args 校验（91-92 行）与异常统一转换兜底，删之不改变可观测行为；本轮测试覆盖该行，但不证明其不可或缺。
- `weak_practice_service._rates_by_char` 的空 char 跳过分支：`CharStat` 自身禁止空 char（`__post_init__` 抛 ValueError），测试用仅取 `.char` / `.error_rate` 的鸭子类型对象喂入；若后人把参数类型收紧为严格 `CharStat`，该分支即不可达，测试需随之调整。
- `src/` 整体仍 80%（3489 句缺失、788 处分支未走完，`hidden_files/coverage_adr535_src.txt` 为收口后实测表）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`text_session_usecase.py` 98% 余 78、118 行、`text_source_config.py` 95% 余 57 行、`generate_ai_text_usecase.py` 95% 余 71->75、77、`load_text_usecase.py` 95% 余 138、148-149 行；另 `update_checker.py` 97% 余 6 处、`script_safety.py` 96% 余 8 处、`typing_events.py` 94%），或收口 `load_rule` 非法 JSON traceback（ADR-524 已知局限，暂不收敛）。
