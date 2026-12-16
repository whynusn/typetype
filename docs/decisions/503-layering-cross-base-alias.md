# ADR-503: 分层门禁跨基名别名还原

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（跨基名别名还原）+ `scripts/check_dynamic_exec.py` 文档行同步 + 新测试 `tests/test_adr503_layering_cross_base_alias.py` + ADR-503 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-502（执行面门禁跨基名别名还原）。本轮把 ADR-502 的基别名还原搬到分层门禁，收口 ADR-502 留下的后续收口点：分层门禁的跨基名仍不在口径内（ADR-498 同款名字口径的既定近似）。

## 背景

ADR-498 把分层门禁锁死在名字 + 属性 / 下标绑定口径上，但属性 / 下标绑定只认绑定的那个基名：

- 跨基名不还原：`self.im = importlib.import_module` 的绑定只用于基名 `self` 的调用，`h.im(...)`（`h = self`）不在口径内——绑定表按名字建，不做对象敏感的别名分析（ADR-498 同款名字口径的既定近似）。`d2 = d` 后 `d2["im"] (...)`、`getattr(h, "im") (...)`、`h.g(importlib, "import_module") (...)`（`self.g = getattr`）同理，全部藏身。
- 重绑语义同样缺失：`h = self` 后 `h.im = importlib.import_module` 落在 `h` 名下，`self.im(...)` 不报；`h` 被重绑后旧绑定仍挂在 `h` 名下，`h.im(...)` 的判定与对象实际归属脱节。
- 模块别名下标形也不精确：`b = builtins` 后 `b["__import__"] (...)` 走未解析下标形站点收口（须登记），而不是按模块属性形走边规则——目标其实可见，只是写法绕了一层。

本轮先探针、再定方案，探针结论直接定了门禁的口径（/tmp/adr503_probe，已删）：

- **跨基名盲区实测 10 处全漏**（合成树，旧门禁）：属性调用 / 经别名绑定 / 下标调用 / 经别名绑定下标 / `getattr` 经别名基 / getattr 经别名取得 / 别名链 / 正向引用链绑定 / 别名重绑后规范基绑定保留 / getattr 经别名链取得，全部 0 违规（边与站点双双静默）；新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **种类精化 1 处**：`b = builtins` 后 `b["__import__"] (...)` 旧门禁报 1 条站点违规（未解析下标形收口），新门禁按模块属性形判定、报 1 条边违规——目标可见后判定更精确，不是新增违规。
- **重绑语义实测**：`h = other` / `self = other` 之后 `h.im(...)` 新旧门禁均为 0 条（旧基绑定随基名重绑清除）；`h.im = …` 后 `h = other`，`self.im(...)` 旧 0 新 1（经别名绑定的属性落在规范基名下，重绑别名不影响它）；`other.im = …` 已绑时 `h = other` 后 `x.im(...)`（`x = h` 在先）旧 0 新 0——指向被重绑名的别名被清掉，不错认新对象；`h = self; self = other; self.im = …` 后 `h.im(...)` 旧 0 新 0——`self` 是方法参数（已绑定），重绑清掉旧别名，新绑定落在规范基 `other` 名下。
- **正向引用实测**：`h2 = h` 先于 `h = self` 时，`h2.im = …` 后 `self.im(...)` 旧 0 新 1——指向无含义名的别名是正向引用，首次绑定时保留、链式还原；`a = b` + `b = a` 的别名环不死循环，`a.im(...)` 新旧同为 0 条。
- **不管类实测**：`h = other` 后 `h.im(...)`、`h.other(...)`（未绑定属性名）、`h = self.obj` 后 `h.im(...)`（嵌套属性基右值不记别名）、`getattr(h, "other") (...)`（成员名未绑定）新旧门禁均为 0 条；链式 `im2 = h.im` 后 `im2(...)` 新旧同为 1 条（ADR-498 同款名字链式回归）。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——跨基名别名还原不引入误报（真实树无属性 / 下标动态导入绑定可供还原），登记表不用动；非字面量站点集合与白名单键精确相等。
- **getattr 经下标绑定取得实测**：`d["g"] = getattr` 后 `d["g"] (importlib, "import_module") (...)` 旧门禁 0 违规（连站点都不报——`_is_getattr_func` 没有下标分支，是 ADR-498 的遗留盲区），新门禁报 1 条边违规；经基别名（`d2 = d`）与经属性绑定成员名（`d["g"] (self, "im")`）同款旧 0 新 1；成员名非常量形（`d["g"] (importlib, name) (...)`）旧 0 新 1 条站点违规。

## 决定

1. **基别名表与规范基还原**：`_Bindings` 新增 `base_aliases`（别名 -> 规范基名）与 `bound_names`（本文件内曾被绑定过的名字：赋值 / 解包 / for / with / 海象目标、函数 / 类名、导入绑定、函数 / Lambda 参数）；`_resolve_base` 跟随别名链还原规范基（遇环停在环入口，不死循环）。属性 / 下标绑定（`_bind_attribute_target` / `_bind_subscript_target` / `_clear_target`）与调用判定（`_resolve_dynamic_expr` / `_is_getattr_func` / `_resolve_getattr_dynamic` / `_resolve_dynamic_call` / `_is_dynamic_import_call` 的属性 / 下标 / getattr 分支）一律先还原规范基再查表——绑定与调用双向走规范基。
2. **别名只认单名右值**：`_bind_assignment` 在右值是单名且未解析为动态导入绑定时记别名（`h = self`、`h2 = h`、`d2 = d`）；右值解析为动态导入绑定时名字本身是导入绑定、不再记别名（`im = importlib.import_module`）；右值不是单名（属性 / 调用 / 字面量）时清除该名的旧别名。解包 / for / with / 海象目标经 `_bind_target` 同款记别名；`del` 经 `_clear_target` 同款清别名。
3. **重绑语义（`_had_binding` + `bound_names`）**：基名本身被重绑时清掉该基的全部属性 / 下标绑定（既有规则）；重绑前已有含义（曾被绑定过，或别名 / 名下属性 / 下标绑定任一在）时清掉指向该名的别名（`_drop_aliases_to`），重绑后新绑定落在新规范基名下；名下无含义时指向它的别名是先登记的正向引用、保留（首次绑定即获得含义，别名链继续经它还原）。函数 / Lambda 的参数名进 `bound_names`——方法内 `self` 被重绑即按“已有含义”处理，旧别名随之失效。函数 / 类定义同名遮蔽导入别名（`_clear_name`，ADR-502 同款）。
4. **模块别名下标形**：`_resolve_dynamic_expr` 的下标分支在绑定表未命中时，若基名还原后是 importlib / builtins 原名或其一元组模块别名、且键是对应的导入函数名（`import_module` / `__import__`），按模块属性形判定（边规则）；未绑定的普通下标形（`d["import_module"]`）仍按站点收口。
5. **getattr 经下标绑定取得**：`_is_getattr_func` 新增下标分支（ADR-500 同款）：`d["g"] = getattr` 后 `d["g"] (…)` 同样认（基名先还原为规范基）；`_resolve_getattr_dynamic` 与 `_is_dynamic_import_call` 的 getattr 分支贯通 `sub_bindings`——可判定字面量走边规则，成员名非常量走站点白名单。旧门禁对此形态连站点都不报，本轮补上。
6. **不新增违规种类**：跨基名还原后的调用沿用既有三分法（可判定字面量 → 边规则；其余 → 站点白名单）；唯一变化是模块别名下标形由站点违规精化为边违规——登记表键格式一字不动。
7. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
8. **CI 不用改**：`layering` job 已跑 `scripts/check_layering.py`（ADR-492），口径扩展不新增步骤。
9. **运行时门禁不动**：`layering_runtime_guard.py` 一字未改——任何形态的动态导入在目标首次导入时都走 `find_spec`，跨基名别名形态照常拦截（本轮以子进程测试锁死）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | `_Bindings` 新增 `base_aliases` + `bound_names` + `_resolve_base` + `_arg_names` + `_had_binding` / `_drop_aliases_to` / `_clear_name` + `_bind_assignment` 记 / 清别名 + `_bind_attribute_target` / `_bind_subscript_target` / `_clear_target` 基名规范化 + `_resolve_dynamic_expr` / `_is_getattr_func` / `_resolve_getattr_dynamic` / `_resolve_dynamic_call` / `_dynamic_import_literal` / `_is_dynamic_import_call` / `_DynamicImportSiteVisitor` 基别名贯通 + 模块别名下标形 + `_is_getattr_func` 下标分支（getattr 经下标绑定取得，ADR-500 同款） + 收集器 `visit_FunctionDef` / `visit_Lambda` / `visit_ClassDef` / `visit_Delete` + CLI 与违规文案 ADR-491/498 → ADR-491/503 |
| `scripts/check_dynamic_exec.py` | 仅文档行：已知局限里“分层门禁跨基名仍不在口径内，是后续收口点”改为“已由 ADR-503 收口” |
| `tests/test_adr503_layering_cross_base_alias.py`（新） | 45 则：别名属性调用×6、别名下标调用×4、别名 getattr×8（含下标 getattr×4）、重绑语义×8、不在口径内 / 不管×6、别名经其他绑定形态×5、站点白名单×3、真实树 / 登记表×2、运行时门禁×2、脚本入口×1 |
| `docs/decisions/503-layering-cross-base-alias.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 503 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：属性 / 下标段落补跨基名别名还原 |
| `AGENTS.md` §8 | 属性 / 下标目标动态导入陷阱补跨基名别名还原口径 |

## 验证

- 目标测试：`tests/test_adr503_layering_cross_base_alias.py` **45 passed**（其中本轮新增 45 则）；与 ADR-491–502 门禁套件合跑 **363 passed**（318 + 45）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py scripts/check_dynamic_exec.py` 后，新测试文件 27 则失败（18 则通过——全是“不管”类断言、站点类断言与真实树 / 登记表断言，旧门禁对新形态本就不报或已按站点报），恢复后 45 则全过。
- 探针（/tmp/adr503_probe，已删）：跨基名盲区 10 处旧 0 新 1、模块别名下标形 1 处旧站点新边（仍 1 条）、getattr 经下标绑定取得 3 处旧 0 新 1（边）+ 成员名非常量形 1 处旧 0 新 1（站点）、重绑语义 4 处新旧一致（均为 0 条）、不管类 2 处新旧一致（均为 0 条）；真实树新形态 0 处（登记表不用动）；非字面量站点集合与白名单键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/503）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（仅文档行改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（503 行，0 行差异；编号 001–503 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr503.txt`）：**7059 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 7014/0，+45 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）不在口径内；运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- `getattr(<基>, <非常量>)(...)`（成员名不是字符串字面量）不在口径内；`getattr` 外层调用的目标不是名字时（`getattr(f(), "g")(importlib, "import_module") (...)` 的三重嵌套目标形）不在口径内。
- 别名只认单名右值：`h = self.holder`（别名经属性取得）不在口径内；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。模块级自由名（从未被绑定即被读取，运行时 NameError）在重绑时不失效旧别名——异形代码，全文件单趟近似。
- `__builtins__` 下标 / 属性形（`__builtins__["__import__"] (...)` / `__builtins__.__import__(...)`）不在口径内：分层门禁从未认 `__builtins__` 为 builtins 模块名（执行面 ADR-499 起即认）；此类调用走未解析下标形 / 属性形站点收口（字面量也不豁免），不静默漏过。
- 字符串常量传播后的非常量下标键 / getattr 成员名（`d[k] (...)` / `getattr(builtins, k) (...)`，`k = "import_module"`）不在口径内：分层门禁无常量表（ADR-501 的执行面口径未搬运）；此类调用走未解析形态站点收口。
- 下标绑定仍只认字符串常量键（ADR-498 同款）；`d["g"] = getattr` 后 `d["g"] (importlib, "import_module") (...)`（getattr 经下标取得）已由本轮收口（ADR-500 同款）。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），本门禁不重复判定；两表登记键各自独立。
