# ADR-517: 分层门禁模块别名经 getattr/下标间接取得收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（模块别名经 getattr / 下标间接取得：`getattr(self, "b").import_module(...)` / `d["b"]["import_module"] (...)` / `self.b["getattr"] (...)`）+ 新测试 `tests/test_adr517_layering_module_alias_indirect.py` + 九处 CLI 文案断言同步 + ADR-516 四则“不在口径内”测试翻转 + ADR-517 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-498（分层门禁属性 / 下标目标收口）、ADR-503（分层门禁跨基名别名还原）、ADR-504（字符串常量传播）、ADR-505（双重嵌套 getattr）、ADR-514（分层门禁嵌套属性基）、ADR-516（分层门禁模块别名经属性 / 下标持有收口）。本轮把读取侧再补一层间接：绑定侧自 ADR-498 起即把 `self.b = importlib` 登记为属性 / 下标绑定表里的一元组模块别名，ADR-516 只认了基是名字 / 属性 / 下标形的模块属性形；模块别名本身再经一层 getattr 调用或下标取得（`getattr(self, "b")` / `d["b"]["import_module"]` / `self.b["getattr"]`）仍不在口径内。

## 背景

模块别名经一层间接取得是两条门禁链闭合（478→516）后新找的自洽收口点：

- `getattr(self, "b").import_module("backend.integration.x")`——绑定侧没有缺口：`_bind_attribute_target` 把 `self.b = importlib` 登记为 `attr_bindings` 里的一元组模块别名（键 `(("self",), "b")`）。缺口全在读取侧：`_resolve_getattr_dynamic` 的属性绑定分支只认二元组成员别名与 `("builtins", "getattr")`，一元组命中直接返回 None——`getattr(self, "b")` 返回的模块本身不可见，外层 `.import_module(...)` 只剩未解析属性形站点 1 条（禁层边被降级为须登记的站点）；`getattr(getattr(self, "b"), "import_module") (...)` 更彻底：目标是 Call 形，`_resolve_getattr_dynamic` 的目标守卫直接拒掉，边与站点双双静默；双重嵌套经模块别名 `getattr(getattr(self, "b"), "getattr")(importlib, "import_module") (...)` 同款静默（内层 `getattr(self, "b")` 返回模块、不是 getattr，`_is_getattr_func` 的 Call 分支够不着）；名字链 `g = getattr(self, "b")` 后 `g.import_module(...)` 同款静默（`_resolve_dynamic_expr` 的 Call 分支只认返回导入函数的 getattr 调用，返回模块的调用返回 None，`g` 不登记）。`getattr(d, "b")`（`d["b"]` 是下标绑定）不是同款缺口——getattr 读的是属性、不是 dict 项，运行时取不到该模块，本轮有意不收。
- `d["b"]["import_module"] (...)`（下标调用形的基本身是下标形）同款：`_resolve_dynamic_expr` 的下标分支先算 `_resolve_attr_path(node.value)`，基是下标形时返回 None，整条分支提前返回——调用形只剩未解析下标形站点 1 条，名字形 `im = d["b"]["import_module"]` 更彻底：边与站点双双静默（`_bind_assignment` 经同一条下标分支解析，`im` 不登记）。
- `self.b["getattr"] (...)`（下标形 getattr）同款：`_is_getattr_func` 的下标分支只查下标绑定表（`self.b["getattr"] = getattr` 绑的是下标槽），基解析为 builtins 模块的下标成员形够不着——`self.b["getattr"] (importlib, "import_module") (...)` / `d["b"]["getattr"] (...)` / `g = self.b["getattr"]` 后 `g(...)` / `builtins["getattr"] (...)` / `b["getattr"] (...)`（`b` 为 builtins 别名）全部静默（边 0 条、站点 0 条；外层调用的 func 是下标形 getattr 调用，站点检查的 getattr 未解析形态也够不着）。
- 读取侧三处改动覆盖全部判定点：新增 `_resolve_getattr_module`（getattr 调用是否返回模块别名：属性绑定表一元组命中），`_resolve_module_alias` 增加 Call 分支（经 `_resolve_dynamic_expr` 的 Call 分支还原），`_resolve_dynamic_expr` 的下标分支键先解析、路径可空（下标成员形的基放宽为属性 / 下标 / 调用形，下标形 getattr 返回 `("builtins", "getattr")`），`_resolve_getattr_dynamic` 的目标放宽为名字 / 属性链 / 下标形 / 调用形（目标本身是返回模块的 getattr 调用时经模块别名还原）。`_is_getattr_func` 的下标分支同款：键是 `"getattr"` 时基解析为 builtins 模块即认（绑定表命中优先）。
- 重绑语义随模块别名复用既有清表函数：属性 / 下标目标重绑时 `_bind_attribute_target` / `_bind_subscript_target` 本就只清该键、路径上的对象被重绑时 `_drop_nested_bindings` 清掉路径之下的深层绑定、根名被重绑时 `_drop_base_bindings` 按路径首段清、下标键非常量时 `_drop_sub_bindings` 按基路径精确清——模块别名条目与危险绑定条目同表同键，清表语义天然一致，不用另写。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr517_layering_module_alias_indirect.py，旧口径结果见 hidden_files/probe_adr517_layering_module_alias_indirect_old.out，新口径结果见 hidden_files/probe_adr517_layering_module_alias_indirect_new.out）：

- **模块别名经 getattr 取得 9 处**（合成树，旧门禁）：直接调用 / 嵌套属性基 / 根别名 / `__import__` / 成员名经常量 / getattr 经模块别名 / 名字链 ×2，旧门禁 8 处为 0 条边违规 + 1 条站点违规，双重嵌套经模块别名 1 处为 0 条违规（彻底静默），新门禁逐一报且仅报 1 条边违规、站点 0 条。
- **下标基下标形 5 处**：直接调用 / `__import__` / 下标键经常量 / Call 基下标成员形，旧门禁各为 0 条边违规 + 1 条站点违规；名字形 1 处旧为 0 条违规（彻底静默），新门禁逐一报且仅报 1 条边违规、站点 0 条。
- **下标形 getattr 5 处**：属性形 / 下标形 / 名字形 / 单段下标形 / 别名下标形，旧门禁全部 0 条违规（彻底静默），新门禁逐一报且仅报 1 条边违规、站点 0 条。
- **合法层 / 第三方 2 处**：`getattr(self, "b").import_module("backend.ports.x")` 与 `d["b"]["import_module"] ("os")`，旧门禁各报 1 条站点违规（未解析形态占登记位），新门禁 0 条——可判定字面量走边规则后合法层与第三方目标不再占登记位。
- **成员名非导入 1 处**：`self.b["getattr"] (importlib, "metadata") (...)` 旧新均为 0 条。
- **重绑清除 5 处**：属性重绑为 `os` / `del self.b` / 下标重绑为 `os` / 中间 `self.obj` 重绑 / 根名 `self` 重绑，旧新均为边 0 条、站点 1 条——清除后调用退回未解析属性形 / 下标形（与未绑定同款）。
- **未绑定 / 非模块绑定 2 处**：`getattr(self, "c").import_module(...)` 与 `self.b = os` 后 `getattr(self, "b").import_module(...)`，旧新均为边 0 条、站点 1 条。
- **非字面量首参 2 处**：`getattr(self, "b").import_module(name)` 与 `d["b"]["import_module"] (name)`，旧新均为 1 条站点违规——模块别名还原后首参不可见，按站点收口。
- **不在口径内 6 处新旧一致**：下标在属性路径中间（`d["k"].b.import_module`，边 0 条、站点 1 条）/ 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，0 条）/ 成员名非常量（`getattr(self, k).import_module(...)`，`k` 不在常量表内，边 0 条、站点 1 条）/ `getattr(d, "b").import_module(...)`（getattr 读属性、不是 dict 项，边 0 条、站点 1 条）/ 未绑定的下标基下标形（`d["b"]["import_module"] (...)`，`d["b"]` 未绑定，边 0 条、站点 1 条）/ 别名经属性取得（`h = self.obj` 后 `h.b.import_module(...)`，边 0 条、站点 1 条）。
- **先用后定 1 处旧 0 条边 + 1 条站点、新 1 条边违规**：`getattr(self, "b").import_module(...)` 在 `self.b = importlib` 之前——与既有属性 / 名字绑定同款（绑定收集先行、检查用终表，文件内任何位置的绑定对全文件调用可见；只有常量名字链传播才是单趟快照语义，先用后定不传播，ADR-507）。
- **回归锁定 2 处**：`getattr(self, "b")(...)`（`self.b` 是导入函数本身）旧新均为 1 条边违规；import 别名 + getattr 取得（`import importlib as il` 后 `self.b = il` 再 `getattr(self, "b").import_module(...)`）旧为边 0 条、站点 1 条，新为边 1 条、站点 0 条。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——模块别名间接取得形态不引入误报（真实树无此类动态导入调用点），登记表不用动；登记表键精确相等。

## 决定

1. **新增 `_resolve_getattr_module(node, aliases, attr_bindings, base_aliases, sub_bindings, const_strings)`**：`getattr(<目标>, <成员>)` 表达式是否解析为 importlib / builtins 模块。判定：func 是 getattr（`_is_getattr_func`，含别名 / 属性 / 下标形）；目标是名字 / 属性 / 下标形；成员名经 `_resolve_const_key`（字面量 / 常量名 / 折叠值）；规范基路径在 `attr_bindings` 里命中一元组时返回模块名。下标绑定不参与（`getattr(d, "b")` 读属性、不是 dict 项）；目标本身是模块别名时（`getattr(importlib, "b")`）成员不可见，返回 None。本函数内部只做直接查表，不回调 `_resolve_module_alias` / `_resolve_getattr_dynamic`，无递归环。
2. **`_resolve_module_alias` 增加 Call 分支**：节点是调用时经 `_resolve_dynamic_expr` 解析，一元组即模块别名（`getattr(self, "b")` → `("importlib",)`）；二元组成员别名与 `("builtins", "getattr")` 不充当模块。调用节点的解析只在更小的子表达式（target / 成员名）上再调本函数，递归必终止。
3. **`_resolve_dynamic_expr` 的 Call 分支增加模块回落**：`_resolve_getattr_dynamic` 返回 None 时，`_resolve_getattr_module` 返回模块名即返回一元组模块别名（`g = getattr(self, "b")` 后 `g` 登记为模块别名）；返回导入函数种类时仍返回二元组，不经此处。
4. **`_resolve_getattr_dynamic` 的目标放宽为名字 / 属性链 / 下标形 / 调用形**：目标本身是一次返回模块的 getattr 调用时（`getattr(getattr(self, "b"), "import_module")` / `getattr(getattr(self, "b"), "getattr")`），经 `_resolve_module_alias` 的 Call 分支还原为模块再按成员名返回种类；成员名是 `"getattr"` 本身且基解析为 builtins 模块时返回 `"getattr"`，供双重嵌套的 Call 形递归判定。
5. **`_resolve_dynamic_expr` 的下标分支键先解析、路径可空**：下标成员形的基放宽为属性 / 下标 / 调用形（`self.b["import_module"]` / `d["b"]["import_module"]` / `getattr(self, "b")["import_module"]`，基经 `_resolve_module_alias` 还原）；下标形 getattr（键是 `"getattr"`）里基解析为 builtins 模块时返回 `("builtins", "getattr")`，单段基是 builtins 原名或其一元组别名时（`builtins["getattr"]` / `b["getattr"]`）同款。模块别名下标形（ADR-503，`b["__import__"]`）与绑定表命中仍优先，判定结果不变。
6. **`_is_getattr_func` 的下标分支同款**：键是 `"getattr"` 时基解析为 builtins 模块即认（`self.b["getattr"]` / `d["b"]["getattr"]` / `builtins["getattr"]` / `b["getattr"]`）；绑定表命中优先（`self.b["getattr"] = getattr` 绑的是下标槽，与模块属性形是不同槽）。下标成员形是 ADR-516 下标成员形的 getattr 版，同一过近似——模块本身不可下标，运行时即 TypeError，门禁按其指代的成员判定。
7. **不新增违规种类**：模块别名间接取得调用沿用既有三分法（可判定字面量走边规则、其余走站点白名单）；唯一变化是间接取得形态由“不可见 / 降级为站点”变为“可见”后的判定——禁层字面量由 0 条边违规变为边违规 1 条（旧站点 1 条随之消失；彻底静默的 7 处由 0 条变为边违规 1 条）、合法层与第三方目标由站点 1 条变为 0 条、非字面量仍为站点 1 条、不可见形仍为 0 条。登记表键格式一字不动。
8. **重绑语义复用既有清表函数**：属性 / 下标目标重绑为非模块值只清该键；路径上的对象被重绑时其路径之下的深层绑定全部失效（`self.obj` 重绑清掉 `self.obj.b.*`）；根名本身被重绑清掉以该名为根的全部模块别名绑定（`self = other` 后 `getattr(self, "b").import_module(...)` 不报边违规，只剩未解析属性形站点 1 条）；下标键非常量只清该基路径的下标模块别名绑定。模块别名条目与成员别名条目同表同键，清表语义天然一致。
9. **登记制不变**：全仓仍只有沙箱 runner 的两处受限 `__import__`，登记表一字不动。
10. **CI 不用改**：`layering` job 已同步跑 `scripts/check_layering.py`（ADR-492）与 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤；CLI 文案 ADR-491/516 → ADR-491/517（9 个断言文件同步：`test_adr503/504/505/506/507/509/511/514/516` 各 1 处，`test_adr514` 另有模块文档字符串 1 处同款）。
11. **运行时门禁不动**：模块别名间接取得调用不改变 `find_spec` 路径——静态门禁是第一道防线，运行时门禁（`find_spec` 守卫 finder）只拦目标首次导入，与静态属性绑定无关；嵌套属性基的运行时拦截已由 ADR-498 的子进程测试锁死（exit 3），本轮不重复。
12. **执行面门禁不动**：本轮只改分层门禁；执行面门禁的模块别名经 getattr / 下标间接取得同款形态（`getattr(self, "b").eval(...)` / `d["b"]["eval"] (...)` / `self.b["getattr"] (...)`）是下一轮候选。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_resolve_getattr_module`（getattr 调用是否返回模块别名）+ `_resolve_module_alias` 增加 Call 分支 + `_resolve_dynamic_expr` 的 Call 分支模块回落与下标分支键先解析 / 路径可空 / 下标形 getattr + `_is_getattr_func` 下标分支模块别名 getattr + `_resolve_getattr_dynamic` 目标放宽为调用形 + 模块 docstring（ADR-517 段落）/ 各判定函数文档字符串 / CLI 文案 ADR-491/516 → ADR-491/517 |
| `tests/test_adr517_layering_module_alias_indirect.py`（新） | 49 则：模块别名经 getattr 取得直接调用×9、下标基下标形×5、下标形 getattr×5、放行×3、重绑清除×7、站点×2、常量传播×3、其余绑定形态×2、下标清除×1、不在口径内×6、先用后定×1、回归锁定×2、真实树/登记表×2、脚本入口×1 |
| `tests/test_adr516_layering_module_alias_attr.py` | 四则原“不在口径内”测试翻转（`test_getattr_self_member_out_of_scope` / `test_subscript_base_subscript_call_out_of_scope` / `test_subscript_base_subscript_name_out_of_scope` / `test_subscript_getattr_out_of_scope` 改报 1 条边违规；模块文档字符串“不在口径内”段落同步：四则已由 ADR-517 收口）；脚本入口断言的 CLI 文案 ADR-491/516 → ADR-491/517（模块文档字符串 1 处同款） |
| `tests/test_adr503_layering_cross_base_alias.py` / `tests/test_adr504_layering_const_strings.py` / `tests/test_adr505_layering_nested_getattr.py` / `tests/test_adr506_layering_import_first_arg_const.py` / `tests/test_adr507_layering_const_name_chain.py` / `tests/test_adr509_layering_const_fold.py` / `tests/test_adr511_layering_const_fold_extended.py` / `tests/test_adr514_layering_nested_attr_base.py` | 脚本入口断言的 CLI 文案 ADR-491/516 → ADR-491/517（各 1 处；`test_adr514` 另有模块文档字符串 1 处同款） |
| `docs/decisions/517-layering-module-alias-indirect.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 517 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：口径扩展 ADR-517、模块别名经 getattr / 下标间接取得段落 + `getattr(d, "b")` 不在口径内段落；“动态执行面门禁”节：执行面同款间接取得形态是下一轮候选 |
| `AGENTS.md` §8 | 分层门禁属性 / 下标陷阱条目同步（模块别名经 getattr / 下标间接取得自 ADR-517 起按模块属性形判定；下标形的基本身是下标形已收口）；动态执行面门禁陷阱条目同步（历史段落加 ADR-517 收口记录与执行面下一轮候选，遗留链 478→517） |

## 验证

- 目标测试：`tests/test_adr517_layering_module_alias_indirect.py` **49 passed**（其中本轮新增 49 则）；分层 + 执行面门禁套件合跑 **889 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`，上轮 840 passed，+49 恰为本轮新增）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py tests/test_adr506_layering_import_first_arg_const.py tests/test_adr507_layering_const_name_chain.py tests/test_adr509_layering_const_fold.py tests/test_adr511_layering_const_fold_extended.py tests/test_adr514_layering_nested_attr_base.py tests/test_adr516_layering_module_alias_attr.py` 后，新测试文件 29 则失败（模块别名经 getattr 取得 9 则 + 下标基下标形 5 则 + 下标形 getattr 5 则 + 合法层 / 第三方放行 2 则 + 常量传播 3 则 + 其余绑定形态 2 则 + 先用后定 1 则 + import 别名回归 1 则 + CLI 入口 1 则；其余 20 则通过——全部是重绑清除 / 放行 / 站点 / 下标清除 / 不在口径内 / 回归锁定 / 真实树断言，其中 `getattr(self, "b")` 返回导入函数本身 1 则在旧门禁上已报边违规，绑定侧早已覆盖），恢复后 49 则全过。
- 探针（hidden_files/probe_adr517_layering_module_alias_indirect.py，旧口径结果见 hidden_files/probe_adr517_layering_module_alias_indirect_old.out，新口径结果见 hidden_files/probe_adr517_layering_module_alias_indirect_new.out）：P1–P6/P8/P9 旧为边 0 条、站点 1 条，新为边 1 条、站点 0 条；P7 旧为 0 条、新为边 1 条；P10/P12–P14 旧为边 0 条、站点 1 条，新为边 1 条、站点 0 条；P11 旧为 0 条、新为边 1 条；P15–P19 旧为 0 条、新为边 1 条；P20–P21 旧为边 0 条、站点 1 条，新为 0 条；P22 旧新均为 0 条；P23–P25/P28–P29 旧新均为边 0 条、站点 1 条；P26–P27 旧新均为站点 1 条；P30/P32–P35 旧新均为边 0 条、站点 1 条；P31 旧新均为 0 条；P36 旧为边 0 条、站点 1 条，新为边 1 条、站点 0 条；P37 旧新均为边 1 条；P38 旧为边 0 条、站点 1 条，新为边 1 条、站点 0 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/517）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（517 行，0 行差异；编号 001–517 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr517.txt`）：**7577 passed / 0 failed**（451.39s；上轮 7528/0，+49 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 别名只认单名右值：`h = self.obj`（别名经属性取得）不在口径内（ADR-503 同款）；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。
- 下标在属性路径中间（`d["k"].b.import_module`）不在口径内：基路径只认点分属性链，下标段不可还原——静态按未解析属性形报站点 1 条；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- `getattr(<基>, <非常量>)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字 / 属性链 / 下标形 / 调用形时（`getattr(f(), "g")(...)(...)` 的三重嵌套目标形）不在口径内；模块别名经 `getattr` 取得后调用（`getattr(d, "b").import_module(...)`，getattr 读属性、不是 dict 项）不在口径内——静态按未解析属性形报站点 1 条；下标调用形的基本身是下标形已由本轮收口；下标基下标形名字形（`im = d["b"]["import_module"]`）与下标形 getattr（`self.b["getattr"] (...)`）已由本轮收口；未绑定的下标基下标形（`d["b"]["import_module"] (...)`，`d["b"]` 未绑定）不在口径内，静态按未解析下标形报站点 1 条。
- 模块由成员名定，不按基模块校验：`getattr(self, "b").import_module`（`self.b` 是 builtins 别名）仍按 `("importlib", "import_module")` 判定——与单段分支（`b.import_module`，`b` 是 builtins 别名）同口径的既定过近似；运行时该调用即 AttributeError，不构成真实层间直引。
- 下标成员形是既定过近似：模块本身不可下标，`d["b"]["import_module"]` 与 `self.b["getattr"]` 运行时即 TypeError——门禁按其指代的成员判定，与 ADR-516 的下标成员形同口径。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-507 同款）；先用后定不传播只适用于常量名字链（全文件单趟近似，见 ADR-507）——属性 / 名字绑定是绑定收集先行、检查用终表，文件内任何位置的绑定对全文件调用可见（本轮 P36 锁定）。
- 分层门禁与执行面门禁的模块别名间接取得盲区：分层门禁已由本轮收口；执行面门禁同款形态（`getattr(self, "b").eval(...)` / `d["b"]["eval"] (...)` / `self.b["getattr"] (...)`）是下一轮候选；遗留链收口：478→…→516→517。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立。

## ARCHITECTURE.md 同步

- “分层门禁”节：口径扩展 ADR-516 后加 ADR-517；模块别名经 getattr / 下标间接取得段落加（`getattr(self, "b").import_module(...)` / `getattr(getattr(self, "b"), "import_module") (...)` / `d["b"]["import_module"] (...)` / `im = d["b"]["import_module"]` / `self.b["getattr"] (...)` / `d["b"]["getattr"] (...)` / `builtins["getattr"] (...)` / `b["getattr"] (...)` / `g = getattr(self, "b")` 后 `g.import_module(...)` / 双重嵌套 `getattr(getattr(self, "b"), "getattr")(importlib, "import_module") (...)`，可判定字面量走边规则、其余走站点白名单；`getattr(d, "b")` 不在口径内）；“下标形的基本身是下标形 / 下标形 getattr / 模块别名经 getattr 取得不在口径内”段落改为已收口，仅下标在属性路径中间仍不在口径内。
- “动态执行面门禁”节：执行面同款间接取得形态是下一轮候选。
