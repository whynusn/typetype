# ADR-514: 分层门禁嵌套属性基收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（嵌套属性基：`self.obj.im` / `mod.holder.im` / `self.obj["im"]`）+ 新测试 `tests/test_adr514_layering_nested_attr_base.py` + ADR-498 测试一则翻转 + 七处 CLI 文案断言同步 + ADR-514 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-498（分层门禁属性 / 下标目标收口）、ADR-503（分层门禁跨基名别名还原）、ADR-513（执行面门禁嵌套属性基收口，同款设计搬到分层门禁）。本轮把 ADR-498 的（基名，属性名 / 常量键）绑定键推广为（规范基路径，属性名 / 常量键），收口 ADR-498/500/501/502/503/505/506/507/508/509/510/511/512/513 的已知局限：嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）不在分层门禁口径内。

## 背景

嵌套属性基是分层门禁最后一处成体系的盲区：

- `self.obj.im = importlib.import_module` 后 `self.obj.im("backend.integration.x")`——属性目标的基是 `Attribute`（`self.obj`），`_bind_attribute_target` 只认 `Name` 基，绑定根本没登记，调用点的 `_resolve_dynamic_expr` 属性分支同样只认 `Name` 基，禁层边被静默漏过（分层门禁有运行时门禁兜底，静态漏过只降级为运行时拦截，不像执行面那样彻底不可见——但静态是第一道防线，漏过即失去“提交前就报”的价值）。`mod.holder.im`（经其他模块属性取得）同款：基是两段属性链，同样够不着。
- 同款盲区遍及全部绑定与调用点：下标绑定（`self.obj["im"] = importlib.import_module` 后 `self.obj["im"] (...)`）、链式名字（`im2 = self.obj.im` 后 `im2(...)`，右值还原走 `_resolve_dynamic_expr` 的属性分支）、`getattr` 经嵌套基（`getattr(self.obj, "im") (...)` / `self.obj.g = getattr` 后 `self.obj.g(importlib, "import_module") (...)` / 双重嵌套 `getattr(self.obj, "g")(importlib, "import_module") (...)`）、常量键 / 成员名经嵌套基（`k = "im"` 后 `getattr(self.obj, k)` / `self.obj[k] = importlib.import_module`）、首参经常量（`mod = "backend.integration.x"` 后 `self.obj.im(mod)`）——一律按不可见收口。
- 绑定键是一处改动覆盖全部判定点的关键：属性 / 下标绑定与名字 / 属性 / 下标调用、`getattr` 解析共用同一张 `attr_bindings` / `sub_bindings` 表，键从（基名，属性名 / 常量键）推广为（规范基路径，属性名 / 常量键）后，一处扩展覆盖全部绑定与调用点，不用逐个调用点打补丁；基路径是根名经基别名还原后的点分链（`h = self` 后 `h.obj.im` 落在 `("self", "obj")` 名下），与 ADR-503 的跨基名别名还原天然组合。
- 重绑语义随路径加深一层：单层只清该键 / 该基全部绑定；嵌套路径上的对象被重绑时，其路径之下的深层绑定必须同样失效——`self.obj` 重绑后 `self.obj.im` 不再指旧对象，`self.obj.im` 重绑后 `self.obj.im.sub` 同样失效；根名本身被重绑时以该名为根的全部路径失效。不加这一层，深层绑定会在对象替换后继续误报。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr514_layering_nested_attr_base.py，旧口径结果见 hidden_files/probe_adr514_layering_nested_attr_base_old.out，新口径结果见 hidden_files/probe_adr514_layering_nested_attr_base_new.out）：

- **嵌套属性基经常量 16 处**（合成树，旧门禁）：属性绑定直接调用 / `__import__` / 经其他模块属性取得 / 三级嵌套 / 链式名字 / `getattr` 成员名 / getattr 经属性取得 / 双重嵌套 / 下标绑定 / 下标 getattr / 下标绑定键经常量 / 根别名绑定 / 根别名调用 / 深层绑定，旧门禁 16 处均为 0 条（分层门禁无执行面那样的“不可见即不报”——未解析的属性形本应按站点收口，但 `self.obj.im` 的成员名 `im` 不是导入函数名，边规则与站点检查双双够不着），新门禁逐一报且仅报 1 条边违规（`presentation -> integration`，动态导入）。
- **重绑清除 7 处**：属性重绑为 `print` / 中间 `self.obj` 重绑 / 根名 `self` 重绑 / 深层绑定随中间重绑失效 / `del self.obj.im`，旧新均为 0 条——清除语义与单层一致并向深层延伸。
- **非导入名 / 未绑定 2 处**：`self.obj.x = print` / 未绑定的 `obj.im(...)`，旧新均为 0 条——非导入名仍不报，未绑定的属性形仍不管（属性名不是导入函数名）。
- **不在口径内 4 处新旧一致**：别名经属性取得（`h = self.obj` 后 `h.im(...)`，ADR-503 同款只认单名右值）/ 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，外层调用的目标不是名字）/ 下标在属性路径中间（`d["k"].im`）/ `getattr(self.obj, name)` 成员名非常量，旧新均为 0 条——折叠与常量传播覆盖不到的形态仍不可见，不抛异常。
- **站点维度 2 处**：`self.obj.im(name)` 非字面量首参旧 0 条、新 1 条站点违规（嵌套绑定还原后首参不可见，按站点收口）；未解析的嵌套下标形 `self.obj["import_module"] (...)` 旧新均为 1 条站点违规（下标分支本就与基形态无关，字面量也不豁免）。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——嵌套属性基常量形不引入误报（真实树无此类动态导入调用点），登记表不用动；登记表键精确相等。

## 决定

1. **绑定键推广为（规范基路径，属性名 / 常量键）**：`attr_bindings` / `sub_bindings` 的键首段由基名改为基路径元组——`self.im` 的键是 `(("self",), "im")`，`self.obj.im` 的键是 `(("self", "obj"), "im")`，`self.a.b.c.im` 的键是 `(("self", "a", "b", "c"), "im")`；下标绑定同款（`self.obj["im"]` 的键是 `(("self", "obj"), "im")`）。单层形态的键只是路径长度为 1 的特例，旧测试一字不用改（除 ADR-498 一则翻转）。
2. **基路径解析 `_resolve_attr_path(node, base_aliases)`**：`Name` → （规范基名，），根名经基别名表还原（`h = self` 后 `h.obj` 落在 `("self", "obj")`）；`Attribute` → 递归解析其 value 后追加本属性名；value 是下标 / 调用等其余形态时返回 None（下标在路径中间 `d["k"].im` 不在口径内）。属性 / 下标绑定目标、右值还原、getattr 解析、调用判定全部经它取路径，一处改动覆盖全部判定点。
3. **重绑语义向深层延伸**：新增 `_drop_nested_bindings(path)`——清掉基路径在 `path` 之下（含 `path` 本身）的全部属性 / 下标绑定；属性目标绑定（`_bind_attribute_target`）与 `del`（`_clear_target` 属性分支）在登记 / 清除该键之后调它（`self.obj.im = print` 之后 `self.obj.im.sub` 失效）；`_drop_base_bindings(name)` 改为按路径首段清（根名 `self` 重绑清掉 `self.obj.im` 等全部嵌套路径）；`_drop_sub_bindings(path)` 改为按基路径精确清（下标键非常量只清该路径的下标绑定，不碰属性绑定与更深路径）。
4. **调用判定点同款按路径查表**：`_resolve_dynamic_expr`（属性 / 下标右值还原，链式 `im2 = self.obj.im` 与 `im2 = self.obj["im"]` 经它还原）、`_is_getattr_func`（属性 / 下标形 getattr）、`_resolve_getattr_dynamic`（目标是名字或属性链，`getattr(self.obj, "im")` / `getattr(self.obj, "g")` 同款）全部改走 `_resolve_attr_path`；模块属性形（`importlib.import_module` / `il.import_module` / `builtins.getattr` / `b["__import__"]`）只认单段基路径（`self.obj.getattr` 不是 builtins 属性，`self.obj["__import__"]` 不是模块属性形，除非绑定表命中），其余分支一字不动。
5. **不新增违规种类**：嵌套基调用沿用既有三分法（可判定字面量走边规则、其余走站点白名单）；唯一变化是嵌套基名字由“不可见”变为“可见”后的判定——禁层字面量由 0 条变为边违规 1 条、合法层与第三方目标仍为 0 条、非字面量由 0 条变为站点违规 1 条、不可见形仍为 0 条。登记表键格式一字不动。
6. **登记制不变**：全仓仍只有沙箱 runner 的两处受限 `__import__`，登记表一字不动。
7. **CI 不用改**：`layering` job 已同步跑 `scripts/check_layering.py`（ADR-492）与 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤；CLI 文案 ADR-491/511 → ADR-491/514（7 个断言文件同步：`test_adr503/504/505/506/507/509/511` 各 1 处）。
8. **运行时门禁不动**：嵌套属性基调用不改变 `find_spec` 路径——静态门禁是第一道防线，运行时门禁（`find_spec` 守卫 finder）只拦目标首次导入，与静态属性绑定无关；嵌套属性基的运行时拦截已由 ADR-498 的子进程测试锁死（exit 3），本轮不重复。
9. **执行面门禁不动**：本轮只改分层门禁；执行面门禁的嵌套属性基已由 ADR-513 收口，两条链至此全部闭合（478 → 514）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_resolve_attr_path`（基路径解析）+ `_drop_nested_bindings`（路径之下清表）+ 键类型推广为（基路径，属性名 / 常量键）+ `_drop_base_bindings` 按路径首段清 + `_drop_sub_bindings` 按基路径精确清 + `_bind_attribute_target` / `_bind_subscript_target` / `_clear_target` / `_resolve_dynamic_expr` / `_is_getattr_func` / `_resolve_getattr_dynamic` 同款按路径查表 + 模块 docstring（ADR-498 段落 + ADR-514 段落）+ CLI 文案 ADR-491/511 → ADR-491/514 |
| `tests/test_adr514_layering_nested_attr_base.py`（新） | 41 则：嵌套属性基绑定直接调用×6、链式 / getattr 经嵌套基×6、嵌套基下标绑定×3、根别名经嵌套基×4、重绑清除语义×8、放行×4、站点×3、不在口径内×4、真实树×2、脚本入口×1 |
| `tests/test_adr498_layering_attribute_subscript.py` | 一则原“不在口径内”测试翻转：嵌套属性基改为报 1 条边违规断言 + 模块文档字符串同步（`self.obj.im` 已由 ADR-514 收口；`mod.holder.im` 同款）+ 运行时测试文档字符串同步（静态口径外 → 静态自 ADR-514 起同样报边违规） |
| `tests/test_adr503_layering_cross_base_alias.py` / `tests/test_adr504_layering_const_strings.py` / `tests/test_adr505_layering_nested_getattr.py` / `tests/test_adr506_layering_import_first_arg_const.py` / `tests/test_adr507_layering_const_name_chain.py` / `tests/test_adr509_layering_const_fold.py` / `tests/test_adr511_layering_const_fold_extended.py` | 脚本入口断言的 CLI 文案 ADR-491/511 → ADR-491/514（各 1 处） |
| `docs/decisions/514-layering-nested-attr-base.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 514 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：口径扩展 ADR-514、嵌套属性基段落 + 重绑深层清除语义同步；“动态执行面门禁”节：“分层门禁的嵌套属性基同款形态待后续轮次”改为已收口 |
| `AGENTS.md` §8 | 分层门禁属性 / 下标陷阱条目同步（嵌套属性基自 ADR-514 起按绑定还原判定）；动态执行面门禁陷阱条目同步（分层门禁同款已收口） |

## 验证

- 目标测试：`tests/test_adr514_layering_nested_attr_base.py` **41 passed**（其中本轮新增 41 则）+ `tests/test_adr498_layering_attribute_subscript.py` 翻转后全过；分层 + 执行面门禁套件合跑 **744 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`，上轮 703，+41 恰为本轮新增）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr498_layering_attribute_subscript.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py tests/test_adr506_layering_import_first_arg_const.py tests/test_adr507_layering_const_name_chain.py tests/test_adr509_layering_const_fold.py tests/test_adr511_layering_const_fold_extended.py` 后，新测试文件 22 则失败（19 则为本轮新增的边规则断言——嵌套属性基绑定 / 链式 / getattr / 下标 / 根别名 / 首参常量各 1 条——加 2 则站点断言与 CLI 入口 1 则；其余 19 则通过——全部是重绑清除 / 放行 / 不在口径内 / 真实树断言与未解析嵌套下标站点断言，旧门禁对新形态按旧口径判定），恢复后 41 则全过。
- 探针（hidden_files/probe_adr514_layering_nested_attr_base.py，旧口径结果见 hidden_files/probe_adr514_layering_nested_attr_base_old.out，新口径结果见 hidden_files/probe_adr514_layering_nested_attr_base_new.out）：P1–P10/P17–P20/P22 旧为 0 条、新为 1 条边违规，P27 旧为 0 条、新为 1 条站点违规，P28 旧新均为 1 条站点违规，P11–P16/P21/P23–P26 旧新均为 0 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/514）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（514 行，0 行差异；编号 001–514 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr514.txt`）：**7432 passed / 0 failed**（上轮 7391/0，+41 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 别名只认单名右值：`h = self.obj`（别名经属性取得）不在口径内（ADR-503 同款）；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。
- 下标在属性路径中间（`d["k"].im`）不在口径内：基路径只认点分属性链，下标段不可还原——静态放行；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- `getattr(<基>, <非常量>)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字 / 属性链时（`getattr(f(), "g")(...)(...)` 的三重嵌套目标形）不在口径内——静态放行，运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-507 同款）；先用后定不传播（全文件单趟近似，见 ADR-501）；快照语义是近似（与 ADR-507/509/511 的重绑语义同一近似口径）。
- 分层门禁与执行面门禁的嵌套属性基盲区至此全部收口；遗留链收口：478→…→513→514；分层与执行面两条门禁链至此全部闭合。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立。

## ARCHITECTURE.md 同步

- “分层门禁”节：口径扩展 ADR-498、ADR-503、ADR-504、ADR-505、ADR-506、ADR-507、ADR-509、ADR-511 后加 ADR-514；属性 / 下标绑定段落加嵌套属性基（`self.obj.im` / `mod.holder.im` / `self.obj["im"]`，键是（规范基路径，属性名 / 常量键））；重绑语义段落加深层清除（路径上的对象被重绑时其路径之下的深层绑定全部失效，根名重绑清掉以该名为根的全部路径）；“嵌套属性基仍不在口径内”改为已收口。
- “动态执行面门禁”节：“分层门禁的嵌套属性基同款形态待后续轮次”改为已由 ADR-514 收口。
