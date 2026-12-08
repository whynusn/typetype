# ADR-501: 生产代码动态执行面门禁剩余盲区收口 — 推导式目标遮蔽 + 双重嵌套 getattr + 字符串常量传播

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（推导式目标遮蔽 + 双重嵌套 getattr 即时调用形 + 字符串常量传播）+ 新测试 `tests/test_adr501_dynamic_exec_remaining.py` + ADR-501 文档与索引；分层门禁、运行时门禁与生产代码、QML 一字未动
> 前置：ADR-500（动态执行面门禁口径扩展已收口）。本轮收口该门禁留下的已知局限：推导式目标遮蔽误报、双重嵌套 getattr 即时调用形盲区、非常量下标键 / getattr 成员名盲区——分层门禁链 478→498 与执行面门禁 499→500 至此的最后一批可收口形态。

## 背景

ADR-500 把执行面锁死在名字 + 属性 / 下标绑定 + 参数遮蔽口径上，但三形态执行调用仍有三条藏身路径：

- 推导式目标遮蔽是反向误报：`[eval(x) for eval in funcs]` 里的 `eval` 是循环变量、不是 builtin，旧门禁照报——遮蔽栈只认 Lambda / 函数定义的参数，推导式目标不在口径内；`for` / `with` / 海象目标则不然，绑定收集已按源码顺序清掉 / 重绑同名（探针已证实，见下）。
- 双重嵌套 getattr 即时调用形不在口径内：`getattr(self, "g")(builtins, "eval") (...)`（`self.g = getattr`）与 `getattr(builtins, "getattr")(builtins, "exec") (...)`——外层调用的 func 本身是一次返回 getattr 的 getattr 调用，`_is_getattr_expr` 只认名字 / 属性 / 下标三种 func 形态，不认 Call 形 func；链式 `ev = getattr(self, "g")(builtins, "eval")` 后 `ev(...)` 同理（右值经 `_resolve_getattr_call` 还原时在同一处卡住）。
- 非常量下标键 / 成员名不在口径内：`k = "eval"` 后 `d[k] (...)` / `getattr(builtins, k) (...)` / `d[k] = eval` 后 `d["ev"] (...)`——下标键与成员名只认字符串字面量，名字形一律按不可见处理（`_bind_subscript_target` 遇非常量键直接清掉该基的全部下标绑定）。

本轮先探针、再定方案，探针结论直接定了门禁的口径（/tmp 探针，已删）：

- **推导式遮蔽误报实测 8 处**（合成树，旧门禁）：列表 / 集合 / 字典（键与值）/ 生成器 / 元组目标 / 条件 / Lambda 体内的目标名调用全部各报 1 条（字典键值两处同行各 1 条，条件两处同行各 1 条）；新门禁全部放行——且元素里裸名 `eval(...)`、条件里裸名 `eval(...)`、可迭代对象里 `eval("...")` 三处仍各报 1 条（遮蔽只盖目标作用域，不盖外层作用域）。
- **双重嵌套 getattr 盲区实测 3 处全漏**（合成树，旧门禁）：`getattr(self, "g")(builtins, "eval") (...)` / `getattr(builtins, "getattr")(builtins, "exec") (...)` / 链式 `ev = getattr(self, "g")(builtins, "eval")` 后 `ev(...)` 全部 0 违规；新门禁逐一报且仅报 1 条（种类仍是 `"getattr-builtins:eval"` / `"getattr-builtins:exec"` / `"eval"`，不新增种类）。只取到 getattr 本身的调用（`getattr(self, "g")(builtins, "getattr")`）新旧门禁均为 0 条（不是执行调用，不管）。
- **字符串常量传播盲区实测 3 处全漏**（合成树，旧门禁）：`k = "eval"` 后 `d[k] (...)` / `getattr(builtins, k) (...)` / `k = "ev"` 后 `d[k] = eval` 再 `d["ev"] (...)` 全部 0 违规；新门禁逐一报且仅报 1 条（种类仍是 `"subscript:eval"` / `"getattr-builtins:eval"` / `"subscript:eval"`，不新增种类）。重绑为别的字符串（`k = "open"`）与重绑为非常量（`k = other`）后 `d[k] (...)` 新旧门禁均为 0 条（常量记录已清除）。
- **`for` / `with` / 海象目标遮蔽已由绑定收集覆盖**（合成树，旧门禁即 0 条）：`for eval in [print]` / `(eval := print)` / `with open("x") as eval` 后 `eval(...)` 全部 0 违规——收集器按源码顺序清掉同名 `exec_names`，访问器无需另加遮蔽；推导式内海象（`[(eval := print) for x in [1]]`）同样 0 条（海象绑定在外层作用域）。本轮只加回归测试锁死，不改收集器。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——推导式目标遮蔽 / 双重嵌套 getattr / 字符串常量传播三类新形态全仓 0 处，登记表不用动。

## 决定

1. **推导式目标遮蔽只作用于裸名调用**：访问器新增 `visit_ListComp` / `visit_SetComp` / `visit_DictComp` / `visit_GeneratorExp`——生成器按源码顺序处理：可迭代对象在外层作用域（+ 已见目标名）求值，目标名加入遮蔽后再访条件；元素 / 键 / 值在全部目标名遮蔽下访问；离开推导式时弹出全部压入的遮蔽集。目标名收集走 `_comprehension_target_names`（单名 / 元组 / 列表 / 星号目标递归）。遮蔽不作用于属性 / 下标绑定（与参数遮蔽同款）；推导式目标不进绑定收集——目标名只在推导式内有效，推导式之后同文件的 `eval(...)` 仍是 builtin 调用（测试锁死）。
2. **双重嵌套 getattr 递归还原**：`_is_getattr_expr` 的 func 是 Call 时，递归 `_resolve_getattr_call`——返回 `("getattr", ...)` 即认（每层剥掉一层 Call，AST 严格变小，递归必终止）。`_resolve_getattr_call` 与 `_call_kind` 的 Call 分支、`_resolve_value` 的 Call 分支一字不用改：外层调用经同一入口解析，`getattr(self, "g")(builtins, "eval") (...)` 得 `"getattr-builtins:eval"`，链式右值还原得 `"eval"`；只取到 getattr 本身的调用（解析为 `"getattr"`）仍按“不是执行调用”放行。
3. **字符串常量传播与绑定表同款口径**：`_Bindings` 新增 `const_strings`（名字 -> 字符串常量值）；`_bind_name` 在右值是字符串字面量时记录、其余右值清除，`_clear_name`（import / 函数 / 类定义 / 解包清空均经此）同步清除——常量表与绑定表同款全文件单趟、后绑覆盖先绑（ADR-495 同款近似口径：函数内局部常量在文件别处同名使用时同样按常量解析）。`_resolve_const_key` 统一解析下标键 / getattr 成员名：字符串字面量直接取值，名字在 `const_strings` 表内取其记录值，其余返回 None——`_resolve_value` 下标分支、`_is_getattr_expr` 下标分支、`_resolve_getattr_call` 成员名、`_call_kind` 下标调用形、`_bind_subscript_target` 与 `_clear_target` 的下标键全部经此解析；键不可解析时沿用旧口径（调用形不管、绑定目标清掉该基的全部下标绑定）。
4. **不新增调用种类**：常量传播后的键与双重嵌套 getattr 均沿用既有种类编码（`"subscript:eval"` / `"getattr-builtins:eval"` / `"__builtins__['exec']"` 等）——种类描述调用形态，键值已知后形态不变；登记表键格式一字不动。
5. **登记制不变**：今天全仓仍只有 runner 的两处调用，登记表一字不动。
6. **CI 不用改**：`layering` job 已跑 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤。
7. **运行时门禁不动**：执行调用不走 `find_spec`，没有运行时形态可补；`layering_runtime_guard.py` 一字未改。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | `_Bindings` 新增 `const_strings` + `_resolve_const_key` + `_is_getattr_expr` 补 Call 形递归 + `_resolve_getattr_call` 成员名经常量解析 + `_resolve_value` 下标分支经常量解析 + `_bind_name` / `_clear_name` 维护常量表 + `_bind_subscript_target` / `_clear_target` 下标键经常量解析 + 访问器新增推导式四形态访问与 `_comprehension_target_names` + `_call_kind` 下标分支经常量解析 + CLI 与违规文案 ADR-500 → ADR-501 |
| `tests/test_adr501_dynamic_exec_remaining.py`（新） | 40 则：推导式遮蔽×15、双重嵌套 getattr×6、字符串常量传播×12、for/with/海象回归×4、真实树 / 登记表×2、脚本入口×1 |
| `docs/decisions/501-dynamic-exec-remaining.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 501 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：动态执行面段落补推导式遮蔽、双重嵌套 getattr、字符串常量传播 |
| `AGENTS.md` §8 | 生产代码动态执行调用陷阱补推导式遮蔽、双重嵌套 getattr、字符串常量传播口径 |

## 验证

- 目标测试：`tests/test_adr501_dynamic_exec_remaining.py` **40 passed**（其中本轮新增 40 则）；与 ADR-499/500 目标套件合跑 **119 passed**。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py` 后，新测试文件 25 则失败（15 则通过——全是“不管”类断言与真实树 / 登记表断言，旧门禁对新形态本就不报；推导式遮蔽 12 则在旧脚本上误报 / 漏报），恢复后 40 则全过。失败分布：推导式×12（8 则目标遮蔽误报 + 后一生成器可迭代对象遮蔽 + 嵌套外层 2 条变 1 条 + 嵌套内层可迭代对象遮蔽 + 目标不泄漏 2 条变 1 条）、双重嵌套 getattr×3、字符串常量传播×9、脚本入口×1。
- 探针（/tmp，已删）：推导式遮蔽 8 处误报旧报新放行、元素 / 条件 / 可迭代对象三处裸名调用新旧同报 1 条；双重嵌套 getattr 3 处盲区旧 0 新 1、只取 getattr 本身新旧同为 0；字符串常量传播 3 处盲区旧 0 新 1、重绑清除新旧同为 0；for/with/海象目标遮蔽旧即 0（绑定收集已覆盖）；真实树新形态 0 处（登记表不用动）；`dialog.exec()` / `re.compile` / 未绑定 `obj.eval(...)` 全仓零误报（真实树检查 exit 0）。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-501）”）；`python3 scripts/check_layering.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（501 行，0 行差异；编号 001–501 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr501.txt`）：**6976 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6936/0，+40 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 跨基名不还原：`self.ev = eval` 的绑定只用于基名 `self` 的调用，`h.ev(...)`（`h` 是另一名字）不在口径内——绑定表按名字建，不做对象敏感的别名分析（ADR-498 同款名字口径的既定近似）。
- 嵌套属性基（`self.obj.ev`）、经其他模块属性取得的执行函数（`mod.holder.ev`）不在口径内；无运行时兜底（执行调用不走 `find_spec`），靠 code review 补位。
- `getattr(<基>, <非常量>)(...)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字时（`getattr(f(), "g")(builtins, "eval") (...)` 的三重嵌套目标形）不在口径内。
- 字符串常量表是全文件单趟（ADR-495 同款近似口径）：函数内局部常量在文件别处同名使用时同样按常量解析；字符串拼接 / 格式化 / 非常量表达式产生的键不在口径内。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），本门禁不重复判定；两表登记键各自独立。
