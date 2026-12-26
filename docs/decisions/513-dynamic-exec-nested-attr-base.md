# ADR-513: 执行面门禁嵌套属性基收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（嵌套属性基：`self.obj.ev` / `mod.holder.ev` / `self.obj["ev"]`）+ 新测试 `tests/test_adr513_dynamic_exec_nested_attr_base.py` + ADR-500 测试一则翻转 + 三处 CLI 文案断言同步 + ADR-513 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-500（执行面门禁属性 / 下标目标收口）、ADR-502（执行面跨基名别名还原）。本轮把 ADR-500 的（基名，属性名 / 常量键）绑定键推广为（规范基路径，属性名 / 常量键），收口 ADR-498/500/501/502/503/505/506/507/508/510/511/512 的已知局限：嵌套属性基（`self.obj.ev`）、经其他模块属性取得的执行函数（`mod.holder.ev`）不在执行面口径内。

## 背景

嵌套属性基是执行面门禁最后一处成体系的盲区：

- `self.obj.ev = eval` 后 `self.obj.ev(...)`——属性目标的基是 `Attribute`（`self.obj`），`_bind_attribute_target` 只认 `Name` 基，绑定根本没登记，调用点的 `_call_kind` 属性分支同样只认 `Name` 基，执行调用被静默漏过（执行面无站点概念，不可见即不报，比降级更彻底）。`mod.holder.ev`（经其他模块属性取得）同款：基是两段属性链，同样够不着。
- 同款盲区遍及全部绑定与调用点：下标绑定（`self.obj["ev"] = eval` 后 `self.obj["ev"] (...)`）、链式名字（`ev2 = self.obj.ev` 后 `ev2(...)`，右值还原走 `_resolve_value` 的属性分支）、`getattr` 经嵌套基（`getattr(self.obj, "ev") (...)` / `self.obj.g = getattr` 后 `self.obj.g(builtins, "eval") (...)` / 双重嵌套 `getattr(self.obj, "g")(builtins, "eval") (...)`）、常量键 / 成员名经嵌套基（`k = "ev"` 后 `getattr(self.obj, k)` / `self.obj[k] = eval`）——一律按不可见收口。
- 绑定键是一处改动覆盖全部判定点的关键：属性 / 下标绑定与名字 / 属性 / 下标调用、`getattr` 解析共用同一张 `attr_bindings` / `sub_bindings` 表，键从（基名，属性名 / 常量键）推广为（规范基路径，属性名 / 常量键）后，一处扩展覆盖全部绑定与调用点，不用逐个调用点打补丁；基路径是根名经基别名还原后的点分链（`h = self` 后 `h.obj.ev` 落在 `("self", "obj")` 名下），与 ADR-502 的跨基名别名还原天然组合。
- 重绑语义随路径加深一层：单层只清该键 / 该基全部绑定；嵌套路径上的对象被重绑时，其路径之下的深层绑定必须同样失效——`self.obj` 重绑后 `self.obj.ev` 不再指旧对象，`self.obj.ev` 重绑后 `self.obj.ev.sub` 同样失效；根名本身被重绑时以该名为根的全部路径失效。不加这一层，深层绑定会在对象替换后继续误报。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr513_exec_nested_attr_base.py，旧口径结果见 hidden_files/probe_adr513_exec_nested_attr_base_old.out，新口径结果见 hidden_files/probe_adr513_exec_nested_attr_base_new.out）：

- **嵌套属性基经常量 16 处**（合成树，旧门禁）：属性绑定直接调用 / `builtins.exec` / `getattr(builtins, "compile")` / 经其他模块属性取得 / 三级嵌套 / 链式名字 / 链式下标 / `getattr` 成员名 / getattr 经属性取得 / 双重嵌套 / 下标绑定 / 下标 getattr / 下标绑定键经常量 / 根别名绑定 / 根别名调用 / 深层绑定，旧门禁 16 处均为 0 条（执行面无站点概念，不可见即不报），新门禁逐一报且仅报 1 条执行违规（`attr:eval` / `attr:exec` / `attr:compile` / `getattr-attr:eval` / `getattr-builtins:eval` / `subscript:eval` / 裸名 `eval`）。
- **重绑清除 7 处**：属性重绑为 `print` / `builtins.open` / 中间 `self.obj` 重绑 / 根名 `self` 重绑 / 深层绑定随中间重绑失效 / 下标绑定随中间重绑失效 / `del self.obj.ev`，旧新均为 0 条——清除语义与单层一致并向深层延伸。
- **非危险名 / 未绑定 2 处**：`self.obj.x = print` / 未绑定的 `obj.ev(...)`，旧新均为 0 条——非危险名仍不报，未绑定的属性形仍不管（属性名是方法名）。
- **不在口径内 4 处新旧一致**：别名经属性取得（`h = self.obj` 后 `h.ev(...)`，ADR-502 同款只认单名右值）/ 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，外层调用的目标不是名字）/ 下标在属性路径中间（`d["k"].ev`）/ `getattr(self.obj, name)` 成员名非常量，旧新均为 0 条——折叠与常量传播覆盖不到的形态仍不可见，不抛异常。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——嵌套属性基常量形不引入误报（真实树无此类执行调用点），登记表不用动；登记表键精确相等（runner 的两处调用）。

## 决定

1. **绑定键推广为（规范基路径，属性名 / 常量键）**：`attr_bindings` / `sub_bindings` 的键首段由基名改为基路径元组——`self.ev` 的键是 `(("self",), "ev")`，`self.obj.ev` 的键是 `(("self", "obj"), "ev")`，`self.a.b.c.ev` 的键是 `(("self", "a", "b", "c"), "ev")`；下标绑定同款（`self.obj["ev"]` 的键是 `(("self", "obj"), "ev")`）。单层形态的键只是路径长度为 1 的特例，旧测试一字不用改。
2. **基路径解析 `_resolve_attr_path(node, bindings)`**：`Name` → （规范基名，），根名经基别名表还原（`h = self` 后 `h.obj` 落在 `("self", "obj")`）；`Attribute` → 递归解析其 value 后追加本属性名；value 是下标 / 调用等其余形态时返回 None（下标在路径中间 `d["k"].ev` 不在口径内）。属性 / 下标绑定目标、右值还原、getattr 解析、调用判定全部经它取路径，一处改动覆盖全部判定点。
3. **重绑语义向深层延伸**：新增 `_drop_nested_bindings(path)`——清掉基路径在 `path` 之下（含 `path` 本身）的全部属性 / 下标绑定；属性目标绑定（`_bind_attribute_target`）与 `del`（`_clear_target` 属性分支）在登记 / 清除该键之后调它（`self.obj.ev = print` 之后 `self.obj.ev.sub` 失效）；`_drop_base_bindings(name)` 改为按路径首段清（根名 `self` 重绑清掉 `self.obj.ev` 等全部嵌套路径）；`_drop_sub_bindings(path)` 改为按基路径精确清（下标键非常量只清该路径的下标绑定，不碰属性绑定与更深路径）。
4. **调用判定点同款按路径查表**：`_resolve_value`（属性 / 下标右值还原，链式 `ev2 = self.obj.ev` 与 `ev2 = self.obj["ev"]` 经它还原）、`_is_getattr_expr`（属性 / 下标形 getattr）、`_resolve_getattr_call`（目标是名字或属性链，`getattr(self.obj, "ev")` / `getattr(self.obj, "g")` 同款）、`_call_kind`（属性 / 下标调用分支）全部改走 `_resolve_attr_path`；`__builtins__` 下标形的判定条件由 `base == "__builtins__"` 改为 `path == ("__builtins__",)`，其余分支（`builtins` 属性形只认单名，`_is_builtins_name` 不动）一字不动。
5. **不新增违规种类**：嵌套基调用沿用既有种类编码（属性绑定形 `attr:eval` 等、下标绑定形 `subscript:eval` 等、getattr 即时调用形 `getattr-attr:eval` / `getattr-builtins:eval`、链式名字还原后裸名 `eval`）；唯一变化是嵌套基名字由“不可见”变为“可见”后的判定——危险名由 0 条变为执行违规 1 条、非危险名仍为 0 条、不可见形仍为 0 条。登记表键格式一字不动。
6. **登记制不变**：全仓仍只有沙箱 runner 的两处执行调用，登记表一字不动。
7. **CI 不用改**：`layering` job 已同步跑 `scripts/check_dynamic_exec.py`（ADR-492/499），口径扩展不新增步骤；CLI 文案 ADR-512 → ADR-513（3 个断言文件同步：`test_adr508_dynamic_exec_const_name_chain.py` 与 `test_adr510_dynamic_exec_const_fold.py` 与 `test_adr512_dynamic_exec_const_fold_extended.py` 各 2 处）。
8. **运行时门禁不动**：嵌套属性基调用不走 `find_spec` 之外的路径——静态门禁是执行面的唯一防线，运行时门禁（`find_spec` 守卫 finder）只拦动态导入，与静态属性绑定无关。
9. **分层门禁不动**：本轮只改执行面；分层门禁的嵌套属性基（ADR-498 同款不在口径内）待后续轮次按本轮同款收口——分层门禁有运行时门禁兜底，优先级低于无兜底的执行面。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | 新增 `_resolve_attr_path`（基路径解析）+ `_drop_nested_bindings`（路径之下清表）+ 键类型推广为（基路径，属性名 / 常量键）+ `_drop_base_bindings` 按路径首段清 + `_drop_sub_bindings` 按基路径精确清 + `_bind_attribute_target` / `_bind_subscript_target` / `_clear_target` / `_resolve_value` / `_is_getattr_expr` / `_resolve_getattr_call` / `_call_kind` 同款按路径查表 + 模块 / 违规文案 / CLI 文档字符串与文案 ADR-512 → ADR-513 |
| `tests/test_adr513_dynamic_exec_nested_attr_base.py`（新） | 37 则：嵌套属性基绑定直接调用×6、链式 / getattr 经嵌套基×6、嵌套基下标绑定×3、根别名经嵌套基×4、重绑清除语义×8、非危险名 / 未绑定×2、不在口径内×4、真实树 / 登记表×2、脚本入口×1 |
| `tests/test_adr500_dynamic_exec_attr_subscript.py` | 一则原“不在口径内”测试翻转：嵌套属性基改为报 1 条 `attr:eval` 断言 + 模块文档字符串同步（`self.obj.ev` 已由 ADR-513 收口；`self.b.eval` 仍是 builtins 经属性取得、不在口径内） |
| `tests/test_adr508_dynamic_exec_const_name_chain.py` / `tests/test_adr510_dynamic_exec_const_fold.py` / `tests/test_adr512_dynamic_exec_const_fold_extended.py` | 脚本入口断言的 CLI 文案 ADR-512 → ADR-513（各 2 处） |
| `docs/decisions/513-dynamic-exec-nested-attr-base.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 513 行） |
| `docs/ARCHITECTURE.md` | “动态执行面门禁”节：口径扩展 ADR-513、嵌套属性基段落 + 重绑深层清除语义同步 |
| `AGENTS.md` §8 | 动态执行面门禁陷阱条目同步（嵌套属性基自 ADR-513 起按绑定还原判定；分层门禁同款待后续轮次） |

## 验证

- 目标测试：`tests/test_adr513_dynamic_exec_nested_attr_base.py` **37 passed**（其中本轮新增 37 则）+ `tests/test_adr500_dynamic_exec_attr_subscript.py` 翻转后全过；分层 + 执行面门禁套件合跑 **703 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`，上轮 666，+37 恰为本轮新增）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py tests/test_adr500_dynamic_exec_attr_subscript.py tests/test_adr508_dynamic_exec_const_name_chain.py tests/test_adr510_dynamic_exec_const_fold.py tests/test_adr512_dynamic_exec_const_fold_extended.py` 后，新测试文件 21 则失败（20 则为本轮新增的危险形态断言——嵌套属性基绑定 / 链式 / getattr / 下标 / 根别名 / 未绑定下标字面量站点回退各 1 条——加 CLI 入口 1 则；其余 16 则通过——全部是重绑清除 / 非危险名 / 未绑定 / 不在口径内 / 真实树 / 登记表断言，旧门禁对新形态按旧口径判定），恢复后 37 则全过。
- 探针（hidden_files/probe_adr513_exec_nested_attr_base.py，旧口径结果见 hidden_files/probe_adr513_exec_nested_attr_base_old.out，新口径结果见 hidden_files/probe_adr513_exec_nested_attr_base_new.out）：P1–P10/P17–P20/P22 旧为 0 条、新为 1 条，P11–P16/P21 旧新均为 0 条，P23–P25 不在口径内旧新均为 0 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-513）”）；`python3 scripts/check_layering.py` 同样 exit 0（分层门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（513 行，0 行差异；编号 001–513 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr513.txt`）：**7391 passed / 0 failed**（上轮 7354/0，+37 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 别名只认单名右值：`h = self.obj`（别名经属性取得）不在口径内（ADR-502 同款）；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。
- 下标在属性路径中间（`d["k"].ev`）不在口径内：基路径只认点分属性链，下标段不可还原——静态放行；出现时先评估是否值得扩口径再登记；今天全仓 0 处。
- `getattr(<基>, <非常量>)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字 / 属性链时（`getattr(f(), "g")(...)(...)` 的三重嵌套目标形）不在口径内；`self.b = builtins` 后 `self.b.eval(...)`（builtins 模块经属性取得）不在口径内——执行调用不走 `find_spec`，没有运行时兜底，靠 code review 补位。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-508 同款）；先用后定不传播（全文件单趟近似，见 ADR-501）；快照语义是近似（与 ADR-501/508/510 的重绑语义同一近似口径）。
- 分层门禁（`check_layering.py`）的嵌套属性基仍不在口径内（ADR-498 同款），待后续轮次按本轮同款收口；分层门禁有运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立；遗留链收口：478→…→512→513；至此执行面门禁的嵌套属性基盲区全部收口，分层门禁同款形态是下一轮候选。

## ARCHITECTURE.md 同步

- “动态执行面门禁”节：口径扩展 ADR-500、ADR-501、ADR-502、ADR-508、ADR-510、ADR-512 后加 ADR-513；属性 / 下标绑定段落加嵌套属性基（`self.obj.ev` / `mod.holder.ev` / `self.obj["ev"]`，键是（规范基路径，属性名 / 常量键））；重绑语义段落加深层清除（路径上的对象被重绑时其路径之下的深层绑定全部失效，根名重绑清掉以该名为根的全部路径）；“嵌套属性基仍不在口径内”改为已收口（分层门禁同款仍待后续轮次）。
