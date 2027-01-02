# ADR-500: 生产代码动态执行面门禁口径扩展 — 属性/下标目标与 getattr 经属性取得盲区收口 + 参数遮蔽误报修正

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（属性 / 下标绑定还原 + getattr 经属性取得 + 参数遮蔽）+ 新测试 `tests/test_adr500_dynamic_exec_attr_subscript.py` + ADR-500 文档与索引；分层门禁、运行时门禁与生产代码、QML 一字未动
> 前置：ADR-499（动态执行面门禁已收口）。本轮收口该门禁留下的已知局限：属性 / 下标目标绑定、`getattr` 经属性取得与 Lambda / 函数参数遮蔽误报——分层门禁 ADR-498 已用同款口径收口导入面的属性 / 下标盲区，本轮把同一套绑定表搬到执行面。

## 背景

ADR-499 把执行面锁死在名字口径上，但三形态执行调用完全可以藏在属性与下标后面：

- 属性 / 下标目标绑定不在口径内：`self.ev = eval` 后 `self.ev(...)`、`d["ev"] = eval` 后 `d["ev"] (...)`——绑定收集只认名字目标，属性 / 下标目标既不建表、调用时也不还原；`getattr(self, "ev") (...)`（成员名是属性绑定名）与 `self.g(builtins, "eval") (...)`（`self.g = getattr`，getattr 经属性取得）同理。
- 参数遮蔽是反向误报：`lambda eval: eval(...)` / `def f(eval): return eval(...)` 调的是参数、不是 builtin，旧门禁照报——收集是全文件单趟，不区分同名局部变量（ADR-495 同款近似口径）。
- 真实树今天 0 处：探针前先 grep 全仓——`["eval"/"exec"/"compile"] (...)` 调用 0 处、参数名 `eval` / `exec` / `compile` 的函数 / Lambda 0 处、属性绑定执行形态 0 处。执行面盲区与 ADR-499 同款，是“下一轮顺手写出来就静默退化”，不是既有违规。

本轮先探针、再定方案，探针结论直接定了门禁的口径（/tmp 探针，已删）：

- **执行面盲区实测 11 处全漏**（合成树，旧门禁）：`self.ev(...)` / `self.ex(...)` / `self.cp(...)` / `self.g(builtins, "eval") (...)` / 链式 `ev2 = h.ev` 后 `ev2(...)` / `getattr(h, "ev") (...)` / `d["ev"] (...)` / `d["ex"] (...)` / `d["g"] (builtins, "compile") (...)` / 未绑定 `d["eval"] (...)` / `ev = __builtins__["exec"]` 后 `ev(...)`，改前门禁只报 2 条（两处参数遮蔽误报），11 处盲区全部 0 违规；新门禁报 9 条——链式 `ev2 = h.ev` 与 `getattr(h, "ev") (...)` 两处仍不在口径内：绑定按基名建表，`__init__` 里绑的是 `self`、调用处用的是另一基名 `h`，跨基名不还原（ADR-498 同款名字口径的既定近似，见“已知局限”）。
- **参数遮蔽误报实测 2 处**：`lambda eval: eval(...)` 与 `def f(eval): return eval(...)`，旧门禁各报 1 条；新门禁放行，且 Lambda 之后的 `eval(...)` 仍报（遮蔽是作用域内的，不是全文件清掉）。
- **真实树执行面仍恰好 2 处**：新门禁在真实树上 exit 0——属性 / 下标 / 参数遮蔽三类新形态全仓 0 处，登记表不用动。
- **未绑定属性形不管是有意的**：`obj.eval(...)` 不报——属性名是方法名（`dialog.exec()` 同款），只有绑定过的属性名才按执行面判定；这与分层门禁 ADR-498 的未解析属性形按站点收口不同，原因是 Qt 的 `dialog.exec()` 在真实树里大量存在，属性形一律报会直接炸掉真实树。未绑定的下标字面量形 `d["eval"] (...)` 则按站点收口——字典键是数据不是方法名，键恰好是危险名又被调用，值得登记。

## 决定

1. **属性 / 下标绑定表与分层门禁 ADR-498 同款**：`_Bindings` 新增 `attr_bindings`（基名，属性名）与 `sub_bindings`（基名，常量键），值是危险种类 / `"builtins"` / `"getattr"`；`_bind_attribute_target` / `_bind_subscript_target`（基须是单名；下标键非常量时清掉该基的全部下标绑定；右值可还原时登记、否则只清该键）；`_bind_name` 与 `_clear_name` 在名字被重绑时清掉该基的全部属性 / 下标绑定（基名本身被重绑，旧对象上的绑定失效）。
2. **调用还原与名字别名同一规则**：`self.ev(...)`（种类 `"attr:eval"` 等）/ `d["ev"] (...)`（种类 `"subscript:eval"` 等）/ 链式 `ev2 = self.ev` / `ev2 = d["ev"]` 经 `_resolve_value` 的属性 / 下标分支还原；`getattr(self, "ev") (...)`（成员名是属性绑定名，种类 `"getattr-attr:eval"`）与 `self.g(builtins, "eval") (...)` / `d["g"] (builtins, "exec") (...)`（getattr 经属性 / 下标取得，种类仍是 `"getattr-builtins:eval"`）经 `_resolve_getattr_call` 的属性 / 下标分支还原；未绑定的下标字面量形 `d["eval"] (...)` 报 `"subscript:eval"`（站点收口，须登记）。
3. **`_resolve_value` 补属性 / 下标分支**：属性形先查属性绑定表、再走 builtins 属性规则；下标形先查下标绑定表、再认 `__builtins__` 危险键——`ev = __builtins__["exec"]` 后 `ev(...)` 由此收口（ADR-499 的漏网：右值下标形此前不还原）。`getattr(builtins, "getattr")` 的返回值是 getattr 本身，`_resolve_getattr_call` 对成员名 `"getattr"` 同样返回 `"getattr"`，`g2 = getattr(builtins, "getattr")` 后 `g2(builtins, "exec") (...)` 由此收口；只取 getattr 不执行的调用（`getattr(builtins, "getattr")(builtins, "eval")`）仍不管。
4. **参数遮蔽只作用于裸名调用**：访问器维护 `_shadows` 栈——进入 Lambda / 函数定义时压入其参数名集，离开时弹出；裸名调用的被调名字在栈内任一集合中时不报。遮蔽不作用于属性 / 下标绑定——方法内 `self.ev(...)` 的基名 `self` 本身就是参数，遮蔽若作用于属性基会使该形态整体失效（ADR-495 同款近似口径的显式取舍，测试锁死）。
5. **`for` 目标按 ADR-498 同款 `_bind_for_target`**：单名 / 属性 / 下标目标只认单元素字面量可迭代对象；元组 / 列表目标在每个元素都是等长元组 / 列表字面量时按首个元素逐项绑定；其余形态清空目标内全部名字。`with … as` / 海象目标经 `_bind_target` 的属性 / 下标分派自然覆盖。
6. **登记制不变**：调用种类按形态编码（裸名 / 别名还原后是 `"eval"` | `"exec"` | `"compile"`；builtins 属性形是 `"builtins.eval"` 等；属性绑定形是 `"attr:eval"` 等；下标绑定 / 未绑定下标字面量形是 `"subscript:eval"` 等；getattr 即时调用形是 `"getattr-builtins:eval"`（经 builtins 解析）或 `"getattr-attr:eval"`（经属性绑定解析）；`__builtins__` 下标形是 `"__builtins__['eval']"` 等）。今天全仓仍只有 runner 的两处调用，登记表一字不动。
7. **CI 不用改**：`layering` job 已跑 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤。
8. **运行时门禁不动**：执行调用不走 `find_spec`，没有运行时形态可补；`layering_runtime_guard.py` 一字未改。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | `_Bindings` 新增 `attr_bindings` / `sub_bindings` + `_is_getattr_expr`（getattr 原名 / 别名 / 属性形 / 下标形）+ `_resolve_getattr_call` 改返回（种类，解析路径）并认属性绑定成员与 `"getattr"` 成员 + `_resolve_value` 补属性 / 下标分支 + 收集器新增 `_drop_base_bindings` / `_drop_sub_bindings` / `_bind_attribute_target` / `_bind_subscript_target` / `_bind_for_target`（ADR-498 同款）+ 访问器新增参数遮蔽栈与 `_call_kind` 属性 / 下标 / getattr-attr 分支 + CLI 与违规文案 ADR-499 → ADR-500 |
| `tests/test_adr500_dynamic_exec_attr_subscript.py`（新） | 44 则：属性绑定×14、getattr 经属性取得×6、下标绑定×13、参数遮蔽×8、真实树 / 登记表×2、脚本入口×1 |
| `docs/decisions/500-dynamic-exec-attr-subscript.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 500 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：动态执行面段落补属性 / 下标绑定与参数遮蔽 |
| `AGENTS.md` §8 | 生产代码动态执行调用陷阱补属性 / 下标绑定与参数遮蔽口径 |

## 验证

- 目标测试：`tests/test_adr500_dynamic_exec_attr_subscript.py` **44 passed**（其中本轮新增 44 则）；与 ADR-499 目标套件合跑 **79 passed**。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py` 后，新测试文件 29 则失败（15 则通过——全是“不管”类断言，旧门禁对新形态本就不报；参数遮蔽两则误报在旧脚本上报违规），恢复后 44 则全过。
- 探针（/tmp，已删）：11 种属性 / 下标形态旧门禁全部 0 违规、新门禁报 9 条（链式 `ev2 = h.ev` 与 `getattr(h, "ev") (...)` 两处跨基名不在口径内，ADR-498 同款名字近似）；参数遮蔽 2 处误报旧报新放行、Lambda 之后同名调用仍报；真实树新形态 0 处（登记表不用动）；`dialog.exec()` / `re.compile` / 未绑定 `obj.eval(...)` 全仓零误报（真实树检查 exit 0）。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-500）”）；`python3 scripts/check_layering.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（500 行，0 行差异；编号 001–500 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr500.txt`）：**6936 passed / 0 failed**（仓内 `.venv` pytest 9.0.3，388.76s；上轮 6892/0，+44 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 跨基名不还原：`self.ev = eval` 的绑定只用于基名 `self` 的调用，`h.ev(...)`（`h` 是另一名字）不在口径内——绑定表按名字建，不做对象敏感的别名分析（ADR-498 同款名字口径的既定近似）。
- 嵌套属性基（`self.obj.ev`）、经其他模块属性取得的执行函数（`mod.holder.ev`）、非常量下标键（`d[k] (...)`）不在口径内；无运行时兜底（执行调用不走 `find_spec`），靠 code review 补位。
- 双重嵌套 getattr 即时调用形（`getattr(self, "g")(builtins, "eval") (...)`）不在口径内：外层调用的 func 是 getattr 调用本身，需两层还原（ADR-498 同款未覆盖的组合形态）。
- 推导式 / `for` / `with` 目标内的同名局部变量遮蔽不在口径内：只处理 Lambda / 函数定义的参数遮蔽。
- `getattr(<基>, <非常量>)(...)`（成员名不可见）不在口径内。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），本门禁不重复判定；两表登记键各自独立。
