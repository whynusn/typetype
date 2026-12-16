# ADR-497: 剩余绑定形态动态导入口径扩展 — 分层门禁绑定盲区收口

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 绑定收集（解包赋值 / `for` 目标 / `with … as` 目标 / 海象绑定 + `getattr` 别名还原）+ 新测试 `tests/test_adr497_layering_remaining_bindings.py`；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-496（赋值别名与 getattr 形态动态导入口径扩展；遗留链 478→496 已收口）。本轮收口 ADR-496 的已知局限：解包赋值、`for` / `with as` / 海象绑定与 `getattr` 本身被别名不在调用形态口径内。

## 背景

ADR-496 的绑定收集只认单名赋值目标（`x = …` / `x: T = …` / 多目标 `a = b = …`）与裸 `getattr`：

- 解包写法同时躲过两边：`im, _ = importlib.import_module, None` 之后，`im("backend.integration.x")` 既不是导入别名（`_collect_dynamic_import_aliases` 只扫 Import 节点），也不是单名赋值（`visit_Assign` 只认 `ast.Name` 目标）；`[im] = […]`、嵌套解包 `(im, _x), _y = …`、星号解包 `im, *rest = …` / `*rest, im = …` 同理。
- `for` / `with` / 海象绑定也一样：`for im in [importlib.import_module]:`、`with importlib.import_module as im:`、`(im := importlib.import_module)` 三种绑定形态都不经过 `visit_Assign`，后续 `im("...")` 既不判边、也不计站点。
- `getattr` 本身被别名时也一样：`from builtins import getattr as g; g(importlib, "import_module")(...)` 的调用 func 是 `g(...)`，`_resolve_getattr_dynamic` 只认裸 `getattr` 名；`g = getattr` / `g = builtins.getattr` / `builtins.getattr(…)` / `b.getattr(…)`（`b` 为 builtins 模块别名）同理。

本轮先探针、再定方案，探针结论直接定了口径扩展的范围（/tmp 探针，已删）：

- **剩余绑定盲区实测 13 处全漏**（合成树，`check_tree`）：解包赋值字面量禁层边×4（元组 / 列表 / 嵌套 / 星号首位）、`for` 目标字面量禁层边×2（单名 / 元组目标）、`with as` 字面量禁层边×1、海象字面量禁层边×1、海象非字面量站点×1、getattr 别名字面量禁层边×3（`from … import … as g` / `g = getattr` / `builtins.getattr` 属性形）、getattr 别名非字面量站点×1，改前门禁全部 0 违规；对照组裸 `importlib.import_module("...")` 正常报 1 条边违规，普通 getattr 别名调用 `g(obj, "attr")` 正常 0 违规。剩余绑定盲区是“下一轮顺手写出来就静默退化”，不是既有违规（真实树探针：全仓无解包 / `for` / `with` / 海象动态导入绑定与 getattr 别名调用点；`getattr(` 现有用例的成员名全是普通属性名）。
- **属性 / 下标目标实测仍漏，但不在本轮口径内**：`self.im = importlib.import_module` 之后 `self.im("...")` 的调用 func 是属性形 `self.im`，成员名 `im` 不是导入函数名，名字还原无法判定——对象敏感的归属分析超出静态名字门禁的范围，见已知局限。
- **运行时门禁不受剩余绑定形态影响**：子进程探针（装守卫 finder 后导入含解包别名 / `for` 别名 / 海象别名 / getattr 别名动态导入的模块）exit 3、`BLOCKED: presentation -> integration`；同层解包别名 exit 0 正常导入——任何形态的动态导入在目标首次导入时都走 `find_spec`，绑定形态只改变函数的取得方式、不改变导入路径。`with … as` 形态在运行时无法以导入函数作上下文管理器执行（`import_module` 没有 `__enter__`），只由静态门禁覆盖。运行时门禁本轮一字未改。

## 决定

1. **绑定目标改按通用目标递归**：新增 `_bind_target(target, value)`（`_DynamicImportAliasCollector` 方法）替代 `visit_Assign` 里只认单名目标的分支。单名目标按右值还原绑定；元组 / 列表目标在右值是等长元组 / 列表字面量时逐项递归绑定（嵌套解包同款）；含一个星号目标时前段从左对齐、后段从右对齐、星号本身清空（星号绑到中间一段列表，不可还原为动态导入）；右值不是元组 / 列表字面量、长度不等时清空目标内全部名字（重绑清除口径，与 `im = lambda s: None` 同款）。属性 / 下标目标不在口径内（不动绑定，调用形本身也不可还原）。
2. **`for` / `with` / 海象绑定进同一趟收集**：新增 `visit_For` / `visit_AsyncFor`（`_bind_for_target`：可迭代对象是元组 / 列表字面量时按位置绑定——单名目标只认单元素可迭代对象，元组 / 列表目标要求每个元素都是等长元组 / 列表字面量、按首个元素逐项绑定；其余形态清空目标内名字）、`visit_With` / `visit_AsyncWith`（`_bind_with_item`：单名目标按上下文表达式还原，元组 / 列表目标复用 `_bind_target` 的解包规则，其余清空）与 `visit_NamedExpr`（海象按右值还原绑定）。三者都在 `generic_visit` 之前绑定，与 `visit_Assign` 同款顺序（后绑覆盖先绑）。
3. **`getattr` 本身按绑定还原**：`getattr` 以 `("builtins", "getattr")` 登记进同一张别名表——`visit_ImportFrom` 认 `from builtins import getattr [as g]`；`_resolve_dynamic_expr` 认裸名 `getattr` 与 `builtins.getattr` / `b.getattr` 属性形（`b` 为 builtins 一元组别名），于是 `g = getattr` / `g = builtins.getattr` / 链式 `g2 = g` 走同一条赋值绑定路径。新增 `_is_getattr_func`（裸名 / 别名 / `builtins.getattr` / `b.getattr` 属性形），`_resolve_getattr_dynamic` 与 `_is_dynamic_import_call` 的 getattr 分支共用它。
4. **`getattr` 绑定绝不充当边种类**：`_resolve_dynamic_call` 增加 `binding[1] in ("import_module", "__import__")` 守卫——`g(obj, "attr")` / `g(importlib, "metadata")` 等普通 getattr 别名调用不再被当作动态导入（`_resolve_dynamic_expr` 返回 `("builtins", "getattr")` 只供 getattr 形态还原与赋值绑定，不进边规则与站点检查）。
5. **三分法口径不变，只是“可判定”范围扩大**：可判定字面量（原名 / 导入别名 / 赋值别名 / 解包 / `for` / `with` / 海象绑定别名 / getattr 别名形态还原后是 `import_module` / `__import__`，且首参是字符串字面量）→ 边规则；其余一切动态导入形态（非字面量、绑定别名非字面量、未解析的属性形、未解析的 getattr 形——字面量也不豁免）→ 站点白名单；与两者无关的调用 → 不管。站点检查“可判定字面量”的豁免条件随 `_resolve_dynamic_call` 自动同步（`_DynamicImportSiteVisitor` 不改逻辑，只改注释）。模块 docstring 补 ADR-497 段落；CLI 文案后缀 ADR-491/496 → ADR-491/497。
6. **运行时门禁不动**：剩余绑定形态不改变 `find_spec` 路径，子进程测试锁死四形态禁层边照常被拦截（exit 3）与同层解包别名正常放行（exit 0）；`layering_runtime_guard.py` 一字未改。
7. **测试口径**：新测试 32 则——边规则×15（解包字面量禁层边×5、for 目标字面量禁层边×2、with as 字面量禁层边×1、海象字面量禁层边×2、getattr 别名字面量禁层边×5）、放行×5（允许层×1、第三方×1、解包重绑清除×1、for 不可见可迭代对象清空×1、getattr 别名普通调用不管×1）、站点×4（解包 / for / 海象 / getattr 别名非字面量各×1）、真实树×2（零违规、非字面量站点集合与白名单键精确相等）、运行时子进程×5（解包 / for / 海象 / getattr 别名各 1 拦截 + 同层解包别名放行 1）、脚本入口×1。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_is_getattr_func` + `_bind_target` / `_clear_target` / `_bind_for_target` / `_bind_with_item` + `visit_For` / `visit_AsyncFor` / `visit_With` / `visit_AsyncWith` / `visit_NamedExpr`；`visit_ImportFrom` 登记 `builtins.getattr`；`_resolve_dynamic_expr` 认裸名 `getattr` 与 `builtins.getattr` 属性形；`_resolve_getattr_dynamic` 与 `_is_dynamic_import_call` 的 getattr 分支共用 `_is_getattr_func`；`_resolve_dynamic_call` 增加边种类守卫；模块 docstring 补 ADR-497 段落；CLI 文案后缀 ADR-491/496 → ADR-491/497 |
| `tests/test_adr497_layering_remaining_bindings.py`（新） | 32 则：边规则×15、放行×5、站点×4、真实树×2、运行时子进程×5、脚本入口×1 |
| `docs/decisions/497-layering-remaining-binding-forms.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 497 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补剩余绑定形态段落 |
| `AGENTS.md` §8 | 新增陷阱：解包 / for / with / 海象绑定与 getattr 别名形态动态导入须按绑定还原判定 |

## 验证

- 目标测试：`tests/test_adr497_layering_remaining_bindings.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr492_layering_gate_ci.py` +
  `tests/test_adr493_layering_runtime_guard.py` +
  `tests/test_adr494_layering_dynamic_sites.py` +
  `tests/test_adr495_layering_alias_imports.py` +
  `tests/test_adr496_layering_assignment_getattr.py` **125 passed**
  （其中本轮新增 32 则）。
- 静态契约在改前 HEAD 上必红：`git stash push
  scripts/check_layering.py` 后，新测试文件 22 则行为测试失败
  （15 则边规则 + 4 则站点 + 2 则清除语义 + 1 则脚本入口），其余
  10 则为“干净”断言、真实树断言与运行时门禁测试（运行时门禁本轮
  未改，通过是预期的）；恢复后 32 则全过。
- 探针（/tmp，已删）：改前 13 种剩余绑定形态全部 0 违规，改后
  逐一报且仅报 1 条；真实树剩余绑定形态动态导入调用点 0 处；
  运行时子进程四形态禁层边 exit 3 被拦截、同层解包别名 exit 0 放行。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491/497）”）；`python3
  scripts/layering_runtime_guard.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（497 行，0 行差异；编号 001–497 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr497.txt`）：**6821 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6789/0，+32 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 属性 / 下标目标（`self.im = importlib.import_module` / `d["im"] = …`）仍不在口径内：调用形 `self.im(…)` / 经 `d["im"]` 取出后的调用不是名字可还原的调用，对象敏感的归属分析超出静态名字门禁的范围；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- 局部同名变量遮蔽别名时仍按别名判定：`def f(im): return im("...")`（`im` 是参数、不是解包绑定）会被当作动态导入——与门禁其余名字口径一致（裸 `import_module` 同样不区分局部定义）；生产代码无此写法，误报时改名即可。函数内局部 `import … as` / 赋值 / 解包 / `for` / `with` / 海象绑定同样被收集（顺序遍历全文件），属同一口径。
- `for` 目标绑定只认元组 / 列表字面量可迭代对象：`for im in (importlib.import_module,)`（单元素元组）与 `for im, _x in [(…, …)]`（元素全为等长元组 / 列表）按首个元素绑定；元素形态不一或可迭代对象不可见时清空——宁可漏判为“不是动态导入”，不可把未知元素误判为动态导入；出现时先扩口径再登记；今天全仓 0 处。
- `with … as` 绑定只认上下文表达式可还原的形态：`with importlib.import_module as im:` 等静态可还原的绑定才登记；上下文是调用返回值等不可还原形态时清空；今天全仓 0 处。
- `getattr` 别名链只认一元组 builtins 模块别名：`b.getattr` 要求 `b` 是 `import builtins as b` 的一元组绑定；`getattr` 经其他模块属性取得（如 `x.builtins.getattr`）不在口径内；今天全仓 0 处。
- `__builtins__.__import__(...)` 是未解析的属性形：字面量也不豁免，按站点收口（宁可多报，不可静默漏过；ADR-495 同款）。
- `eval` / `exec` 拼导入字符串不在本门禁口径内：那是代码执行面，由 ott-script 安全检查（`ott_sdk/script_safety.py`）负责，不属分层门禁（ADR-494 同款局限）。
- 门禁仍只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则（ADR-492/493 同款局限）。
- 站点违规文案沿用 ADR-494 的通用表述（“首参不是字符串字面量”）：未解析属性形 / getattr 形字面量按站点收口时同样报此文案，含义是“目标不可判定”，不是字面量本身有问题。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→489→490→491→492→493→494→495→496→497；至此分层门禁的静态、字面量动态、运行时、站点白名单、别名还原、赋值/getattr 还原、剩余绑定形态还原七层全部就位，动态导入判定三分法以测试锁死。

## ARCHITECTURE.md 同步

- “分层门禁”节：补剩余绑定形态段落（解包 / `for` / `with` / 海象绑定与 `getattr` 别名按绑定还原判定；属性 / 下标目标仍不在口径内）。
