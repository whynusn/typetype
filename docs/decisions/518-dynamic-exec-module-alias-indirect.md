# ADR-518: 执行面门禁模块别名经 getattr/下标间接取得收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（模块别名经 getattr / 下标间接取得：`getattr(self, "b").eval(...)` / `d["b"]["eval"] (...)` / `self.b["getattr"] (...)`）+ 新测试 `tests/test_adr518_dynamic_exec_module_alias_indirect.py` + 十处 CLI 文案断言同步 + ADR-515 三则“不在口径内”测试翻转 + ADR-518 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-498（分层门禁属性 / 下标目标收口）、ADR-500（执行面门禁属性 / 下标目标收口）、ADR-502（执行面跨基名别名还原）、ADR-508（执行面字符串常量名字链）、ADR-513（执行面嵌套属性基）、ADR-515（执行面模块别名经属性 / 下标持有收口）、ADR-517（分层门禁模块别名经 getattr / 下标间接取得收口，本轮同款设计搬到执行面）。本轮把读取侧再补一层间接：绑定侧自 ADR-500 起即把 `self.b = builtins` 登记为属性 / 下标绑定表里的 "builtins" 值，ADR-515 只认了基是名字 / 属性 / 下标形的模块属性形；模块别名本身再经一层 getattr 调用或下标取得（`getattr(self, "b")` / `d["b"]["eval"]` / `self.b["getattr"]`）仍不在口径内。

## 背景

模块别名经一层间接取得是两条门禁链闭合（478→517）后执行面最后的自洽收口点：

- `getattr(self, "b").eval("1 + 1")`——绑定侧没有缺口：`_bind_attribute_target` 把 `self.b = builtins` 登记为 `attr_bindings` 里的 "builtins" 值（键 `(("self",), "b")`）。缺口全在读取侧：`_call_kind` 的属性分支只认名字 / 属性 / 下标形的模块基，`getattr(self, "b")` 返回的模块本身不可见，外层 `.eval(...)` 彻底静默（执行面无站点概念，不可见即不报）；`getattr(getattr(self, "b"), "eval") (...)` 更彻底：目标是 Call 形，`_resolve_getattr_call` 的目标守卫直接拒掉，边与站点双双静默；双重嵌套经模块别名 `getattr(getattr(self, "b"), "getattr")(builtins, "eval") (...)` 同款静默（内层 `getattr(self, "b")` 返回模块、不是 getattr，`_is_getattr_expr` 的 Call 分支够不着）；名字链 `g = getattr(self, "b")` 后 `g.eval(...)` 同款静默（`_resolve_value` 的 Call 分支只认返回危险函数 / getattr 的 getattr 调用，返回模块的调用返回 None，`g` 不登记）。`getattr(d, "b")`（`d["b"]` 是下标绑定）不是同款缺口——getattr 读的是属性、不是 dict 项，运行时取不到该模块，本轮有意不收。
- `d["b"]["eval"] (...)`（下标调用形的基本身是下标形）同款：`_call_kind` 的下标分支只认基是名字 / 属性形，基是下标形时直接返回 None——调用形彻底静默；名字形 `ev = d["b"]["eval"]` 反而已由 ADR-515 覆盖（`_resolve_value` 的下标分支经 `_resolve_module` 还原），本轮只补调用形。
- `self.b["getattr"] (...)`（下标形 getattr）同款：`_is_getattr_expr` 的下标分支只查下标绑定表（`self.b["getattr"] = getattr` 绑的是下标槽），基解析为 builtins 模块的下标成员形够不着——`self.b["getattr"] (builtins, "eval") (...)` / `d["b"]["getattr"] (...)` / `g = self.b["getattr"]` 后 `g(...)` / `builtins["getattr"] (...)` / `b["getattr"] (...)`（`b` 为 builtins 别名）全部静默（外层调用的 func 是下标形 getattr 调用，`_resolve_getattr_call` 的 `_is_getattr_expr` 守卫够不着）。
- 读取侧四处改动覆盖全部判定点：新增 `_resolve_getattr_module`（getattr 调用是否返回 builtins 模块：属性绑定表 "builtins" 值命中），`_resolve_module` 增加 Call 分支（经 `_resolve_getattr_module` 还原），`_resolve_value` 的 Call 分支模块回落与下标分支基放宽为调用形 / 下标形 getattr 返回 "getattr"，`_resolve_getattr_call` 的目标放宽为名字 / 属性链 / 下标形 / 调用形（目标本身是返回模块的 getattr 调用时经模块别名还原）。`_is_getattr_expr` 的下标分支同款：键是 `"getattr"` 时基解析为 builtins 模块即认（绑定表命中优先）。`_call_kind` 的下标分支同款：基放宽为下标 / 调用形。
- 重绑语义随模块别名复用既有清表函数：属性 / 下标目标重绑时 `_bind_attribute_target` / `_bind_subscript_target` 本就只清该键、路径上的对象被重绑时 `_drop_nested_bindings` 清掉路径之下的深层绑定、根名被重绑时 `_drop_base_bindings` 按路径首段清、下标键非常量时 `_drop_sub_bindings` 按基路径精确清——模块别名条目与危险绑定条目同表同键，清表语义天然一致，不用另写。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr518_exec_module_alias_indirect.py，旧口径结果见 hidden_files/probe_adr518_exec_module_alias_indirect_old.out，新口径结果见 hidden_files/probe_adr518_exec_module_alias_indirect_new.out）：

- **模块别名经 getattr 取得 9 处**（合成树，旧门禁）：直接调用 / 嵌套属性基 / 根别名 / `exec` / 成员名经常量 / getattr 经模块别名 / 双重嵌套经模块别名 / 名字链 ×2，旧门禁 9 处全部 0 条违规（彻底静默），新门禁逐一报且仅报 1 条违规。
- **下标基下标形 5 处**：直接调用 / `exec` / 下标键经常量 / Call 基下标成员形，旧门禁各为 0 条违规（彻底静默）；名字形 1 处旧新均为 1 条违规（ADR-515 已覆盖），新门禁逐一报且仅报 1 条违规。
- **下标形 getattr 5 处**：属性形 / 下标形 / 名字形 / 单段下标形 / 别名下标形，旧门禁全部 0 条违规（彻底静默），新门禁逐一报且仅报 1 条违规。
- **非危险成员 3 处**：`getattr(self, "b").open(...)` 与 `d["b"]["open"] (...)` 与 `self.b["getattr"] (builtins, "open") (...)`，旧新均为 0 条。
- **重绑清除 7 处**：属性重绑为 `os` / `del self.b` / 下标重绑为 `os` / 中间 `self.obj` 重绑 / 根名 `self` 重绑 / 未绑定 / 非模块绑定，旧新均为 0 条——清除后调用退回未解析属性形 / 下标形（执行面无站点概念，不可见即不报）。
- **不在口径内 6 处新旧一致**：下标在属性路径中间（`d["k"].b.eval`，0 条）/ 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，0 条）/ 成员名非常量（`getattr(self, k).eval(...)`，`k` 不在常量表内，0 条）/ `getattr(d, "b").eval(...)`（getattr 读属性、不是 dict 项，0 条）/ 未绑定的下标基下标形（`d["b"]["eval"] (...)`，`d["b"]` 未绑定，0 条）/ 别名经属性取得（`h = self.obj` 后 `h.b.eval(...)`，0 条）。
- **先用后定 1 处旧 0 条、新 1 条违规**：`getattr(self, "b").eval(...)` 在 `self.b = builtins` 之前——与既有属性 / 名字绑定同款（绑定收集先行、检查用终表，文件内任何位置的绑定对全文件调用可见；只有常量名字链传播才是单趟快照语义，先用后定不传播，ADR-507）。
- **回归锁定 2 处**：`getattr(self, "b")(...)`（`self.b` 是危险函数本身）旧新均为 1 条违规；import 别名 + getattr 取得（`import builtins as bi` 后 `self.b = bi` 再 `getattr(self, "b").eval(...)`）旧为 0 条、新为 1 条违规。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——模块别名间接取得形态不引入误报（真实树无此类动态执行调用点），登记表不用动；登记表键精确相等。

## 决定

1. **新增 `_resolve_getattr_module(node, bindings)`**：`getattr(<目标>, <成员>)` 表达式是否解析为 builtins 模块。判定：func 是 getattr（`_is_getattr_expr`，含别名 / 属性 / 下标形）；目标是名字 / 属性链；成员名经 `_resolve_const_key`（字面量 / 常量名 / 折叠值）；规范基路径在 `attr_bindings` 里命中 "builtins" 值时返回 "builtins"。下标绑定不参与（`getattr(d, "b")` 读属性、不是 dict 项）；目标本身是模块别名时（`getattr(builtins, "b")`）成员不可见，返回 None。本函数只在更小的子表达式（func / 目标 / 成员名）上再调判定函数，递归必终止。
2. **`_resolve_module` 增加 Call 分支**：节点是调用时经 `_resolve_getattr_module` 解析，返回模块即 "builtins"（`getattr(self, "b")` → "builtins"）；返回危险函数 / getattr 的调用不充当模块。调用节点的解析只在更小的子表达式（func / 目标 / 成员名）上再调本函数，递归必终止。
3. **`_resolve_value` 的 Call 分支增加模块回落**：`_resolve_getattr_call` 返回 None 时，`_resolve_getattr_module` 返回 "builtins" 即返回 "builtins"（`g = getattr(self, "b")` 后 `g` 登记为 builtins 别名）；返回危险函数种类时仍走 `_resolve_getattr_call`，不经此处。
4. **`_resolve_getattr_call` 的目标放宽为名字 / 属性链 / 下标形 / 调用形**：目标本身是一次返回模块的 getattr 调用时（`getattr(getattr(self, "b"), "eval")` / `getattr(getattr(self, "b"), "getattr")`），经 `_resolve_module` 的 Call 分支还原为模块再按成员名返回种类；成员名是 `"getattr"` 本身且基解析为 builtins 模块时返回 `"getattr"`，供双重嵌套的 Call 形递归判定。
5. **`_call_kind` 的下标分支基放宽为下标 / 调用形**：下标成员形的基放宽为属性 / 下标 / 调用形（`d["b"]["eval"]` / `getattr(self, "b")["eval"]`，基经 `_resolve_module` 还原，种类 "subscript:eval" 不变）；基解析不到模块时不在口径内。
6. **`_resolve_value` 的下标分支基放宽为调用形、下标形 getattr 返回 "getattr"**：`ev = getattr(self, "b")["eval"]` 经 `_resolve_module` 的 Call 分支还原（种类 "eval"）；下标形 getattr（键是 `"getattr"`）里基解析为 builtins 模块时返回 "getattr"（`g = self.b["getattr"]` 后 `g` 即 getattr 别名），单段基是 builtins 原名或其一元组别名时（`builtins["getattr"]` / `b["getattr"]`）同款。绑定表命中仍优先，判定结果不变。
7. **`_is_getattr_expr` 的下标分支同款**：键是 `"getattr"` 时基解析为 builtins 模块即认（`self.b["getattr"]` / `d["b"]["getattr"]` / `builtins["getattr"]` / `b["getattr"]`）；绑定表命中优先（`self.b["getattr"] = getattr` 绑的是下标槽，与模块属性形是不同槽）。下标成员形是 ADR-515 下标成员形的 getattr 版，同一过近似——模块本身不可下标，运行时即 TypeError，门禁按其指代的成员判定。
8. **不新增违规种类**：模块别名间接取得调用沿用既有种类编码（"builtins.eval" / "getattr-builtins:eval" / "subscript:eval" / "eval"）；唯一变化是间接取得形态由“不可见”变为“可见”后的判定——危险调用由 0 条变为 1 条、非危险成员仍为 0 条、不可见形仍为 0 条。登记表键格式一字不动。
9. **重绑语义复用既有清表函数**：属性 / 下标目标重绑为非模块值只清该键；路径上的对象被重绑时其路径之下的深层绑定全部失效（`self.obj` 重绑清掉 `self.obj.b.*`）；根名本身被重绑清掉以该名为根的全部模块别名绑定（`self = other` 后 `getattr(self, "b").eval(...)` 不报）；下标键非常量只清该基路径的下标模块别名绑定。模块别名条目与危险绑定条目同表同键，清表语义天然一致。
10. **登记制不变**：全仓仍只有沙箱 runner 的两处调用（`run_script` 内 `compile` + `exec`），登记表一字不动。
11. **CI 不用改**：`layering` job 已同步跑 `scripts/check_layering.py`（ADR-492）与 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤；CLI 文案 ADR-515 → ADR-518（10 个断言同步：`test_adr508/510/512/513/515` 各 2 处）。
12. **运行时门禁不动**：执行调用不走 `find_spec`，静态门禁是唯一防线；本轮只补静态口径。
13. **分层门禁不动**：本轮只改执行面门禁；分层门禁同款形态已由 ADR-517 收口，两条门禁链至此全部闭合（478→518）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | 新增 `_resolve_getattr_module`（getattr 调用是否返回 builtins 模块）+ `_resolve_module` 增加 Call 分支 + `_resolve_value` 的 Call 分支模块回落与下标分支基放宽为调用形 / 下标形 getattr 返回 "getattr" + `_is_getattr_expr` 下标分支模块别名 getattr + `_resolve_getattr_call` 目标放宽为调用形 + `_call_kind` 下标分支基放宽为下标 / 调用形 + 模块 docstring（ADR-518 段落）/ 各判定函数文档字符串 / CLI 文案 ADR-515 → ADR-518 |
| `tests/test_adr518_dynamic_exec_module_alias_indirect.py`（新） | 49 则：模块别名经 getattr 取得×11、下标基下标形×5、下标形 getattr×5、放行×3、重绑清除×7、常量传播×3、其余绑定形态×2、下标清除×1、不在口径内×6、先用后定×1、回归锁定×2、真实树/登记表×2、脚本入口×1 |
| `tests/test_adr515_dynamic_exec_module_alias_attr.py` | 三则原“不在口径内”测试翻转（`test_getattr_self_member_out_of_scope` / `test_getattr_self_member_name_out_of_scope` / `test_subscript_base_subscript_call_out_of_scope` 改报 1 条违规；模块文档字符串“不在口径内”段落同步：三则已由 ADR-518 收口）；脚本入口断言的 CLI 文案 ADR-515 → ADR-518（2 处） |
| `tests/test_adr508_dynamic_exec_const_name_chain.py` / `tests/test_adr510_dynamic_exec_const_fold.py` / `tests/test_adr512_dynamic_exec_const_fold_extended.py` / `tests/test_adr513_dynamic_exec_nested_attr_base.py` | 脚本入口断言的 CLI 文案 ADR-515 → ADR-518（各 2 处） |
| `docs/decisions/518-dynamic-exec-module-alias-indirect.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 518 行） |
| `docs/ARCHITECTURE.md` | “动态执行面门禁”节：口径扩展 ADR-518、模块别名经 getattr / 下标间接取得段落 + `getattr(d, "b")` 不在口径内段落；“模块别名经 getattr 取得后调用 / 下标调用形的基本身是下标形 / 下标形 getattr 不在口径内”段落改为已收口；两条门禁链闭合（478→518） |
| `AGENTS.md` §8 | 动态执行面门禁陷阱条目同步（模块别名经 getattr / 下标间接取得自 ADR-518 起按危险调用判定；下标形的基本身是下标形已收口；遗留链 478→518 闭合） |

## 验证

- 目标测试：`tests/test_adr518_dynamic_exec_module_alias_indirect.py` **49 passed**（其中本轮新增 49 则）；分层 + 执行面门禁套件合跑 **938 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`，上轮 889 passed，+49 恰为本轮新增）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py tests/test_adr508_dynamic_exec_const_name_chain.py tests/test_adr510_dynamic_exec_const_fold.py tests/test_adr512_dynamic_exec_const_fold_extended.py tests/test_adr513_dynamic_exec_nested_attr_base.py tests/test_adr515_dynamic_exec_module_alias_attr.py` 后，新测试文件 28 则失败（模块别名经 getattr 取得 11 则 + 下标基下标形 4 则 + 下标形 getattr 5 则 + 常量传播 3 则 + 其余绑定形态 2 则 + 先用后定 1 则 + import 别名回归 1 则 + CLI 入口 1 则；其余 21 则通过——全部是放行 / 重绑清除 / 下标清除 / 不在口径内 / 下标基名字形 / 危险函数本身回归 / 真实树断言），恢复后 49 则全过。
- 探针（hidden_files/probe_adr518_exec_module_alias_indirect.py，旧口径结果见 hidden_files/probe_adr518_exec_module_alias_indirect_old.out，新口径结果见 hidden_files/probe_adr518_exec_module_alias_indirect_new.out）：P1–P9 旧为 0 条、新逐一报 1 条违规；P10/P12–P14 旧为 0 条、新逐一报 1 条违规；P11 旧新均为 1 条；P15–P19 旧为 0 条、新逐一报 1 条违规；P20–P22 旧新均为 0 条；P23–P29 旧新均为 0 条；P30–P35 旧新均为 0 条；P36 旧为 0 条、新为 1 条违规；P37 旧新均为 1 条；P38 旧为 0 条、新为 1 条违规；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-518）”）；`python3 scripts/check_layering.py` 同样 exit 0（分层门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（518 行，0 行差异；编号 001–518 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr518.txt`）：**7626 passed / 0 failed**（上轮 7577/0，+49 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 别名只认单名右值：`h = self.obj`（别名经属性取得）不在口径内（ADR-502 同款）；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。
- 下标在属性路径中间（`d["k"].b.eval`）不在口径内：基路径只认点分属性链，下标段不可还原——静态按不可见收口（执行面无站点概念，不可见即不报，靠 code review 补位）；出现时先评估是否值得扩口径；今天全仓 0 处。
- `getattr(<基>, <非常量>)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字 / 属性链 / 下标形 / 调用形时（`getattr(f(), "g")(...)(...)` 的三重嵌套目标形）不在口径内；模块别名经 `getattr` 取得后调用（`getattr(d, "b").eval(...)`，getattr 读属性、不是 dict 项）不在口径内；下标调用形的基本身是下标形与下标形 getattr 已由本轮收口；未绑定的下标基下标形（`d["b"]["eval"] (...)`，`d["b"]` 未绑定）不在口径内。
- 模块由成员名定，不按基模块校验：`getattr(self, "b").eval`（`self.b` 是 builtins 别名）仍按 `"builtins.eval"` 判定——与单段分支（`b.eval`，`b` 是 builtins 别名）同口径的既定过近似；运行时该调用即危险调用本身，不构成漏报。
- 下标成员形是既定过近似：模块本身不可下标，`d["b"]["eval"]` 与 `self.b["getattr"]` 运行时即 TypeError——门禁按其指代的成员判定，与 ADR-515 的下标成员形同口径。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-507 同款）；先用后定不传播只适用于常量名字链（全文件单趟近似，见 ADR-507）——属性 / 名字绑定是绑定收集先行、检查用终表，文件内任何位置的绑定对全文件调用可见（本轮 P36 锁定）。
- 两条门禁链至此全部闭合（478→518）：分层门禁的模块别名间接取得盲区已由 ADR-517 收口，执行面同款已由本轮收口；遗留链无下一轮候选，需从全仓另找新的自洽子系统级收口点。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立。

## ARCHITECTURE.md 同步

- “动态执行面门禁”节：口径扩展 ADR-515 后加 ADR-518；模块别名经 getattr / 下标间接取得段落加（`getattr(self, "b").eval(...)` / `getattr(getattr(self, "b"), "eval") (...)` / `d["b"]["eval"] (...)` / `ev = d["b"]["eval"]` / `self.b["getattr"] (...)` / `d["b"]["getattr"] (...)` / `builtins["getattr"] (...)` / `b["getattr"] (...)` / `g = getattr(self, "b")` 后 `g.eval(...)` / 双重嵌套 `getattr(getattr(self, "b"), "getattr")(builtins, "eval") (...)`，按危险调用判定，种类沿用既有编码；`getattr(d, "b")` 不在口径内）；“模块别名经 getattr 取得后调用 / 下标调用形的基本身是下标形 / 下标形 getattr 不在口径内”段落改为已收口；两条门禁链闭合（478→518）。
- “分层门禁”节：执行面同款间接取得形态已由 ADR-518 收口，两条门禁链至此全部闭合。
