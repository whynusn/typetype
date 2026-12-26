# ADR-498: 属性/下标目标动态导入口径扩展 — 分层门禁属性/下标盲区收口

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 绑定收集（属性目标 / 下标目标 + `getattr` 经属性绑定还原）+ 新测试 `tests/test_adr498_layering_attribute_subscript.py`；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-497（剩余绑定形态动态导入口径扩展；遗留链 478→497 已收口）。本轮收口 ADR-497 的已知局限：属性 / 下标目标（`self.im = importlib.import_module` 后 `self.im("backend.integration.x")`）不在调用形态口径内。

## 背景

ADR-497 的绑定收集只认单名目标与解包 / `for` / `with` / 海象绑定：

- 属性写法同时躲过两边：`self.im = importlib.import_module` 之后，`self.im("backend.integration.x")` 的调用 func 是属性形 `self.im`，成员名 `im` 不是导入函数名，名字还原无法判定；模块级 `holder.im = importlib.import_module`、函数内 `holder.im = importlib.import_module`、`self.imp = __import__`、`holder.im = il.import_module`（模块别名成员）、链式 `im2 = self.im` 同理。
- 下标写法也一样：`d["im"] = importlib.import_module` 之后，`d["im"] ("backend.integration.x")` 的调用 func 是下标形 `d["im"]`，既不是名字也不是可还原的属性形；`d["im"] = getattr(importlib, "import_module")` 同理。
- `getattr` 经属性绑定时也一样：`getattr(self, "im")("backend.integration.x")`（成员名是属性绑定名、不是导入函数名）与 `self.g(importlib, "import_module")("backend.integration.x")`（`self.g = getattr`，属性名 `g` 不是 `getattr`）都不在 `_resolve_getattr_dynamic` / `_is_getattr_func` 的口径内。

本轮先探针、再定方案，探针结论直接定了口径扩展的范围（/tmp 探针，已删）：

- **属性 / 下标盲区实测 8 处全漏**（合成树，`check_tree`）：类属性字面量禁层边×1（`__init__` 绑定、另一方法调用）、模块级属性×1、函数内属性×1、下标×1、`self` 上 `__import__`×1、getattr 经属性绑定×1、链式 `im2 = self.im`×1、模块别名成员属性×1，改前门禁全部 0 违规；对照组裸 `importlib.import_module("backend.integration.x")` 正常报 1 条边违规。属性 / 下标盲区是“下一轮顺手写出来就静默退化”，不是既有违规（真实树探针：全仓无属性 / 下标动态导入绑定调用点；`grep` 全仓无 `.im =` / `["im"] =` 形态的导入函数赋值）。
- **运行时门禁不受属性 / 下标形态影响**：子进程探针（装守卫 finder 后导入含类属性别名 / 下标别名 / getattr 经属性绑定 / 属性绑定 getattr 动态导入的模块）exit 3、`BLOCKED: presentation -> integration`；同层类属性别名 exit 0 正常导入——任何形态的动态导入在目标首次导入时都走 `find_spec`，绑定形态只改变函数的取得方式、不改变导入路径。嵌套属性基（`self.obj.im`）静态口径外，但运行时同样拦截（子进程 exit 3），运行时是静态的纵深补充。运行时门禁本轮一字未改。

## 决定

1. **属性 / 下标绑定进同一趟收集**：`_DynamicImportAliasCollector` 新增 `attr_bindings`（基名，属性名）与 `sub_bindings`（基名，常量键）两张表，与名字别名表同一趟源码顺序遍历。新增 `_bind_attribute_target`（基须是单名；嵌套属性基 `self.obj.im` 不在口径内）与 `_bind_subscript_target`（基须是单名、键须是字符串常量；键非常量时清掉该基的全部下标绑定），`_bind_target` 增加属性 / 下标分支（解包元组元素也可以是属性 / 下标目标，逐项递归同款）；`_bind_for_target` 与 `_bind_with_item` 的属性 / 下标目标与单名目标同款（单元素字面量 / 上下文表达式可还原时绑定）；`visit_AnnAssign` 改走 `_bind_target`（`self.im: T = importlib.import_module` 同款）。
2. **重绑清除语义与名字绑定一致**：`_bind_assignment` 在名字重绑时清掉该基的全部属性 / 下标绑定（`holder = Holder()` 之后旧对象上的绑定全部失效）；属性 / 下标被重绑为非导入值时只清该键（`self.im = lambda s: None`）；下标键非常量的赋值清掉该基的全部下标绑定（键不可见，沿用重绑清除口径）。`_clear_target` 改按目标形态精确清除（旧实现用 `ast.walk` 会把属性目标的基名当成被绑定的名字而清掉整基）。
3. **调用还原走同一张表**：`_resolve_dynamic_expr` 增加属性分支（基名 + 属性名查表，如 `self.im` / `self.g`）与下标分支（基名 + 常量键查表，如 `d["im"]`）；链式 `im2 = self.im` 经 `_bind_assignment` 的右值还原进名字绑定表。`_resolve_getattr_dynamic` 增加属性绑定分支：`getattr(self, "im")`（成员名是属性绑定名）按绑定表返回种类，`getattr(self, "g")`（`self.g` 绑定为 getattr 本身）返回 `"getattr"`。`_is_getattr_func` 同样认属性绑定形态的 getattr（`self.g`，属性名不叫 `getattr` 时查表判定）。
4. **未解析的下标形与未解析的属性形同款按站点收口**：`_is_dynamic_import_call` 增加下标分支——`d["import_module"] (...)` / `d["__import__"] (...)`（`d["import_module"]` 未绑定）即使首参是字面量也不豁免，按站点收口（宁可多报，不可静默漏过；ADR-495 同款）。未绑定的 `self.im(...)` / `d["im"] (...)` / `getattr(self, "im")(...)` 不是动态导入（成员名不是导入函数名），不管。
5. **三分法口径不变，只是“可判定”范围扩大**：可判定字面量（原名 / 导入别名 / 赋值别名 / 解包 / `for` / `with` / 海象绑定别名 / getattr 别名形态 / 属性 / 下标绑定形态还原后是 `import_module` / `__import__`，且首参是字符串字面量）→ 边规则；其余一切动态导入形态（非字面量、绑定别名非字面量、未解析的属性形、未解析的下标形、未解析的 getattr 形——字面量也不豁免）→ 站点白名单；与两者无关的调用 → 不管。`_collect_dynamic_import_aliases` 改为 `_collect_bindings`（返回 `_Bindings`：名字别名 + 属性绑定 + 下标绑定），`check_file` / `list_dynamic_import_sites` / `_DynamicImportSiteVisitor` / `_resolve_dynamic_call` / `_dynamic_import_literal` / `_is_dynamic_import_call` 全程透传三张表。模块 docstring 补 ADR-498 段落（ADR-497 段落的“仍不在口径内”改指 ADR-498）；CLI 文案后缀 ADR-491/497 → ADR-491/498。
6. **运行时门禁不动**：属性 / 下标形态不改变 `find_spec` 路径，子进程测试锁死五形态禁层边照常被拦截（exit 3，含静态口径外的嵌套属性基）与同层类属性别名正常放行（exit 0）；`layering_runtime_guard.py` 一字未改。
7. **测试口径**：新测试 36 则——边规则×12（类属性×1、模块级属性×1、函数内属性×1、`self` 上 `__import__`×1、模块别名成员属性×1、链式×1、for 属性目标×1、with 属性目标×1、下标×1、下标 getattr 成员×1、getattr 经属性绑定×1、属性绑定 getattr×1）、放行×10（允许层×1、第三方×1、属性重绑清除×1、下标重绑清除×1、基名重绑清除×1、非常量下标键清除×1、未绑定属性调用×1、未绑定 getattr 经属性×1、嵌套属性基×1、非常量下标调用×1）、站点×5（属性非字面量×1、下标非字面量×1、getattr 经属性非字面量×1、属性绑定 getattr 非常量成员×1、未解析下标字面量×1）、真实树×2（零违规、非字面量站点集合与白名单键精确相等）、运行时子进程×6（类属性 / 下标 / getattr 经属性 / 属性绑定 getattr / 嵌套属性基各 1 拦截 + 同层类属性别名放行 1）、脚本入口×1。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_Bindings` + `_collect_bindings`（替代 `_collect_dynamic_import_aliases`）、`attr_bindings` / `sub_bindings` 两张表、`_bind_attribute_target` / `_bind_subscript_target` / `_drop_base_bindings` / `_drop_sub_bindings`、`_clear_target` 按目标形态精确清除；`_resolve_dynamic_expr` 增加属性 / 下标分支、`_resolve_getattr_dynamic` 与 `_is_getattr_func` 增加属性绑定分支、`_is_dynamic_import_call` 增加未解析下标形分支；`_resolve_dynamic_call` / `_dynamic_import_literal` / `_DynamicImportSiteVisitor` / `list_dynamic_import_sites` / `check_file` 透传三张表；模块 docstring 补 ADR-498 段落；CLI 文案后缀 ADR-491/497 → ADR-491/498 |
| `tests/test_adr498_layering_attribute_subscript.py`（新） | 36 则：边规则×12、放行×10、站点×5、真实树×2、运行时子进程×6、脚本入口×1 |
| `docs/decisions/498-layering-attribute-subscript-imports.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 498 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补属性/下标形态段落 |
| `AGENTS.md` §8 | 新增陷阱：属性/下标目标动态导入须按绑定还原判定 |

## 验证

- 目标测试：`tests/test_adr498_layering_attribute_subscript.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr492_layering_gate_ci.py` +
  `tests/test_adr493_layering_runtime_guard.py` +
  `tests/test_adr494_layering_dynamic_sites.py` +
  `tests/test_adr495_layering_alias_imports.py` +
  `tests/test_adr496_layering_assignment_getattr.py` +
  `tests/test_adr497_layering_remaining_bindings.py` **161 passed**
  （其中本轮新增 36 则）。
- 静态契约在改前 HEAD 上必红：`git stash push
  scripts/check_layering.py` 后，新测试文件 18 则行为测试失败
  （12 则边规则 + 5 则站点 + 1 则脚本入口），其余
  18 则为“干净”断言、真实树断言与运行时门禁测试（运行时门禁本轮
  未改，通过是预期的）；恢复后 36 则全过。
- 探针（/tmp，已删）：改前 8 种属性 / 下标形态全部 0 违规，改后
  逐一报且仅报 1 条；真实树属性 / 下标形态动态导入调用点 0 处；
  运行时子进程五形态禁层边 exit 3 被拦截、同层类属性别名 exit 0 放行。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491/498）”）；`python3
  scripts/layering_runtime_guard.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（498 行，0 行差异；编号 001–498 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr498.txt`）：**6857 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6821/0，+36 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 嵌套属性基（`self.obj.im = importlib.import_module`）不在口径内：基是属性形不是单名，绑定表键是（基名，属性名）建不了——静态放行，但运行时门禁照常拦截（子进程 exit 3 锁死）；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- 下标调用键非常量（`d[k] ("backend.integration.x")`）不在口径内：键不可见，无法查表——静态放行；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- `getattr(<基>, <非常量>)("backend.integration.x")` 不在口径内：成员名不可见，可能是导入函数也可能是普通属性——静态放行（`getattr(importlib | builtins | 其别名, <非常量>)` 除外，ADR-496 同款按站点收口）；今天全仓 0 处。
- `getattr` 经其他模块属性取得（如 `mod.holder.im`）不在口径内：调用形不是名字 / 单名属性 / 常量下标可还原的调用；今天全仓 0 处。
- 收集仍是全文件单趟源码顺序（与名字别名同一近似口径）：不区分同名局部变量与跨类 `self`——`class A` 里绑的 `self.im` 会让 `class B` 里同名 `self.im(...)` 调用也被判定（误报时改名即可）；生产代码无此写法，见 ADR-495 已知局限。
- 局部同名变量遮蔽别名时仍按别名判定：`def f(im): return im("...")`（`im` 是参数、不是解包绑定）会被当作动态导入——与门禁其余名字口径一致（裸 `import_module` 同样不区分局部定义）；生产代码无此写法，误报时改名即可。函数内局部 `import … as` / 赋值 / 解包 / `for` / `with` / 海象 / 属性 / 下标绑定同样被收集（顺序遍历全文件），属同一口径。
- `eval` / `exec` 拼导入字符串不在本门禁口径内：那是代码执行面，由 ott-script 安全检查（`ott_sdk/script_safety.py`）负责，不属分层门禁（ADR-494 同款局限）。
- 门禁仍只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则（ADR-492/493 同款局限）。
- 站点违规文案沿用 ADR-494 的通用表述（“首参不是字符串字面量”）：未解析属性形 / 下标形 / getattr 形字面量按站点收口时同样报此文案，含义是“目标不可判定”，不是字面量本身有问题。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→489→490→491→492→493→494→495→496→497→498；至此分层门禁的静态、字面量动态、运行时、站点白名单、别名还原、赋值/getattr 还原、剩余绑定形态还原、属性/下标绑定还原八层全部就位，动态导入判定三分法以测试锁死。

## ARCHITECTURE.md 同步

- “分层门禁”节：补属性/下标形态段落（属性 / 下标绑定按（基名，属性名 / 常量键）建表还原；未解析下标形按站点收口；嵌套属性基与非常量下标键不在口径内，运行时门禁兜底）。
