# ADR-538: `script_safety.py` 剩余盲区目标测试收口（96% → 100%）

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/ott_sdk/script_safety.py` 剩余盲区目标测试收口（`tests/test_adr538_script_safety_gaps.py` 新增 11 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-537（`update_checker.py` 收口，其已知局限点名下一处缺口即本轮 `script_safety.py`）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-537 轮，`hidden_files/coverage_adr537_src.txt`）显示 `src/backend/ott_sdk/script_safety.py` 96%（142 句 / 78 分支），仅剩 3 处行缺失 + 5 条未走完弧：
- `__builtins__` 字符串字面量（206 行，弧 204->206）：`validate_script` 里 `ast.Constant` 值为 `"__builtins__"` 的分支从未走过——既有 `test_rejects_builtins_reference` 只用 `return __builtins__`（Name 形态），字符串字面量形态从未验证。
- 高危 `from` 导入（263 行，弧 262->263）：`_validate_from_import` 里 `(module, alias.name) in BANNED_FROM_IMPORTS` 为真时追加 `banned_import` 从未走过——既有测试只覆盖 `import subprocess`（`_validate_import` 路径），`from os import system` / `from subprocess import run` 从未验证。
- 带注解赋值收集（328 行，弧 323->328）：`_collect_assignments` 里 `AnnAssign`（目标为 Name 且有值）分支从未走过——既有测试只用普通赋值（`e = eval`），`e: object = eval` 这样的注解赋值从未验证，别名表漏收即漏拦截。
- 赋值别名判定回落（弧 373->375）：`_resolve_call_target` 里 `isinstance(assigned, ast.Name) and assigned.id in BANNED_BUILTIN_CALLS` 为假时回落 `("builtins", name)` 从未走过——既有 `test_rejects_eval_via_assignment_alias` 只走为真路径（`e = eval`），`f = len`（Name 但非高危）与 `x = 1`（非 Name）两种为假形态均未验证。
- 非 Name/非 Attribute 调用目标（弧 376->388）：`_resolve_call_target` 里 `isinstance(func, ast.Attribute)` 为假时回落 `("", "")` 从未走过——既有测试的调用目标全是 Name 或 Attribute，`d["f"] ()`（Subscript）与 `f()()`（Call）形态从未验证。
- 选取理由：`script_safety.py` 是 ADR-537 已知局限点名的下一处缺口，96% 近失模块；该模块是 ott-script 的安全门禁（AST 静态检查，拦恶意脚本进沙箱执行），每条未测分支都是一处拦截语义盲区——漏拦截是安全缺口、误拦截是可用性缺口，值得逐条锁定；5 处盲区全部可在进程内无网络收口；一次收口一处，`src/` 100% 模块数 +1，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr538_script_safety_gaps.py` +11 则**，分五组：
- `__builtins__` 字符串字面量 ×2：
- `x = "__builtins__"` → `banned_builtins_ref`、报告 invalid；对照 `"builtins"`（只差下划线）不触发、报告 valid。
- 高危 `from` 导入 ×3：
- `from os import system` → `banned_import`、message 含 `os.system`；`from subprocess import run` → `banned_import`、message 含 `subprocess.run`；对照 `from json import loads`（白名单模块 + 非高危名字）valid 且不追加 `banned_import`。
- 带注解赋值收集 ×2：
- `e: object = eval` + `e('[1]')` → `banned_call`（证明 AnnAssign 已进别名表，否则漏拦截）；对照 `x: int = 1` + `return x` valid。
- 赋值别名判定回落 ×2：
- `f = len; return f("x")` → valid（Name 但非高危，第二条件为假）；`x = 1; return x()` → valid（非 Name，第一条件为假）。
- 非 Name/非 Attribute 调用目标 ×2：
- `d = {"f": len}; return d["f"] ("x")` → valid（Subscript 形态）；`return f()()` → valid（Call 形态，外层目标本身是一次调用）。
2. **生产代码一字不动**：安全门禁语义（白名单、黑名单、别名解析、回落口径）均未改；只加测试锁定。ARCHITECTURE.md 未动——`script_safety.py` 各节的事实（OTT 脚本安全检查口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 538 行）。

## 验证

- 目标测试：`tests/test_adr538_script_safety_gaps.py` **11 passed**（一次写对）。
- 覆盖率：定向覆盖跑（相关既有测试 + 本文件共 82 则）后 `script_safety.py` **100%**：142 句 / 78 分支，0 缺失、0 未走完。全量 `coverage --branch`（`hidden_files/coverage_adr538_full_run.log`，本轮全量 8152 passed）后（`hidden_files/coverage_adr538_src.txt`），该模块同样**100%**。`src/` 整体 80%（19780 句、3473 缺失 −3、5950 分支、773 未走完 −5）。
- 变异探针（`hidden_files/probe_adr538_script_safety_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr538_script_safety_gaps.log`）：
- 变异 M1：`__builtins__` 字面量判定改名→1 则失败（literal 测试）。
- 变异 M2：高危 from-import 判定掏空（`if False`）→2 则失败（两则 from-import 测试）。
- 变异 M3：带注解赋值不再进表→1 则失败（`e: object = eval` 别名测试）。
- 变异 M4：赋值别名回落目标改成 `eval`→3 则失败（两则 benign-alias 测试 + `f()()` 内层 `f()` 同样走该回落行）。
- 变异 M5：非 Name/Attribute 目标回落改成 `eval`→2 则失败（两则调用目标测试）。
- 5 变异全部抓获，0 预期无操作；恢复后 11 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（538 行）；编号 001–538 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr538.txt`）：**8152 passed / 0 failed**（上轮 8141/0，+11 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8152 passed，1 warning）与无覆盖跑（8152 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- M4 抓获 3 则而非预期的 2 则：`f()()` 的内层 `f()` 同样走 373->375 回落行——同一行被两组测试覆盖是好事（回落语义双重锁定），不是误报。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr538_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`typing_events.py` 94%，15 处行缺失 + 9 条未走完弧）。
