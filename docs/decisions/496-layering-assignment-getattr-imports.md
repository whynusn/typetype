# ADR-496: 赋值别名与 getattr 形态动态导入口径扩展 — 分层门禁赋值盲区收口

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 赋值绑定收集（`_DynamicImportAliasCollector` / `_resolve_dynamic_expr` / `_resolve_getattr_dynamic`）+ 未解析 getattr 形按站点收口 + 新测试 `tests/test_adr496_layering_assignment_getattr.py`；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-495（别名动态导入口径扩展；遗留链 478→495 已收口）。本轮收口 ADR-495 的已知局限：赋值别名（`im = importlib.import_module`）与 `getattr(importlib, "import_module")(...)` 不在调用形态口径内。

## 背景

ADR-495 的别名还原只认导入绑定（`import` / `from … import`）：

- 赋值写法同时躲过两边：`im = importlib.import_module` 之后，`im("backend.integration.x")` 既不是导入别名（`_collect_dynamic_import_aliases` 只扫 Import 节点），也不是裸 `import_module`；链式赋值 `im2 = im`、经模块别名 `im = il.import_module`、经 getattr `im = getattr(importlib, "import_module")` 同理。
- 直接调用形态也一样：`getattr(importlib, "import_module")("backend.integration.x")` 的调用 func 是 `getattr(...)` 返回的函数对象，既不是裸名也不是属性形，边规则与站点检查都不认。
- 两种未解析 getattr 形同样漏网：`getattr(foo, "import_module")(...)`（`foo` 不是 importlib / builtins 及其别名）与 `getattr(importlib, name)(...)`（成员名是变量，可能是导入函数）。

本轮先探针、再定方案，探针结论直接定了口径扩展的范围（/tmp 探针，已删）：

- **赋值 / getattr 盲区实测 10 处全漏**（合成树，`check_tree`）：赋值别名字面量禁层边×5（`im = importlib.import_module` / `bi = builtins.__import__` / 链式 `im2 = im` / `im = il.import_module` / `im = getattr(importlib, "import_module")`）、getattr 直接调用字面量禁层边×2（原名与模块别名）、赋值别名非字面量站点×1、getattr 成员名非常量站点×1、未解析 getattr 字面量站点×1，改前门禁全部 0 违规；对照组裸 `importlib.import_module("...")` 正常报 1 条边违规。赋值写法是静态门禁的盲区，不是既有违规（真实树探针：全仓无赋值别名 / getattr 动态导入调用点，`getattr(` 现有用例的成员名全是普通属性名）。
- **运行时门禁不受赋值 / getattr 影响**：子进程探针（装守卫 finder 后导入含 `im("synth.integration.secret")` / `getattr(importlib, "import_module")("synth.integration.secret")` / `im = getattr(...)` 再调的模块）exit 3、`BLOCKED: presentation -> integration`；同层赋值别名 `im("synth.presentation.b")` exit 0 正常导入——任何形态的动态导入在目标首次导入时都走 `find_spec`，赋值与 getattr 只改变函数的取得方式、不改变导入路径。运行时门禁本轮一字未动。

## 决定

1. **绑定收集改按源码顺序、导入与赋值同一趟**：新增 `_DynamicImportAliasCollector`（`ast.NodeVisitor`，`generic_visit` 按源码顺序遍历）替代 `ast.walk` 的导入收集；`_collect_dynamic_import_aliases` 的名字与返回契约（本地名 -> 一元组模块别名 / 二元组成员别名）不变。导入绑定与赋值绑定同一趟收集，后绑覆盖先绑；赋值右值不是动态导入时清除同名绑定——重绑为非导入值后不再按动态导入判定（`im = lambda s: None` 之后 `im("...")` 既不判边、也不计站点）。
2. **表达式级还原，不再只认调用点**：新增 `_resolve_dynamic_expr(expr, aliases)`（表达式 -> 其指代的动态导入绑定）：裸 `import_module` / `__import__`、已收集的别名（链式赋值 `im2 = im` 原样返回二元组；模块别名赋值 `x = il` 原样返回一元组）、属性形 `il.import_module`、getattr 调用形；`_resolve_dynamic_call` 改为对调用 func 做表达式还原（返回二元组时取成员名）。赋值右值用同一函数判定（`_bind_assignment`）。
3. **getattr 形态分两档**：新增 `_resolve_getattr_dynamic`（只认裸 `getattr`，模块须是 importlib / builtins 原名或其一元组别名，成员须是 `"import_module"` / `"__import__"` 字符串字面量）——可判定 getattr 字面量走边规则；`_is_dynamic_import_call` 增加 getattr 分支：成员名是导入函数字面量（目标模块任意）或成员名非常量且目标确是 importlib / builtins（成员可能是导入函数）→ 是动态导入调用、按站点收口；成员名是字面量但不是导入函数（`getattr(importlib, "metadata")`）→ 不管。`getattr` 本身被别名时不在口径内（见已知局限）。
4. **三分法口径不变，只是“可判定”范围扩大**：可判定字面量（原名 / 导入别名 / 赋值别名 / getattr 形态还原后是 `import_module` / `__import__`，且首参是字符串字面量）→ 边规则；其余一切动态导入形态（非字面量、赋值别名非字面量、未解析的属性形、未解析的 getattr 形——字面量也不豁免）→ 站点白名单；与两者无关的调用 → 不管。站点检查“可判定字面量”的豁免条件随 `_resolve_dynamic_call` 自动同步（`_DynamicImportSiteVisitor` 不改逻辑，只改注释）。
5. **运行时门禁不动**：赋值与 getattr 不改变 `find_spec` 路径，子进程测试锁死三形态禁层边照常被拦截（exit 3）与同层赋值别名正常放行（exit 0）；`layering_runtime_guard.py` 一字未改。
6. **测试口径**：新测试 22 则——边规则×12（赋值别名字面量禁层×5、getattr 直接调用字面量禁层×2、允许层×1、第三方×1、相对字面量×1、重绑清除×1、getattr 非导入成员不管×1）、站点×3（赋值别名非字面量×1、getattr 成员名非常量×1、未解析 getattr 字面量按站点×1）、真实树×2（零违规、非字面量站点集合与白名单键精确相等）、运行时子进程×4（赋值别名 / getattr 直接调用 / 经 getattr 赋值各 1 拦截 + 同层赋值别名放行 1）、脚本入口×1。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_resolve_getattr_dynamic` + `_resolve_dynamic_expr` + `_DynamicImportAliasCollector`；`_collect_dynamic_import_aliases` 改顺序遍历（导入 + 赋值同一趟）；`_resolve_dynamic_call` 改表达式还原；`_is_dynamic_import_call` 增加 getattr 分支；模块 docstring 补赋值/getattr 段落；CLI 文案后缀 ADR-491/495 → ADR-491/496 |
| `tests/test_adr496_layering_assignment_getattr.py`（新） | 22 则：边规则×12、站点×3、真实树×2、运行时子进程×4、脚本入口×1 |
| `docs/decisions/496-layering-assignment-getattr-imports.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 496 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补赋值别名与 getattr 形态段落 |
| `AGENTS.md` §8 | 新增陷阱：赋值别名 / getattr 形态动态导入须按绑定还原判定 |

## 验证

- 目标测试：`tests/test_adr496_layering_assignment_getattr.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr492_layering_gate_ci.py` +
  `tests/test_adr493_layering_runtime_guard.py` +
  `tests/test_adr494_layering_dynamic_sites.py` +
  `tests/test_adr495_layering_alias_imports.py` **93 passed**
  （其中本轮新增 22 则）。
- 静态契约在改前 HEAD 上必红：`git stash push
  scripts/check_layering.py` 后，新测试文件 12 则行为测试失败
  （8 则边规则 + 3 则站点 + 1 则脚本入口），其余 10 则为“干净”
  断言与运行时门禁测试（运行时门禁本轮未改，通过是预期的）；恢复后
  22 则全过。
- 探针（/tmp，已删）：改前 10 种赋值 / getattr 形态全部 0 违规，改后
  逐一报且仅报 1 条；真实树赋值别名 / getattr 动态导入调用点 0 处；
  运行时子进程三形态禁层边 exit 3 被拦截、同层赋值别名 exit 0 放行。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491/496）”）；`python3
  scripts/layering_runtime_guard.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（496 行，0 行差异；编号 001–496 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr496.txt`）：**6789 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6767/0，+22 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 局部同名变量遮蔽别名时仍按别名判定：`def f(im): return im("...")`（`im` 是参数、不是赋值别名）会被当作动态导入——与门禁其余名字口径一致（裸 `import_module` 同样不区分局部定义）；生产代码无此写法，误报时改名即可。函数内局部 `import ... as` / 赋值绑定同样被收集（顺序遍历全文件），属同一口径。
- 解包赋值（`a, b = importlib.import_module, x`）、属性/下标目标（`self.im = ...`）、`for` / `with as` / 海象绑定不在口径内：出现时先扩口径再登记；今天全仓 0 处。
- `getattr` 本身被别名（`from builtins import getattr as g; g(importlib, "import_module")(...)`）不在口径内：`_resolve_getattr_dynamic` 只认裸 `getattr` 名；出现时先扩口径再登记；今天全仓 0 处。
- `__builtins__.__import__(...)` 是未解析的属性形：字面量也不豁免，按站点收口（宁可多报，不可静默漏过；ADR-495 同款）。
- `eval` / `exec` 拼导入字符串不在本门禁口径内：那是代码执行面，由 ott-script 安全检查（`ott_sdk/script_safety.py`）负责，不属分层门禁（ADR-494 同款局限）。
- 门禁仍只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则（ADR-492/493 同款局限）。
- 站点违规文案沿用 ADR-494 的通用表述（“首参不是字符串字面量”）：未解析属性形 / getattr 形字面量按站点收口时同样报此文案，含义是“目标不可判定”，不是字面量本身有问题。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→489→490→491→492→493→494→495→496；至此分层门禁的静态、字面量动态、运行时、站点白名单、别名还原、赋值/getattr 还原六层全部就位，动态导入判定三分法以测试锁死。
