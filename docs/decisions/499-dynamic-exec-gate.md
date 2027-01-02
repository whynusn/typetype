# ADR-499: 生产代码动态执行面（eval/exec/compile）静态门禁 — 分层门禁链的执行面收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：新脚本 `scripts/check_dynamic_exec.py`（eval/exec/compile 静态门禁 + 登记制白名单）+ 新测试 `tests/test_adr499_dynamic_exec_gate.py` + CI `layering` job 增加一步；分层门禁、运行时门禁与生产代码、QML 一字未动
> 前置：ADR-491–498（分层门禁链已收口）。本轮收口该链留下的执行面缺口：分层门禁只管导入面（`import_module` / `__import__`），`eval` / `exec` / `compile` 三形态不在任何门禁口径内。

## 背景

分层门禁链（ADR-491–498）把“层间怎么互相引用”锁死了，但“生产代码里能不能当场执行一段字符串代码”一直没人管：

- 执行面与导入面是两条不同的动态向量：`eval("...")` / `exec("...")` / `compile(...)` 不经过任何 import 路径，分层门禁的边规则与站点白名单都看不见；运行时门禁（ADR-493，`find_spec` 守卫）同样只拦截导入——执行调用既不触发 `find_spec`，也不触发 `import` 审计事件。
- 今天全仓生产代码里只有一处合法执行点：沙箱 runner（`integration/ott_script_runner.py` 的 `run_script`）的 `compile` + `exec`——那是用户脚本的执行入口，脚本源码先经 `ott_sdk/script_safety.py` 的 AST 检查（`ott_script_client.py` 调 `validate_script_source`，见 ADR-034），再进独立子进程、受限 globals 执行。除此之外，任何新增的 `eval`/`exec` 都是静默退化。

本轮先探针、再定方案，探针结论直接定了门禁的口径（/tmp 探针，已删）：

- **执行面盲区实测 7 处全漏**（合成树，`check_layering.py`）：裸 `eval` ×1、裸 `exec` ×1、裸 `compile` ×1、`builtins.eval` ×1、赋值别名 `ev = eval` 后 `ev(...)` ×1、`getattr(builtins, "eval")(...)` 即时调用 ×1、`__builtins__["exec"] (...)` 下标 ×1，改前门禁全部 0 违规（exit 0，“分层规则通过”）；新门禁逐一报且仅报 1 条，共 7 条（exit 1）。
- **真实树执行面恰好 2 处**：把白名单临时清空后扫全仓，只报 runner `run_script` 内的 `compile`（1055 行）与 `exec`（1059 行）——执行面盲区是“下一轮顺手写出来就静默退化”，不是既有违规；`bridge.py` 里的大量 `dialog.exec()` 是 Qt 对话框方法（属性基名不是 builtins），门禁必须不误报。
- **运行时门禁与本轮无关**：执行调用不走 `find_spec`，没有运行时兜底可言——静态门禁是执行面的唯一防线，所以口径宁可收紧（裸 `compile` 不分 mode 全计入），也不留“看着像执行但不算”的灰区。

## 决定

1. **新脚本，不扩旧脚本**：`scripts/check_dynamic_exec.py`（标准库 only，与 `check_layering.py` 同款扫描范围 `src/backend/**/*.py` + 仓根 `main.py`、同款 CLI `--root` 与 exit 0/1、同款 `Violation` 打印格式）。执行面与导入面的判定规则、登记表、测试集各自独立——旧脚本 1140 行已到“改一处牵全身”的规模，再往里塞执行面会同时动摇两条门禁的回归基线。
2. **只判定“执行调用”，不判定“取得引用”**：`x = eval`（不调用）、`ev = builtins.exec`（只绑定）不管，调用时才报。理由：取得引用本身不执行代码，`_build_safe_builtins` 这类“枚举 builtins 造受限字典”的合法写法大量引用内置名；只报调用点，误报面最小。
3. **裸 `compile` 不分 mode 全计入**：`compile(source, filename)` 不传 mode 时默认就是 `"exec"`；`"eval"` / `"single"` 同样产出可执行代码对象。mode 参数不参与判定，任何裸 `compile(...)` 调用都报。
4. **别名还原与分层门禁同款**：`ev = eval` / `from builtins import eval as ev` / `ev = builtins.exec` / `ev = getattr(builtins, "exec")` 后 `ev(...)` 与原名同一规则判定；`getattr` 本身被别名时（`from builtins import getattr as g` / `g = getattr` / `g = builtins.getattr`）同样还原。绑定收集按源码顺序进行，后绑覆盖先绑，重绑为非执行值时清除绑定（`ev = print` 之后 `ev(...)` 不再是动态执行；`def eval(): ...` 定义同名函数后同文件内的 `eval(...)` 调用的是本地函数，不报）；`for` / `with` / 海象目标与 ADR-497 同款（字面量可还原时绑定，否则清空）。
5. **getattr 即时调用形只报“立即调用”**：`getattr(builtins, "eval")(...)`（成员名须是字符串字面量）报 1 条；裸 `getattr(builtins, "eval")`（不调用、只取得引用）按第 2 条不管——取得引用后经别名调用的，由第 4 条在调用点报，不双重计数。成员名非常量（`getattr(builtins, name)`）静态不可见，不报。
6. **登记制与 ADR-494 的站点白名单同款**：三形态调用点必须逐个登记在 `DYNAMIC_EXEC_ALLOWLIST`（键：仓库根相对路径 + 包围函数限定名 + 调用种类），未登记即违规；改名 / 移位会使键失效而报违规，是有意的。今天全仓只有 runner 的两处调用（`run_script` 内 `compile` + `exec`）。
7. **CI 进同一 job**：`.github/workflows/ci.yml` 的 `layering` job 增加一步 `python3 scripts/check_dynamic_exec.py`（与分层检查同一 job、无依赖、先于重型测试跑；ADR-492 同款位置）。不新开 job——执行面门禁与分层门禁是同一条“静态规则先行”的链路。
8. **运行时门禁不动**：执行调用不走 `find_spec`，没有运行时形态可补；`layering_runtime_guard.py` 一字未改。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py`（新） | AST 静态扫描：`_DynamicExecAliasCollector`（名字 -> 危险种类 / builtins / getattr 绑定收集，单名目标 + 解包 / `for` / `with` / 海象，源码顺序、后绑覆盖先绑、重绑清除）+ `_DynamicExecVisitor`（裸名 / builtins 属性形 / getattr 即时调用形 / `__builtins__` 下标形判定，限定名追踪）+ `DYNAMIC_EXEC_ALLOWLIST`（runner 两处调用）+ `check_file` / `check_tree` / CLI（`--root`，exit 0/1） |
| `tests/test_adr499_dynamic_exec_gate.py`（新） | 35 则：裸名×4、builtins 属性形×3、import 别名×3、赋值别名×3、getattr 即时调用形×6、`__builtins__` 形×3、放行×7、白名单×5、脚本入口×1 |
| `.github/workflows/ci.yml` | `layering` job 增加一步：`python3 scripts/check_dynamic_exec.py` |
| `docs/decisions/499-dynamic-exec-gate.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 499 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补动态执行面门禁段落 |
| `AGENTS.md` §8 | 新增陷阱：生产代码动态执行调用须登记白名单 |

## 验证

- 目标测试：`tests/test_adr499_dynamic_exec_gate.py` **35 passed**（其中本轮新增 35 则）。
- 静态契约在改前 HEAD 上必红：`git stash push -u scripts/check_dynamic_exec.py` 后，新测试文件在收集期即失败（`FileNotFoundError`，脚本缺失）；恢复后 35 则全过。
- 探针（/tmp，已删）：7 种执行形态旧门禁全部 0 违规、新门禁逐一报且仅报 1 条；白名单清空后真实树恰好 2 处（runner `run_script` 内 `compile` + `exec`）；`dialog.exec()` / `re.compile` 全仓零误报（真实树检查 exit 0）。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-499）”）；`python3 scripts/check_layering.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（499 行，0 行差异；编号 001–499 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr499.txt`）：**6892 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6857/0，+35 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 属性 / 下标目标绑定（`self.ev = eval` 后 `self.ev(...)`）不在口径内：本轮只建名字绑定表，不建 ADR-498 同款属性 / 下标表——执行面今天真实树为零调用点，先锁名字口径；若后续出现属性形执行调用，按 ADR-498 同款扩展。
- `getattr(<基>, <非常量>)(...)`（成员名不可见）、`getattr` 经属性取得（`self.g(builtins, "eval")`）、经其他模块属性取得的执行函数（`mod.holder.ev`）不在口径内；无运行时兜底（执行调用不走 `find_spec`），靠 code review 补位。
- Lambda 参数遮蔽（`lambda eval: eval(...)`）：收集是全文件单趟，不区分同名局部变量（ADR-495 同款近似口径）。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），本门禁不重复判定；两表登记键各自独立，runner 的 `__import__` 登记在分层门禁表、`compile` / `exec` 登记在本门禁表。
