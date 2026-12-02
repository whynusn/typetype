# ADR-502: 生产代码动态执行面门禁跨基名别名还原

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（跨基名别名还原）+ 新测试 `tests/test_adr502_cross_base_alias.py` + ADR-502 文档与索引；分层门禁、运行时门禁与生产代码、QML 一字未动
> 前置：ADR-501（动态执行面门禁剩余盲区已收口）。本轮收口该门禁留下的已知局限：跨基名不还原——分层门禁链 478→498 与执行面门禁 499→501 至此的最后一批可收口形态。

## 背景

ADR-500 把执行面锁死在名字 + 属性 / 下标绑定口径上，但属性 / 下标绑定只认绑定的那个基名：

- 跨基名不还原：`self.ev = eval` 的绑定只用于基名 `self` 的调用，`h.ev(...)`（`h = self`）不在口径内——绑定表按名字建，不做对象敏感的别名分析（ADR-498 同款名字口径的既定近似）。`d2 = d` 后 `d2["ev"] (...)`、`getattr(h, "ev") (...)`、`h.g(builtins, "eval") (...)`（`self.g = getattr`）、`b = __builtins__` 后链式 `ev = b["eval"]` 同理，全部藏身。
- 重绑语义同样缺失：`h = self` 后 `h.ev = eval` 落在 `h` 名下，`self.ev(...)` 不报；`h` 被重绑后旧绑定仍挂在 `h` 名下，`h.ev(...)` 的判定与对象实际归属脱节。

本轮先探针、再定方案，探针结论直接定了门禁的口径（/tmp 探针，已删）：

- **跨基名盲区实测 12 处全漏**（合成树，旧门禁）：属性调用 / 经别名绑定 / 下标调用 / 经别名绑定下标 / `getattr` 经别名基 / getattr 经别名取得 / 别名链 / 正向引用链绑定 / 链式 `__builtins__` 下标 / 常量键 getattr / 常量键下标 / 别名重绑后规范基绑定保留，全部 0 违规；新门禁逐一报且仅报 1 条（种类沿用既有编码：`attr:eval` / `subscript:eval` / `getattr-attr:eval` / `getattr-builtins:eval` / `eval`，不新增种类）。
- **种类精化 1 处**：`b = __builtins__` 后 `b["eval"] (...)` 旧门禁已报 1 条（未绑定下标字面量站点规则，种类 `subscript:eval`）；新门禁按 `__builtins__` 下标形判定，种类变为 `__builtins__['eval']`，仍是 1 条——别名还原后判定更精确，不是新增违规。
- **重绑语义实测**：`h = other` / `self = other` 之后 `h.ev(...)` 新旧门禁均为 0 条（旧基绑定随基名重绑清除）；`h.ev = eval` 后 `h = other`，`self.ev(...)` 旧 0 新 1（经别名绑定的属性落在规范基名下，重绑别名不影响它）；`other.ev = eval` 已绑时 `h = other` 后 `x.ev(...)`（`x = h` 在先）旧 0 新 0——指向被重绑名的别名被清掉，不错认新对象；`h = self; self = other; self.ev = eval` 后 `h.ev(...)` 旧 0 新 0——`self` 是方法参数（已绑定），重绑清掉旧别名，新绑定落在规范基 `other` 名下。
- **正向引用实测**：`h2 = h` 先于 `h = self` 时，`h2.ev = eval` 后 `self.ev(...)` 旧 0 新 1——指向无含义名的别名是正向引用，首次绑定时保留、链式还原；`a = b` + `b = a` 的别名环不死循环，`a.ev(...)` 新旧同为 0 条。
- **不管类实测**：`h = other` 后 `h.ev(...)`、`h.other(...)`（未绑定属性名）、`h = self.obj` 后 `h.ev(...)`（嵌套属性基右值不记别名）、`getattr(h, "other") (...)`（成员名未绑定）、`h = eval` 后 `h.ev(...)`（别名被重绑为执行函数本身）新旧门禁均为 0 条；链式 `ev2 = h.ev` 后 `ev2(...)` 新旧同为 1 条（ADR-500 同款名字链式回归）。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——跨基名别名还原不引入误报（真实树无属性 / 下标执行绑定可供还原），登记表不用动。

## 决定

1. **基别名表与规范基还原**：`_Bindings` 新增 `base_aliases`（别名 -> 规范基名）与 `bound_names`（本文件内曾被绑定过的名字：赋值 / 解包 / for / with / 海象目标、函数 / 类名、导入绑定、函数 / Lambda 参数）；`_resolve_base` 跟随别名链还原规范基（遇环停在环入口，不死循环）。属性 / 下标绑定（`_bind_attribute_target` / `_bind_subscript_target` / `_clear_target`）与调用判定（`_resolve_value` / `_is_getattr_expr` / `_resolve_getattr_call` / `_call_kind` 的属性 / 下标分支）一律先还原规范基再查表——绑定与调用双向走规范基。
2. **别名只认单名右值**：`_bind_name` 在右值是单名且未解析为危险种类 / builtins / getattr 时记别名（`h = self`、`h2 = h`、`d2 = d`）；右值是危险函数时名字本身是执行绑定、不再记别名；右值是 builtins 模块名时同样记别名（`b = __builtins__` 后 `b["eval"]` 按 `__builtins__` 下标形还原，`_resolve_value` / `_call_kind` 的下标分支对规范基 `__builtins__` 同款判定）；右值不是单名（属性 / 调用 / 字面量）时清除该名的旧别名。解包 / for / with / 海象目标经 `_bind_target` 同款记别名；`del` 经 `_clear_target` 同款清别名。
3. **重绑语义（`_had_binding` + `bound_names`）**：基名本身被重绑时清掉该基的全部属性 / 下标绑定（既有规则）；重绑前已有含义（曾被绑定过，或别名 / 执行绑定 / builtins / getattr 别名 / 名下属性 / 下标绑定任一在）时清掉指向该名的别名（`_drop_aliases_to`），重绑后新绑定落在新规范基名下；名下无含义时指向它的别名是先登记的正向引用、保留（首次绑定即获得含义，别名链继续经它还原）。函数 / Lambda 的参数名进 `bound_names`——方法内 `self` 被重绑即按“已有含义”处理，旧别名随之失效。
4. **不新增调用种类**：跨基名还原后的调用沿用既有种类编码（`attr:<种类>` / `subscript:<种类>` / `getattr-attr:<种类>` / `getattr-builtins:<种类>` / `__builtins__['<种类>']` / 裸名种类）；唯一变化是 `b = __builtins__` 后直接下标调用形的种类由站点规则的 `subscript:eval` 精化为 `__builtins__['eval']`——登记表键格式一字不动。
5. **登记制不变**：今天全仓仍只有 runner 的两处调用，登记表一字不动。
6. **CI 不用改**：`layering` job 已跑 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤。
7. **运行时门禁不动**：执行调用不走 `find_spec`，没有运行时形态可补；`layering_runtime_guard.py` 一字未改。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | `_Bindings` 新增 `base_aliases` + `bound_names` + `_resolve_base` + `_had_binding` / `_drop_aliases_to` + `_bind_name` 记 / 清别名与 `_clear_name` 同款 + `_bind_attribute_target` / `_bind_subscript_target` / `_clear_target` 基名规范化 + `_resolve_value` / `_is_getattr_expr` / `_resolve_getattr_call` / `_call_kind` 属性 / 下标分支基名规范化 + 收集器 `visit_FunctionDef` / `visit_Lambda` 记参数名 + CLI 与违规文案 ADR-501 → ADR-502 |
| `tests/test_adr502_cross_base_alias.py`（新） | 38 则：别名属性调用×6、别名下标调用×5、别名 getattr×5、重绑语义×8、不在口径内 / 不管×6、别名经其他绑定形态×5、真实树 / 登记表×2、脚本入口×1 |
| `docs/decisions/502-cross-base-alias.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 502 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：动态执行面段落补跨基名别名还原 |
| `AGENTS.md` §8 | 生产代码动态执行调用陷阱补跨基名别名还原口径 |

## 验证

- 目标测试：`tests/test_adr502_cross_base_alias.py` **38 passed**（其中本轮新增 38 则）；与 ADR-499/500/501 目标套件合跑 **157 passed**。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py` 后，新测试文件 23 则失败（15 则通过——全是“不管”类断言与真实树 / 登记表断言，旧门禁对新形态本就不报），恢复后 38 则全过。
- 探针（/tmp，已删）：跨基名盲区 12 处旧 0 新 1、种类精化 1 处旧 `subscript:eval` 新 `__builtins__['eval']`（仍 1 条）、重绑语义 6 处新旧一致（3 处 0 条 + 3 处 1 条，其中 `h = other` 后规范基绑定保留旧 0 新 1）、正向引用与别名环 2 处新旧一致（链绑定旧 0 新 1、环旧 0 新 0）；真实树新形态 0 处（登记表不用动）；`dialog.exec()` / `re.compile` / 未绑定 `obj.eval(...)` 全仓零误报（真实树检查 exit 0）。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-502）”）；`python3 scripts/check_layering.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（502 行，0 行差异；编号 001–502 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr502.txt`）：**7014 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6976/0，+38 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 嵌套属性基（`self.obj.ev`）、经其他模块属性取得的执行函数（`mod.holder.ev`）不在口径内；无运行时兜底（执行调用不走 `find_spec`），靠 code review 补位。
- `getattr(<基>, <非常量>)(...)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字时（`getattr(f(), "g")(builtins, "eval") (...)` 的三重嵌套目标形）不在口径内。
- 别名只认单名右值：`h = self.holder`（别名经属性取得）不在口径内；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。模块级自由名（从未被绑定即被读取，运行时 NameError）在重绑时不失效旧别名——异形代码，全文件单趟近似。
- 字符串常量表是全文件单趟（ADR-495 同款近似口径）：函数内局部常量在文件别处同名使用时同样按常量解析；字符串拼接 / 格式化 / 非常量表达式产生的键不在口径内。
- 分层门禁（`scripts/check_layering.py`）的跨基名仍不在口径内（ADR-498 同款名字口径的既定近似），是后续收口点。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），本门禁不重复判定；两表登记键各自独立。
