# ADR-534: `src/` 三处 99% 模块剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/ott_sdk/pipeline.py`、`src/backend/domain/services/char_stats_sync.py`、`src/backend/workers/base_worker.py` 三处剩余分支盲区目标测试收口（`tests/test_adr534_src_coverage_gaps.py` 新增 12 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-533（`src/backend/ott_sdk/federation.py` 99%→100%，其已知局限点名下一处缺口即本轮三处）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-533 轮，`hidden_files/coverage_adr533_src.txt`）显示 `src/` 整体 80%（19780 句、3499 句缺失、5950 分支、800 处分支未走完）；三处模块仅剩最后 1 处盲区，均为 99%：
- `ott_sdk/pipeline.py` 缺 152-153 行：`normalize_request_body` 里 `json.dumps` 的 `except (TypeError, ValueError): return None` 从未走过——既有测试只覆盖可序列化 dict/list（正常 dumps 路径）与 set（`isinstance(value, (dict, list))` 之外、直接落到底部 `return None`），dict/list 内含不可序列化值（TypeError）与循环引用（ValueError）两种抛错形态无人锁定。
- `domain/services/char_stats_sync.py` 缺 164 行：`snapshot_from_dict` 里 `errorCharCount` 非法校验 `raise ValueError` 从未触发——既有参数化拒绝集只覆盖 `charCount=-1 / True`（163 行）与 `errorCharCount=11`（超 charCount，走 167 行），`errorCharCount` 本身非 int（bool/字符串/浮点）或为负数两种形态无人锁定。
- `workers/base_worker.py` 仅剩 112->exit 一处分支：`_WorkerLifetimeManager.release_pending` 里 `if worker is not None:` 的 False 弧（收到未登记 worker_id，`pop` 得 None 后直接返回）从未走过——既有测试只走已知 worker 的延迟释放正向路径。
- 选取理由：三处均为 99% 近失模块，盲区各只有 1 处、合计 3 处分支弧，全部可在进程内无网络收口（worker 一组需 QCoreApplication 事件循环，但仍是本地进程内）；一次收口三处，`src/` 100% 模块数 +3，符合 ADR-532“多处同类缺口一轮收口”的做法。

## 决定

1. **新测试 `tests/test_adr534_src_coverage_gaps.py` +12 则**，分三组：
- pipeline json.dumps 抛错 ×4（`normalize_request_body`）：
- dict 含不可序列化值（`{"a": object()}`）抛 TypeError → `None`；
- list 含不可序列化值（`[object()]`）抛 TypeError → `None`；
- 循环引用 dict（`d["self"] = d`）抛 ValueError → `None`；
- 对照：可序列化 dict 仍走正常 dumps 路径，不受 except 分支影响。
- char_stats_sync 非法 errorCharCount ×5（`snapshot_from_dict`）：
- 参数化 `-1`（走 `error_count < 0`）、`True` / `"2"` / `2.5`（走 `not _is_int(...)`），均报 `ValueError` 且文案含 `invalid errorCharCount`；
- 对照：`errorCharCount == charCount` 合法（不超过），不触发 164/167 行。
- base_worker 未知 id 释放 ×3（`_WorkerLifetimeManager.release_pending`）：
- 未知 id：`release_from_main_thread` 绝不被调用（spy 锁定，删守卫即被抓）、`_pending_releases` 保持空；
- 已知 id：spy 锁定恰好调用一次且传入同一 worker，调用后 `_pending_releases` 清空；
- 正向端到端：`retain` → `defer_release` → 事件循环触发 QTimer → `release_pending` → worker 从 `_workers_by_id` / `_proxies_by_id` / `_pending_releases` 三表移除。
2. **生产代码一字不动**：三模块的归一化、校验、释放语义均未改；只加测试锁定。ARCHITECTURE.md 未动——三模块各节的事实（body 归一化口径、快照校验口径、worker 生命周期口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 534 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr534_src_coverage_gaps.py`（新） | 12 则：pipeline 抛错×4、非法 errorCharCount×5、未知 id 释放×3 |
| `docs/decisions/534-src-coverage-gaps.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 534 行） |

## 验证

- 目标测试：`tests/test_adr534_src_coverage_gaps.py` **12 passed**。
- 覆盖率：全量 `coverage --branch`（`hidden_files/full_run_adr534.txt` 对应的覆盖跑，8093 passed）后（`hidden_files/coverage_adr534_three_modules.txt`），三模块**全部 100%**：`pipeline.py` 128 句 / 50 分支、`char_stats_sync.py` 91 句 / 44 分支、`base_worker.py` 80 句 / 4 分支，0 缺失、0 未走完。`src/` 整体仍 80%（19780 句、3495 缺失、5950 分支、796 未走完；缺失 -4、未走完 -4，恰为本轮收口的三处盲区）。
- 变异探针（`hidden_files/probe_adr534_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr534_src_gaps.log`）：
- 变异 M1：pipeline `except (TypeError, ValueError)`→`except TypeError`→1 则失败（循环引用测试：ValueError 透传）。
- 变异 M2：pipeline except 体 `return None`→`return ""`→3 则失败（dict / list / 循环引用三则）。
- 变异 M3：char_stats_sync 删 `not _is_int(error_count) or`→3 则失败（True / "2" / 2.5 三则）。
- 变异 M4：char_stats_sync 删 `or error_count < 0`→1 则失败（-1 一则）。
- 变异 M5：base_worker 删 `if worker is not None:` 守卫→1 则失败（未知 id 测试：spy 收到 `None` 调用）。
- 变异 M6：base_worker 删 `self.release_from_main_thread(worker)` 调用→2 则失败（已知 id spy 测试、defer 端到端测试）。
- 6 变异全 OK；恢复后 12 全过。探针说明：M3 的 `"2"` 参数化在 pytest 显示为 `[2]`（字符串参数），与整数 2 无关；M5 证明未知 id 的 spy 断言不是“空断言”——删守卫时 `release_from_main_thread(None)` 本身不会抛错（`pop(id(None), None)` 静默通过），没有 spy 就抓不到。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（534 行）；编号 001–534 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr534.txt`）：**8093 passed / 0 failed**（上轮 8081/0，+12 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8093 passed，1 warning）与无覆盖跑（8093 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `src/` 整体仍 80%（3495 句缺失、796 处分支未走完，`hidden_files/coverage_adr533_src.txt` 为收口前实测表）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区），或收口 `load_rule` 非法 JSON traceback（ADR-524 已知局限，暂不收敛）。
- `release_pending` 未知 id 的 spy 断言依赖实例属性替换 `release_from_main_thread`：生产代码中该方法是 `@Slot(object)` 装饰的实例方法，测试用 `calls.append` 替换后仍经实例属性查找生效；若后人把调用改为类方法直调，spy 会失效——届时测试会误报通过，属测试实现细节，已在此记录。
