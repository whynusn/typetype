# ADR-516: 分层门禁模块别名经属性/下标持有收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（模块别名经属性/下标持有：`self.b = importlib` 后 `self.b.import_module(...)` / `d["b"] = importlib` 后 `d["b"].import_module(...)`）+ 新测试 `tests/test_adr516_layering_module_alias_attr.py` + 八处 CLI 文案断言同步 + ADR-516 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-498（分层门禁属性 / 下标目标收口）、ADR-503（分层门禁跨基名别名还原）、ADR-514（分层门禁嵌套属性基收口）、ADR-515（执行面门禁模块别名经属性 / 下标持有收口，同款设计搬到分层门禁）。本轮把读取侧补齐：绑定侧自 ADR-498 起即把 `self.b = importlib` 登记为属性 / 下标绑定表里的一元组模块别名，读取侧只认单段基路径的模块属性形，收口 ADR-515 的已知局限：模块别名本身经属性 / 下标持有、再经它取导入函数调用不在分层门禁口径内。

## 背景

模块别名经属性 / 下标持有是两条门禁链闭合后新找的自洽收口点：

- `self.b = importlib` 后 `self.b.import_module("backend.integration.x")`——绑定侧没有缺口：`_bind_attribute_target` 把右值解析为 `("importlib",)` 后登记进 `attr_bindings`（键 `(("self",), "b")`，值一元组模块别名，与二元组成员别名同表；下标目标 `d["b"] = importlib` 同款进 `sub_bindings`；解包 / `for` / `with` / 海象目标经同一条 `_bind_target` funnel，同款登记）。缺口全在读取侧：`_resolve_dynamic_expr` 的属性分支查 `attr_bindings[(("self", "b"), "import_module")]`（直接绑定的导入函数）与单段基路径的模块属性形（`importlib.import_module` / `il.import_module`），`self.b` 本身解析为 importlib 模块这一层够不着——可判定字面量被降级为未解析属性形、按站点收口（须登记），合法层与第三方目标也白白占一个登记位；链式名字（`im = self.b.import_module` 后 `im(...)`）与 `getattr` 经模块别名（`getattr(self.b, "import_module") (...)` / `self.b.getattr(importlib, "import_module") (...)`）更彻底：边规则与站点检查双双够不着，静默漏过（分层门禁有运行时门禁兜底，静态漏过只降级为运行时拦截，不像执行面那样彻底不可见——但静态是第一道防线，漏过即失去“提交前就报”的价值）。`d["b"].import_module(...)`（下标持有的模块别名）同款：调用 func 的基是 `Subscript`，连 `Name` / `Attribute` 的分支守卫都进不去。
- 同款盲区遍及全部读取点：下标成员形（`self.b["import_module"] (...)` / `im = self.b["import_module"]`，`_resolve_dynamic_expr` 的下标分支只认绑定表与单段基路径的模块别名下标形）、嵌套属性基（`self.obj.b = importlib` 后 `self.obj.b.import_module(...)`）、根别名处绑定并调用（`h = self` 后 `h.b = importlib` 再 `h.b.import_module(...)`）、`__import__`（`self.b = builtins` 后 `self.b.__import__(...)`）、import 别名（`import importlib as il` 后 `self.b = il`）、别名链（`b = importlib` 后 `self.b = b`）、经其他模块属性取得（`mod.holder.b = importlib` 后 `mod.holder.b.import_module(...)`）、首参经常量（`mod = "backend.integration.x"` 后 `self.b.import_module(mod)`）、成员名 / 下标键经常量（`k = "import_module"` 后 `getattr(self.b, k)(...)` / `self.b[k] (...)`）、双重嵌套（`getattr(self.b, "getattr")(importlib, "import_module") (...)`）——一律按不可见或降级收口。
- 读取侧一处改动覆盖全部判定点：属性 / 下标绑定表里值为一元组的条目就是（规范基路径，属性名 / 常量键）→ 模块的模块别名表（绑定侧自 ADR-498 起已存在，本轮不另建表、不改绑定收集）；新增 `_resolve_module_alias`（名字 / 属性 / 下标表达式是否解析为 importlib / builtins 模块）后，`_resolve_dynamic_expr`、`_is_getattr_func`、`_resolve_getattr_dynamic` 同款经它判定，不用逐个调用点打补丁。`_resolve_dynamic_expr` 的属性分支先查直接绑定（`self.b.import_module = importlib.import_module` 直接绑定仍优先），再查模块别名，两层不冲突。
- 重绑语义随模块别名复用既有清表函数：属性 / 下标目标重绑时 `_bind_attribute_target` / `_bind_subscript_target` 本就只清该键、路径上的对象被重绑时 `_drop_nested_bindings` 清掉路径之下的深层绑定、根名被重绑时 `_drop_base_bindings` 按路径首段清、下标键非常量时 `_drop_sub_bindings` 按基路径精确清——模块别名条目与危险绑定条目同表同键，清表语义天然一致，不用另写。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr516_layering_module_alias_attr.py，旧口径结果见 hidden_files/probe_adr516_layering_module_alias_attr_old.out，新口径结果见 hidden_files/probe_adr516_layering_module_alias_attr_new.out）：

- **模块别名经常量 18 处**（合成树，旧门禁）：属性 / 下标持有直接调用 / 嵌套属性基 / 根别名处绑定并调用 / `__import__` / import 别名 / 别名链 / 经其他模块属性取得 / 下标成员调用形 / 链式名字 / 下标基链式 / 下标成员名字形 / getattr 经模块别名 / getattr 经下标持有的模块别名 / getattr 经属性持有的 builtins / 双重嵌套 / 解包绑定，旧门禁 12 处为 0 条边违规 + 1 条站点违规（直接调用形与下标成员调用形、getattr 属性形），6 处为 0 条违规（链式名字 3 处、getattr 经模块别名 3 处——彻底静默），新门禁逐一报且仅报 1 条边违规（`presentation -> integration`，动态导入）、站点 0 条。
- **属性→名字链 1 处旧新均为 1 条边违规**：`h = self.b` 后 `h.import_module(...)`——`_bind_assignment` 的名字绑定分支自 ADR-498 起即把右值解析为 importlib 模块的名字记进 `aliases`，绑定侧早已覆盖，本轮只作回归锁定。
- **合法层 / 第三方 2 处**：`self.b.import_module("backend.ports.x")` 与 `self.b.import_module("os")`，旧门禁各报 1 条站点违规（未解析属性形占登记位），新门禁 0 条——可判定字面量走边规则后合法层与第三方目标不再占登记位。
- **重绑清除 6 处**：属性重绑为 `os` / 中间 `self.obj` 重绑 / 根名 `self` 重绑 / `self.obj.b` 重绑只清该键 / `del self.b` / 下标键非常量清掉该基路径的下标模块别名绑定，旧新均为边 0 条、站点 1 条——清除后调用退回未解析属性形（与未绑定同款），清除语义与单层一致并向深层延伸。
- **放行 / 未绑定 3 处**：成员名非导入（`getattr(self.b, "metadata")`）旧新均为 0 条；未绑定 `self.b.import_module(...)` 与非模块绑定（`self.b = os`）旧新均为边 0 条、站点 1 条。
- **非字面量首参 1 处旧新均为 1 条站点违规**：`self.b.import_module(name)`——模块别名还原后首参不可见，按站点收口。
- **不在口径内 6 处新旧一致**：下标在属性路径中间（`d["k"].b.import_module`，边 0 条、站点 1 条）/ 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，0 条）/ 模块别名经 `getattr` 取得（`getattr(self, "b").import_module(...)`，边 0 条、站点 1 条）/ 下标调用形的基本身是下标形（`d["b"]["import_module"] (...)`，边 0 条、站点 1 条）/ 下标基下标形名字形（`im = d["b"]["import_module"]`，0 条）/ 下标形 getattr（`self.b["getattr"] (...)`，0 条）——折叠与常量传播覆盖不到的形态仍不可见，不抛异常。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——模块别名持有形态不引入误报（真实树无此类动态导入调用点），登记表不用动；登记表键精确相等。

## 决定

1. **模块别名表就是属性 / 下标绑定表里值为一元组的条目**：不另建表——`self.b = importlib` 的键是 `(("self",), "b")`，`d["b"] = importlib` 的键是 `(("d",), "b")`，`self.obj.b = importlib` 的键是 `(("self", "obj"), "b")`；绑定侧自 ADR-498 起即按此登记（解包 / `for` / `with` / 海象目标经同一条 `_bind_target` funnel，同款登记；名字链 `h = self.b` / `self.b = self.c` 经 `_bind_assignment` / `_resolve_dynamic_expr` 同款还原为 importlib 别名）。本轮只补读取侧。
2. **新增 `_resolve_module_alias(node, aliases, attr_bindings, sub_bindings, base_aliases, const_strings)`**：名字 → `aliases` 表内一元组（原名 / import 别名，含 `_bind_assignment` 登记的属性 / 下标→名字链）；属性 / 下标 → 其（规范基路径，属性名 / 常量键）在 `attr_bindings` / `sub_bindings` 里的值是一元组模块别名（经 `_resolve_dynamic_expr` 判定）；其余返回 None。属性 / 下标节点本身的解析是严格变小的 AST，递归必终止。
3. **读取侧三处同款经 `_resolve_module_alias` 判定**：`_resolve_dynamic_expr`（属性分支：直接绑定命中优先，之后基解析为 importlib / builtins 模块且成员名是导入函数名 / `getattr` 时还原——模块由成员名定，`import_module` → importlib、`__import__` → builtins，与单段分支同口径；下标分支：绑定表命中优先，之后基是属性形且解析为 importlib / builtins 模块、键是导入函数名时按模块属性形判定）、`_is_getattr_func`（属性分支：直接绑定的 getattr 命中优先，之后 `func.attr == "getattr"` 且基解析为 builtins 模块时认；基解析为 importlib 时不认）、`_resolve_getattr_dynamic`（目标放宽为名字 / 属性链 / 下标形，属性绑定命中优先，之后目标解析为 importlib / builtins 模块时按成员名返回种类；成员名是 `"getattr"` 本身且基解析为 builtins 模块时返回 `"getattr"`，供双重嵌套的 Call 形递归判定）。
4. **不新增违规种类**：模块别名持有调用沿用既有三分法（可判定字面量走边规则、其余走站点白名单）；唯一变化是模块别名持有形态由“不可见 / 降级为站点”变为“可见”后的判定——禁层字面量由 0 条边违规变为边违规 1 条（旧站点 1 条随之消失）、合法层与第三方目标由站点 1 条变为 0 条、非字面量仍为站点 1 条、不可见形仍为 0 条。登记表键格式一字不动。
5. **重绑语义复用既有清表函数**：属性 / 下标目标重绑为非模块值只清该键；路径上的对象被重绑时其路径之下的深层绑定全部失效（`self.obj` 重绑清掉 `self.obj.b.*`）；根名本身被重绑清掉以该名为根的全部模块别名绑定（`self = other` 后 `self.b.import_module(...)` 不报边违规，只剩未解析属性形站点 1 条）；下标键非常量只清该基路径的下标模块别名绑定。模块别名条目与成员别名条目同表同键，清表语义天然一致。
6. **下标成员调用形由站点精化为边**：`self.b["import_module"] (...)` 仍按可判定字面量走边规则（种类不变——分层门禁的违规种类本就是边 / 站点两档，不设 `subscript:` 细分）；名字绑定形 `im = self.b["import_module"]` 经下标右值还原（调用形与名字形各走各的分支）；下标形的基本身是下标形（`d["b"]["import_module"] (...)` 与名字形 `im = d["b"]["import_module"]`）不在口径内，仍按未解析下标形 / 静默收口。
7. **登记制不变**：全仓仍只有沙箱 runner 的两处受限 `__import__`，登记表一字不动。
8. **CI 不用改**：`layering` job 已同步跑 `scripts/check_layering.py`（ADR-492）与 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤；CLI 文案 ADR-491/514 → ADR-491/516（8 个断言文件同步：`test_adr503/504/505/506/507/509/511/514` 各 1 处，`test_adr514` 另有模块文档字符串 1 处同款）。
9. **运行时门禁不动**：模块别名持有调用不改变 `find_spec` 路径——静态门禁是第一道防线，运行时门禁（`find_spec` 守卫 finder）只拦目标首次导入，与静态属性绑定无关；嵌套属性基的运行时拦截已由 ADR-498 的子进程测试锁死（exit 3），本轮不重复。
10. **执行面门禁不动**：本轮只改分层门禁；执行面门禁的模块别名经属性 / 下标持有已由 ADR-515 收口，两条链至此全部闭合（478 → 516）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_resolve_module_alias`（模块解析）+ `_resolve_dynamic_expr` 属性 / 下标分支 / `_is_getattr_func` 属性分支 / `_resolve_getattr_dynamic` 同款经它判定 + `_Bindings` 文档字符串（一元组值即模块别名）+ 模块 / 违规文案 / CLI 文档字符串与文案 ADR-491/514 → ADR-491/516 + 已知局限段落同步（`self.b = importlib` 已收口；执行面同款已由 ADR-515 收口） |
| `tests/test_adr516_layering_module_alias_attr.py`（新） | 48 则：模块别名直接调用×8、链式 / 下标成员形×5、getattr 经模块别名×6、属性→名字链×1、其余绑定形态×4、常量传播×3、重绑清除×6、放行×5、站点×1、不在口径内×6、真实树/登记表×2、脚本入口×1 |
| `tests/test_adr503_layering_cross_base_alias.py` / `tests/test_adr504_layering_const_strings.py` / `tests/test_adr505_layering_nested_getattr.py` / `tests/test_adr506_layering_import_first_arg_const.py` / `tests/test_adr507_layering_const_name_chain.py` / `tests/test_adr509_layering_const_fold.py` / `tests/test_adr511_layering_const_fold_extended.py` / `tests/test_adr514_layering_nested_attr_base.py` | 脚本入口断言的 CLI 文案 ADR-491/514 → ADR-491/516（各 1 处；`test_adr514` 另有模块文档字符串 1 处同款） |
| `docs/decisions/516-layering-module-alias-attr.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 516 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：口径扩展 ADR-516、模块别名经属性 / 下标持有段落 + 重绑语义同步；“动态执行面门禁”节：“分层门禁的模块别名持有同款形态待 ADR-516 收口”改为已收口 |
| `AGENTS.md` §8 | 分层门禁属性 / 下标陷阱条目同步（模块别名经属性 / 下标持有自 ADR-516 起按模块属性形判定）；动态执行面门禁陷阱条目同步（分层门禁同款已收口，遗留链 478→516） |

## 验证

- 目标测试：`tests/test_adr516_layering_module_alias_attr.py` **48 passed**（其中本轮新增 48 则）；分层 + 执行面门禁套件合跑 **840 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`，上轮 791 passed / 1 skipped，+48 恰为本轮新增，另 1 则既有 Qt 跳过项本次通过——`LD_LIBRARY_PATH` 含 qtlibs 兜底后可用，与改动无关）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py tests/test_adr506_layering_import_first_arg_const.py tests/test_adr507_layering_const_name_chain.py tests/test_adr509_layering_const_fold.py tests/test_adr511_layering_const_fold_extended.py tests/test_adr514_layering_nested_attr_base.py` 后，新测试文件 29 则失败（26 则为本轮新增的边规则断言——模块别名直接调用 / 链式 / getattr / 解包 / 常量传播各若干——加合法层 / 第三方放行 2 则与 CLI 入口 1 则；其余 19 则通过——全部是重绑清除 / 放行 / 站点 / 不在口径内 / 真实树断言，其中属性→名字链 1 则在旧门禁上已报边违规，绑定侧早已覆盖），恢复后 48 则全过。
- 探针（hidden_files/probe_adr516_layering_module_alias_attr.py，旧口径结果见 hidden_files/probe_adr516_layering_module_alias_attr_old.out，新口径结果见 hidden_files/probe_adr516_layering_module_alias_attr_new.out）：P1–P8/P12–P13/P18 旧为边 0 条、站点 1 条，新为边 1 条、站点 0 条；P9–P11/P14–P16 旧为 0 条、新为边 1 条；P17 旧新均为边 1 条；P19–P20 旧为边 0 条、站点 1 条，新为 0 条；P21 旧新均为站点 1 条；P22–P27 旧新均为边 0 条、站点 1 条；P28 旧新均为 0 条；P29–P30 旧新均为边 0 条、站点 1 条；P31–P34 旧新均为边 0 条、站点 1 条；P35–P36 旧新均为 0 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/516）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（516 行，0 行差异；编号 001–516 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr516.txt`）：**7528 passed / 0 failed**（上轮 7480/0，+48 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 别名只认单名右值：`h = self.obj`（别名经属性取得）不在口径内（ADR-503 同款）；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。
- 下标在属性路径中间（`d["k"].b.import_module`）不在口径内：基路径只认点分属性链，下标段不可还原——静态按未解析属性形报站点 1 条；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- `getattr(<基>, <非常量>)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字 / 属性链 / 下标形时（`getattr(f(), "g")(...)(...)` 的三重嵌套目标形）不在口径内；模块别名经 `getattr` 取得后调用（`getattr(self, "b").import_module(...)`，`_resolve_getattr_dynamic` 对命中为模块别名的属性绑定返回 None 的既定口径）不在口径内——静态按未解析属性形报站点 1 条；下标调用形的基本身是下标形（`d["b"]["import_module"] (...)`）不在口径内，静态按未解析下标形报站点 1 条；下标基下标形名字形（`im = d["b"]["import_module"]`）与下标形 getattr（`self.b["getattr"] (...)`）不在口径内——静态放行，运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- 模块由成员名定，不按基模块校验：`self.b.import_module`（`self.b` 是 builtins 别名）仍按 `("importlib", "import_module")` 判定——与单段分支（`b.import_module`，`b` 是 builtins 别名）同口径的既定过近似；运行时该调用即 AttributeError，不构成真实层间直引。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-507 同款）；先用后定不传播（全文件单趟近似，见 ADR-501）；快照语义是近似（与 ADR-507/509/511 的重绑语义同一近似口径）。
- 分层门禁与执行面门禁的模块别名持有盲区至此全部收口；遗留链收口：478→…→515→516。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立。

## ARCHITECTURE.md 同步

- “分层门禁”节：口径扩展 ADR-514 后加 ADR-516；属性 / 下标绑定段落加模块别名经属性 / 下标持有（`self.b = importlib` 后 `self.b.import_module(...)`、`d["b"] = importlib` 后 `d["b"].import_module(...)`、`self.obj.b = importlib` 后 `self.obj.b.import_module(...)`、`self.b = builtins` 后 `self.b.__import__(...)`，可判定字面量走边规则、其余走站点白名单；链式名字与 getattr 经模块别名同款；下标成员形 `self.b["import_module"] (...)` 同款）；重绑语义段落加模块别名清表语义（根名重绑清掉以该名为根的全部模块别名绑定；下标键非常量只清该基路径的下标模块别名绑定）；“下标形的基本身是下标形 / 模块别名经 getattr 取得 / 下标在属性路径中间不在口径内”段落同步。
- “动态执行面门禁”节：“分层门禁的模块别名持有同款形态待 ADR-516 收口”改为已由 ADR-516 收口。
