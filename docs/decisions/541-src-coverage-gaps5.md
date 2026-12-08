# ADR-541: `src/` 五处 90%+ 叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/` 五处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr541_src_coverage_gaps5.py` 新增 11 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-540（六处叶模块收口，其已知局限点名下一处缺口即本轮五处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-540 轮，`hidden_files/coverage_adr540_src.txt`）显示 `src/` 整体 80%（19780 句、3451 缺失、5950 分支、759 未走完），其中五处 90%+ 叶模块各剩 1-2 处行缺失或未走完弧：
- `file_ziti_repository.py` 94%（60 句 / 24 分支）：`import_scheme` 源文件已在方案目录时跳过复制的弧（37->39）、方案目录不存在时的 `return []`（53 行）、`_path_for_scheme` 名字不匹配继续扫描的弧（65->64）、`_parse_hints` 空字/空提示跳过的弧（85->78），四处均未走过——既有测试只覆盖正常导入/载入/GB18030 解码/未知方案（空目录）。
- `wenlai_dto.py` 94%（60 句 / 10 分支）：`difficulty_text` 无难度标签时的 `return ""`（56 行）、`progress_text` mark 无 `"-"` 时的 `return self.mark`（63 行），两处均未走过——既有测试只覆盖有标签的格式化与有横线的分段进度。
- `dsl_crypto.py` 96%（25 句 / 2 分支）：`aes_cbc_decrypt` 里 `except DslValueError` 的原样重抛（73 行）未走过——既有测试只覆盖加密侧 key/iv 长度校验与解密侧非 16 倍数输入（走通用 `except Exception` 改写），解密侧非法 key/iv 应原样重抛而不改写的语义从未验证。
- `snapshot_schedule.py` 96%（34 句 / 18 分支）：`dropped_source_authorities` 里空快照列表的 `continue`（94 行）未走过——既有测试只覆盖有快照的掉线/存活/空存活集判定，authority 挂空列表的跳过语义从未验证。
- `update_worker.py` 98%（40 句 / 6 分支）：`_check` 节流已过期继续检查的弧（82->88）未走过——既有自动检查测试把 `last_check_at` 置 0.0 后直接跑 worker；但本机 `time.monotonic()` 仅数百秒（VM 启动不久），`elapsed = now - 0` 远小于 24h 间隔，实际恒走节流分支，检查根本没发起（断言只看 `(False, "", "")` 信号，两条路径输出相同，测试静默通过）。
- 选取理由：五处均为 90%+ 近失叶模块，每处缺口都是防卫/回退语义盲区——同文件导入跳过复制、缺目录返回空、名字不匹配继续扫描、空字/空提示跳过、无标签返回空串、无横线 mark 直返、解密非法 key/iv 原样重抛、空快照列表跳过、节流过期继续检查，全部可在进程内无网络收口；一次收口五处，`src/` 100% 模块数 +5，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr541_src_coverage_gaps5.py` +11 则**，分五组：
- 字提示仓储 ×5：
- 源文件已在方案目录内导入 → 返回方案名、内容原样、只登记一次（跳过复制弧 37->39；同文件 `copy2` 本会抛 `SameFileError`，故跳过是正确性语义不只是性能）。
- 方案目录不存在 → `list_schemes()` 返回 `[]`（53 行）。
- 目录里有方案、名字对不上 → 逐个比对后仍报 `unknown ziti scheme`（65->64 弧）。
- 字位只剩 BOM 的行（`\ufeff\t提示`）→ 该行跳过，只剩有效条目（85->78 弧；`line.strip()` 不去 BOM，`lstrip("\ufeff")` 后空字才走到该守卫）。
- 提示位只有空白的行（`二\t `）→ 该行跳过（对照：`line.strip()` 先去尾空白，该行实际由前置 `"\t" not in line` 守卫跳过，不走 85 行；断言的是可观测的跳过行为）。
- 晴发文 DTO ×2：
- 无难度标签 → `difficulty_text` 为 `""`（56 行）。
- mark 无 `"-"` → `progress_text` 直接返回 mark，且不受 `sort_num` 影响（63 行，对照）。
- DSL 解密 ×2：
- 解密用短 key → 抛 `DslValueError`（73 行原样重抛）。
- 解密用短 iv → 同样抛 `DslValueError`。
- 快照调度 ×1：
- authority 挂空快照列表 → 跳过不判定，有快照的掉线源仍被清理（94 行）。
- 更新 Worker ×1：
- 上次检查在 25 小时前 → 自动检查不再节流：`checker.check_for_update` 被调用一次、发出 `(True, "9.9.9", "")`、`last_check_at` 刷新到本次（82->88 弧；把 `last_check_at` 显式拨到 `monotonic() - 25h`，不依赖 VM 启动时长）。
2. **生产代码一字不动**：五处防卫/回退语义（同文件导入跳过复制、缺目录返回空、名字不匹配继续扫描、空字/空提示跳过、无标签返回空串、无横线 mark 直返、解密非法 key/iv 原样重抛、空快照列表跳过、节流过期继续检查）均未改；只加测试锁定。ARCHITECTURE.md 未动——五模块的事实（字提示仓储口径、晴发文 DTO 口径、DSL 加密口径、快照调度口径、更新节流口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 541 行）。

## 验证

- 目标测试：`tests/test_adr541_src_coverage_gaps5.py` **11 passed**（一次写对；`ruff format` 后仍 11 passed）。
- 覆盖率：定向覆盖跑（310 则：新测试 + 各模块既有测试文件）后五模块**全部 100%**：file_ziti_repository.py 60 句 / 24 分支、wenlai_dto.py 60 句 / 10 分支、dsl_crypto.py 25 句 / 2 分支、snapshot_schedule.py 34 句 / 18 分支、update_worker.py 40 句 / 6 分支，0 缺失、0 未走完；全量 `coverage --branch`（`hidden_files/coverage_adr541_full_run.log`，本轮全量 8186 passed）后五模块同样全部 100%，`src/` 整体 80%（19780 句、3446 缺失 −5、5950 分支、751 未走完 −8）。注：首轮定向跑（148 则，未含 `test_backend.py` / `test_qml_typing_notifier_share.py` / `test_text_load_coordinator.py`）wenlai_dto.py 为 97%（78 行 `sender_content` 的 `else` 分支未走——既有晴发文分享测试在那三个文件里）；补齐后 100%。
- 变异探针（`hidden_files/probe_adr541_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr541_src_gaps.log`）：
- 变异 M1：`import_scheme` 的 `if source != target` 改 `if True`→1 则失败（同文件复制抛错）。
- 变异 M2：`_scheme_paths` 的缺目录守卫改 `if False`→**预期无操作**（11 全过）：`Path.glob` 在不存在的目录上本就返回空迭代器，守卫是纵深防御、掏空后行为不变，与 ADR-536 M3 同款。
- 变异 M3：`_path_for_scheme` 的 `if path.stem == name` 改 `if True`→1 则失败（名字不匹配仍返回首个方案）。
- 变异 M4：`_parse_hints` 的 `if char and hint` 改 `if True`→1 则失败（空字行进表；空白提示行由前置守卫跳过、不受该变异影响，故只抓 1 则）。
- 变异 M5：`difficulty_text` 的 `if self.difficulty_label` 改 `if True`→1 则失败（无标签仍走格式化）。
- 变异 M6：`progress_text` 的 `if "-" not in self.mark` 改 `if False`→1 则失败（无横线 mark 走拆分、解包抛错）。
- 变异 M7：`aes_cbc_decrypt` 的 `except DslValueError: raise` 改吞成 `return b""`→2 则失败（非法 key/iv 不再抛错）。
- 变异 M8：`dropped_source_authorities` 的 `if not snaps` 改 `if False`→1 则失败（空列表 `snaps[0]` 抛错）。
- 变异 M9：`_check` 的节流判定改 `if True`→1 则失败（自动检查恒节流、checker 未调用）。
- 9 变异 8 抓获、1 预期无操作（M2）；恢复后 11 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过（`ruff format` 修了一处格式后复核 11 passed）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（541 行）；编号 001–541 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr541.txt`）：**8186 passed / 0 failed**（上轮 8175/0，+11 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8186 passed，1 warning）与无覆盖跑（8186 passed，1 warning）结果一致，唯一 warning 为既有 tarfile DeprecationWarning，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr541_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
- M2 的守卫是纵深防御：`_scheme_paths` 的缺目录提前返回与 `glob` 空结果行为等价，测试锁定的是可观测行为（返回 `[]`），不是守卫本身的存在；后人删守卫测试仍过，属有意接受。
- M4 只抓 1 则：空白提示行由 `line.strip()` 后的前置 `"\t" not in line` 守卫跳过，`if char and hint` 的空提示分支在当前实现下不可达（行尾空白总被先剥掉）；测试锁定的是可观测的跳过行为。空字分支（BOM -only 字位）是唯一可达的 85 行 False 弧，已由 BOM 测试锁定。
- 既有自动检查测试（`test_update_adapter.py`）的节流覆盖依赖 VM 启动时长：`last_check_at = 0.0` 时 `elapsed = monotonic()`，VM 启动不足 24h 即恒走节流分支；本轮新测试用 `monotonic() - 25h` 显式拨表，不依赖该前提。既有测试本身未改。
