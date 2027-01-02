# ADR-515: 执行面门禁经属性/下标持有的模块别名收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（模块别名经属性/下标持有：`self.b = builtins` 后 `self.b.eval(...)` / `d["b"] = builtins` 后 `d["b"].eval(...)`）+ 新测试 `tests/test_adr515_dynamic_exec_module_alias_attr.py` + ADR-500 测试一则翻转 + 四处 CLI 文案断言同步 + ADR-515 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-500（执行面门禁属性/下标目标收口）、ADR-502（执行面跨基名别名还原）、ADR-513（执行面门禁嵌套属性基收口）。本轮把读取侧补齐：绑定侧自 ADR-500 起即把 `self.b = builtins` 登记为属性/下标绑定表里的 "builtins" 值，读取侧只认单名 builtins 基，收口 ADR-513 的已知局限：模块对象本身经属性/下标持有、再经它取危险名调用不在执行面口径内。

## 背景

模块别名经属性/下标持有是两条门禁链闭合后新找的自洽收口点：

- `self.b = builtins` 后 `self.b.eval(...)`——绑定侧没有缺口：`_bind_attribute_target` 把右值解析为 "builtins" 后登记进 `attr_bindings`（键 `(("self",), "b")`，值 "builtins"，与危险种类 / "getattr" 同表；下标目标 `d["b"] = builtins` 同款进 `sub_bindings`；解包/`for`/`with`/海象目标经同一条 `_bind_target` funnel，同款登记）。缺口全在读取侧：`_call_kind` 的属性分支查 `attr_bindings[(("self", "b"), "eval")]`（直接绑定的危险函数）与单名 `_is_builtins_name`，`self.b` 本身解析为 builtins 模块这一层够不着，执行调用被静默漏过（执行面无站点概念，不可见即不报，比降级更彻底）。`d["b"].eval(...)`（下标持有的模块别名）同款：调用 func 的基是 `Subscript`，连 `Name`/`Attribute` 的分支守卫都进不去。
- 同款盲区遍及全部读取点：链式名字（`ev = self.b.eval` 后 `ev(...)`，右值还原走 `_resolve_value` 的属性分支）、`getattr` 经模块别名（`getattr(self.b, "eval") (...)` / `self.b.getattr(builtins, "eval") (...)`，`_resolve_getattr_call` 的目标只认单名 builtins、`_is_getattr_expr` 的属性分支只认直接绑定的 getattr）、下标成员名字形（`ev = self.b["eval"]`，`_resolve_value` 的下标分支只认绑定表与 `__builtins__` 形）、`compile`/`exec`（`self.b.compile(...)` / `self.b.exec(...)`）、`__builtins__`（`self.b = __builtins__`）、import 别名（`import builtins as bi` 后 `self.b = bi`）、别名链（`b = builtins` 后 `self.b = b`）、嵌套属性基（`self.obj.b` / `mod.holder.b`）、根别名处绑定并调用（`h = self.obj` 后 `h.b = builtins` 再 `h.b.eval(...)`）——一律按不可见收口。
- 读取侧一处改动覆盖全部判定点：属性/下标绑定表里值为 "builtins" 的条目就是（规范基路径，属性名/常量键）→ 模块的模块别名表（绑定侧自 ADR-500 起已存在，本轮不另建表、不改绑定收集）；新增 `_resolve_module`（名字/属性/下标表达式是否解析为 builtins 模块）后，`_resolve_value`、`_is_getattr_expr`、`_resolve_getattr_call`、`_call_kind` 的属性/下标分支同款经它判定，不用逐个调用点打补丁。`_resolve_value` 的属性/下标分支先查直接绑定（`self.b.eval = eval` 直接绑定仍优先，种类 "attr:eval" 不变），再查模块别名（种类 "builtins.eval"），两层不冲突。
- 重绑语义随模块别名复用既有清表函数：属性/下标目标重绑时 `_bind_attribute_target`/`_bind_subscript_target` 本就只清该键、路径上的对象被重绑时 `_drop_nested_bindings` 清掉路径之下的深层绑定、根名被重绑时 `_drop_base_bindings` 按路径首段清、下标键非常量时 `_drop_sub_bindings` 按基路径精确清——模块别名条目与危险绑定条目同表同键，清表语义天然一致，不用另写。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr515_exec_module_alias_attr.py，旧口径结果见 hidden_files/probe_adr515_exec_module_alias_attr_old.out，新口径结果见 hidden_files/probe_adr515_exec_module_alias_attr_new.out）：

- **模块别名经常量 18 处**（合成树，旧门禁）：属性/下标持有直接调用 / 嵌套属性基 / 根别名处绑定并调用 / 链式名字 / getattr 经模块别名 / `__builtins__` / compile / exec / 经其他模块属性取得 / 别名链 / import 别名 / 下标成员名字形 / 下标基 getattr / 双重嵌套 / 属性→名字链，旧门禁 18 处均为 0 条（执行面无站点概念，不可见即不报），新门禁逐一报且仅报 1 条执行违规（`builtins.eval` / `builtins.compile` / `builtins.exec` / `eval` / `getattr-builtins:eval`）。
- **属性→名字链 1 处旧新均为 1 条**：`h = self.b` 后 `h.eval(...)`——`_bind_name` 的 builtins 别名登记分支自 ADR-500 起即把右值解析为 builtins 模块的名字记进 `builtins_names`，绑定侧早已覆盖，本轮只作回归锁定。
- **重绑清除 / 放行 9 处**：属性重绑为 `os` / `print` / 中间 `self.obj` 重绑 / 根名 `self` 重绑 / `self.obj.b` 重绑只清该键 / 下标键非常量清掉该基路径的下标模块别名绑定 / `del self.b` / 成员名非危险（`getattr(self.b, "open")`）/ 未绑定 `self.b.eval(...)`，旧新均为 0 条——清除语义与单层一致并向深层延伸；下标调用形 `self.b["eval"] (...)` 旧新均为 1 条（种类 `subscript:eval` 不变）。
- **不在口径内 4 处新旧一致**：下标在属性路径中间（`d["k"].b.eval`）/ 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，外层调用的目标不是名字）/ 模块别名经 `getattr` 取得（`getattr(self, "b").eval(...)`）/ 下标调用形的基本身是下标形（`d["b"]["eval"] (...)`），旧新均为 0 条——折叠与常量传播覆盖不到的形态仍不可见，不抛异常。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——模块别名持有形态不引入误报（真实树无此类执行调用点），登记表不用动；登记表键精确相等（runner 的两处调用）。

## 决定

1. **模块别名表就是属性/下标绑定表里值为 "builtins" 的条目**：不另建表——`self.b = builtins` 的键是 `(("self",), "b")`，`d["b"] = builtins` 的键是 `(("d",), "b")`，`self.obj.b = builtins` 的键是 `(("self", "obj"), "b")`；绑定侧自 ADR-500 起即按此登记（解包/`for`/`with`/海象目标经同一条 `_bind_target` funnel，同款登记；名字链 `h = self.b` / `self.b = self.c` 经 `_bind_name` / `_resolve_value` 同款还原为 builtins 别名）。本轮只补读取侧。
2. **新增 `_resolve_module(node, bindings)`**：名字 → `builtins_names` 表内即 "builtins"（原名/`__builtins__`/import 别名，含 `_bind_name` 登记的属性/下标→名字链）；属性/下标 → 其（规范基路径，属性名/常量键）在 `attr_bindings`/`sub_bindings` 里的值是 "builtins"（经 `_resolve_value` 判定）；其余返回 None。属性/下标节点本身的解析是严格变小的 AST，递归必终止。
3. **读取侧四处同款经 `_resolve_module` 判定**：`_resolve_value`（属性分支：直接绑定命中优先，之后基解析为 builtins 模块且成员名是危险名/`getattr` 时还原；下标分支：绑定表与 `__builtins__` 形命中优先，之后基解析为 builtins 模块且键是危险名时名字绑定形按危险名还原）、`_is_getattr_expr`（属性分支：直接绑定的 getattr 命中优先，之后 `func.attr == "getattr"` 且基解析为 builtins 模块时认）、`_resolve_getattr_call`（目标放宽为名字/属性链/下标形，属性绑定命中优先，之后目标解析为 builtins 模块时按 "builtins" 路径解析成员名）、`_call_kind`（属性分支：直接绑定命中优先，之后基解析为 builtins 模块且成员名是危险名时报 "builtins.\<种类>"；下标分支一字不动）。
4. **不新增违规种类**：模块别名持有调用沿用既有种类编码（builtins 属性形 `builtins.eval` 等、链式名字还原后裸名 `eval`、getattr 即时调用形 `getattr-builtins:eval`、下标调用形 `subscript:eval`）；唯一变化是模块别名持有形态由“不可见”变为“可见”后的判定——危险名由 0 条变为执行违规 1 条、非危险名仍为 0 条、不可见形仍为 0 条。登记表键格式一字不动。
5. **重绑语义复用既有清表函数**：属性/下标目标重绑为非 builtins 只清该键；路径上的对象被重绑时其路径之下的深层绑定全部失效（`self.obj` 重绑清掉 `self.obj.b.*`）；根名本身被重绑清掉以该名为根的全部模块别名绑定（`self = other` 后 `self.b.eval(...)` 不报；`h = self.obj` 在后一方法里重建是根名重绑，同样清掉 h 根的模块别名绑定）；下标键非常量只清该基路径的下标模块别名绑定。模块别名条目与危险绑定条目同表同键，清表语义天然一致。
6. **下标调用形种类不变**：`self.b["eval"] (...)` 仍按站点收口（种类 `subscript:eval`），不因基解析为 builtins 模块而改成 `builtins.eval`；名字绑定形 `ev = self.b["eval"]` 经下标右值还原（种类 `eval`），调用形与名字形各走各的分支。
7. **登记制不变**：全仓仍只有沙箱 runner 的两处执行调用，登记表一字不动。
8. **CI 不用改**：`layering` job 已同步跑 `scripts/check_dynamic_exec.py`（ADR-492/499），口径扩展不新增步骤；CLI 文案 ADR-513 → ADR-515（4 个断言文件同步：`test_adr508_dynamic_exec_const_name_chain.py` 与 `test_adr510_dynamic_exec_const_fold.py` 与 `test_adr512_dynamic_exec_const_fold_extended.py` 与 `test_adr513_dynamic_exec_nested_attr_base.py` 各 2 处）。
9. **运行时门禁不动**：模块别名持有调用不走 `find_spec` 之外的路径——静态门禁是执行面的唯一防线，运行时门禁（`find_spec` 守卫 finder）只拦动态导入，与静态属性绑定无关。
10. **分层门禁不动**：本轮只改执行面；分层门禁的同款形态（模块别名经属性/下标持有：`self.b = importlib` 后 `self.b.import_module(...)` 等）待 ADR-516 按本轮同款收口——分层门禁有运行时门禁兜底，优先级低于无兜底的执行面。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | 新增 `_resolve_module`（模块解析）+ `_resolve_value` 属性/下标分支 / `_is_getattr_expr` 属性分支 / `_resolve_getattr_call` / `_call_kind` 属性分支同款经它判定 + 模块 / 违规文案 / CLI 文档字符串与文案 ADR-513 → ADR-515 + 已知局限段落同步（`self.b = builtins` 已收口；分层门禁嵌套属性基已由 ADR-514 收口） |
| `tests/test_adr515_dynamic_exec_module_alias_attr.py`（新） | 48 则：模块别名直接调用×12、解包/`for`/`with`/海象×4、链式名字×5、getattr 经模块别名×6、重绑清除/放行×13、不在口径内×5、真实树/登记表×2、脚本入口×1 |
| `tests/test_adr500_dynamic_exec_attr_subscript.py` | 一则原“不在口径内”测试翻转：模块别名经属性取得改为报 1 条 `builtins.eval` 断言 + 模块文档字符串同步（`self.b = builtins` 已由 ADR-515 收口；嵌套属性基已由 ADR-513 收口） |
| `tests/test_adr508_dynamic_exec_const_name_chain.py` / `tests/test_adr510_dynamic_exec_const_fold.py` / `tests/test_adr512_dynamic_exec_const_fold_extended.py` / `tests/test_adr513_dynamic_exec_nested_attr_base.py` | 脚本入口断言的 CLI 文案 ADR-513 → ADR-515（各 2 处） |
| `docs/decisions/515-dynamic-exec-module-alias-attr.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 515 行） |
| `docs/ARCHITECTURE.md` | “动态执行面门禁”节：口径扩展 ADR-515、模块别名经属性/下标持有段落 + 重绑语义同步 + 已知局限更新（分层门禁同款待 ADR-516） |
| `AGENTS.md` §8 | 动态执行面门禁陷阱条目同步（模块别名经属性/下标持有自 ADR-515 起按 builtins 属性形判定；分层门禁同款待 ADR-516） |

## 验证

- 目标测试：`tests/test_adr515_dynamic_exec_module_alias_attr.py` **48 passed**（其中本轮新增 48 则）+ `tests/test_adr500_dynamic_exec_attr_subscript.py` 翻转后全过；分层 + 执行面门禁套件合跑 **791 passed / 1 skipped**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`，上轮 744 passed，+48 恰为本轮新增；skipped 1 则为既有的 Qt 共享库缺失跳过，`test_adr493_layering_runtime_guard.py`，与改动无关）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py tests/test_adr500_dynamic_exec_attr_subscript.py tests/test_adr508_dynamic_exec_const_name_chain.py tests/test_adr510_dynamic_exec_const_fold.py tests/test_adr512_dynamic_exec_const_fold_extended.py tests/test_adr513_dynamic_exec_nested_attr_base.py` 后，新测试文件 26 则失败（25 则为本轮新增的危险形态断言——模块别名直接调用 / 解包 / `for` / 链式 / getattr / 下标成员名字形各若干——加 CLI 入口 1 则；其余 22 则通过——全部是放行/重绑/不在口径内/真实树/登记表断言，旧门禁对新形态按旧口径判定；其中属性→名字链 1 则在旧门禁上已报，绑定侧早已覆盖），恢复后 48 则全过。
- 探针（hidden_files/probe_adr515_exec_module_alias_attr.py，旧口径结果见 hidden_files/probe_adr515_exec_module_alias_attr_old.out，新口径结果见 hidden_files/probe_adr515_exec_module_alias_attr_new.out）：P1–P18 旧为 0 条、新为 1 条，P19 旧新均为 1 条，P20–P23/P25–P28 旧新均为 0 条，P24 旧新均为 1 条（种类 `subscript:eval` 不变），P29–P32 不在口径内旧新均为 0 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-515）”）；`python3 scripts/check_layering.py` 同样 exit 0（分层门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（515 行，0 行差异；编号 001–515 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr515.txt`）：**7480 passed / 0 failed**（上轮 7432/0，+48 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 别名经属性取得后跨基调用不在口径内：`self.obj.ev = eval` 后 `h = self.obj` 再 `h.ev(...)`（ADR-502 同款只认单名右值；本轮 E8 是在同一别名根 `h` 处绑定并调用，不跨基）；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性/下标绑定同款）。
- 根名重绑的既定近似：`h = self.obj` 在后一方法里重建是根名重绑，清掉 h 根的模块别名绑定——同一别名根处的绑定跨方法复用须以不重建别名为前提（ADR-513 的 `h = self` 同款不受影响，因为绑定落在规范基 `self` 名下）。
- 下标在属性路径中间（`d["k"].b.eval`）不在口径内：基路径只认点分属性链，下标段不可还原——静态放行；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- `getattr(<基>, <非常量>)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字/属性链/下标形时（`getattr(f(), "g")(...)(...)` 的三重嵌套目标形）不在口径内；模块别名经 `getattr` 取得后调用（`getattr(self, "b").eval(...)`，`_resolve_getattr_call` 对命中为 "builtins" 的属性绑定返回 None 的既定口径）不在口径内；下标调用形的基本身是下标形（`d["b"]["eval"] (...)`）不在口径内——执行调用不走 `find_spec`，没有运行时兜底，靠 code review 补位。
- 名字链只认单名右值：属性/下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-508 同款）；先用后定不传播（全文件单趟近似，见 ADR-501）；快照语义是近似（与 ADR-501/508/510 的重绑语义同一近似口径）。
- 分层门禁（`check_layering.py`）的模块别名经属性/下标持有仍不在口径内，待 ADR-516 按本轮同款收口；分层门禁有运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立；遗留链收口：478→…→513→514→515；至此执行面门禁的模块别名持有盲区全部收口，分层门禁同款形态是下一轮候选。

## ARCHITECTURE.md 同步

- “动态执行面门禁”节：口径扩展 ADR-513 后加 ADR-515；属性/下标绑定段落加模块别名经属性/下标持有（`self.b = builtins` 后 `self.b.eval(...)`、`d["b"] = builtins` 后 `d["b"].eval(...)`，种类 `builtins.eval`；链式名字与 getattr 经模块别名同款；下标调用形种类 `subscript:eval` 不变）；重绑语义段落加模块别名清表语义（根名重绑清掉以该名为根的全部模块别名绑定；下标键非常量只清该基路径的下标模块别名绑定）；“别名经属性取得仍不在口径内”改为仅跨基调用仍不在口径内（分层门禁同款待 ADR-516）。
