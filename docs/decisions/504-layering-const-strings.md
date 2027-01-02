# ADR-504: 分层门禁字符串常量传播

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（字符串常量传播）+ 新测试 `tests/test_adr504_layering_const_strings.py` + ADR-504 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-501（执行面门禁字符串常量传播）、ADR-503（分层门禁跨基名别名还原）。本轮把 ADR-501 的常量传播口径搬到分层门禁，收口 ADR-503 的已知局限：字符串常量传播后的非常量下标键 / getattr 成员名（`d[k] (...)` / `getattr(builtins, k) (...)`，`k = "import_module"`）不在口径内——分层门禁无常量表。

## 背景

ADR-501 给执行面门禁加了字符串常量表，但分层门禁一直没有：

- 成员名经常量不还原：`k = "import_module"` 后 `getattr(importlib, k)("backend.integration.x")` 只走“目标 importlib + 成员名不可见”的站点收口——禁层边被降级为须登记的站点，目标其实可见，只是成员名绕了一层；`k = "metadata"` 时同样报站点，明明不是动态导入。
- 下标键经常量不还原：`d["im"] = importlib.import_module` 后 `d[k] (...)`（`k = "im"`）完全静默——下标键非常量不在口径内（ADR-498 同款），边与站点双双漏过；`b = builtins` 后 `b[k] (...)`（`k = "__import__"`）同理，模块别名下标形的边规则也够不着。
- 下标绑定键经常量不登记：`k = "im"` 后 `d[k] = importlib.import_module` 因键非常量丢弃整基的下标绑定，之后 `d["im"] (...)` 也不报。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr504_const.py，结果见 hidden_files/probe_adr504_const.out）：

- **getattr 成员名经常量 11 处**（合成树，旧门禁）：`getattr(importlib, k)` / `getattr(builtins, k)` / getattr 别名 `g(importlib, k)` / 解包 / 海象 / for / with / 带注解赋值目标记常量后调用，旧门禁均为站点 1 条，新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **成员名是常量但不是导入函数 2 处**：`k = "metadata"` 后 `getattr(importlib, k)("x")`，与 `k` 重绑为 `"metadata"` 后同款调用，旧门禁均为站点 1 条，新门禁均为 0 条——常量让门禁分清“是导入函数”与“只是 getattr 调用”，不是放宽。
- **目标不可见 + 成员名是常量导入函数 1 处**：`getattr(foo, k)`（`k = "import_module"`），旧门禁 0 条（成员名非常量、目标 `foo` 不可判定，两边都够不着），新门禁报 1 条站点违规——未解析 getattr 形按站点收口，字面量也不豁免（ADR-496 同款）。
- **属性绑定成员名 / getattr 经下标绑定取得 2 处**：`getattr(self, k)`（`k = "im"`，`self.im` 已绑）与 `d[k] (importlib, "import_module")(...)`（`k = "g"`，`d["g"] = getattr`），旧门禁均为 0 条，新门禁逐一报且仅报 1 条边违规。
- **合法层 1 处**：`k = "import_module"` 后 `getattr(importlib, k)("backend.ports.x")`，旧门禁报站点 1 条，新门禁 0 条——站点升级为边规则后，合法边本来就不报；判定更精确，不是新增违规。
- **下标键经常量 4 处**：`d[k] (...)`（`d["im"]` 已绑）/ `d[k] = …` 后 `d["im"] (...)` / `b[k] (...)`（`b = builtins`，`k = "__import__"`）/ `il[k] (...)`（`il = importlib`，`k = "import_module"`），旧门禁均为 0 条，新门禁逐一报且仅报 1 条边违规。
- **未绑定下标常量键 1 处**：`d[k] (...)`（`k = "import_module"`，`d` 未绑定），旧门禁 0 条，新门禁报 1 条站点违规——未解析下标形按站点收口（ADR-498 同款）。
- **重绑语义与不管类 8 处新旧一致**：`k` 是参数 / 重绑为非字符串 / `del k` 后 `getattr(importlib, k)` 均为站点 1 条（成员名不可见，目标 importlib 兜底）；`d[k] (...)`（`k` 是参数）/ `k` 重绑为 `"other"` 后 `d[k] (...)` / `k` 重绑为非字符串后 `d[k] = …` 均为 0 条。
- **双重嵌套 getattr 即时调用形（字面量对照）**：`getattr(self, "g")(importlib, "import_module")(...)` 旧新门禁均为 0 条——`_is_getattr_func` 无 Call 分支，字面量与常量形同款不在口径内（见“已知局限”）；赋值链 `g2 = getattr(self, "g")` 后 `g2(...)(...)` 旧新同为边 1 条（ADR-498 同款）。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——字符串常量传播不引入误报（真实树无下标键 / getattr 成员名经常量的动态导入调用点），登记表不用动；非字面量站点集合与白名单键精确相等。

## 决定

1. **常量表与解析函数**：`_Bindings` 新增 `const_strings`（名字 -> 简单赋值绑定的字符串常量值）；`_resolve_const_key`（ADR-501 同款）：字符串字面量直接取值，名字在表内时取其记录值，其余返回 None。
2. **收集（`_DynamicImportAliasCollector`）**：`_bind_assignment` 在右值是字符串字面量时记录常量、其余右值清除该名字的常量记录（重绑为别的字符串 / 非字符串即失效）；`_clear_name`（函数 / 类定义同名遮蔽与 `del`）同样清除常量记录。右值解析在前、常量登记在后——右值里的 `d[k]` 按旧表解析，不受本次赋值影响。解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条 `_bind_assignment` / `_clear_target` funnel，同样记 / 清常量（与 ADR-501 的执行面口径一致：常量只认直接字面量赋值，名字链 `j = k` 不传播）。
3. **调用判定贯通常量表**：`_resolve_getattr_dynamic` 的成员名、`_resolve_dynamic_expr` 的下标键（含模块别名下标形）、`_is_getattr_func` 的下标键、`_is_dynamic_import_call` 的未解析下标形与未解析 getattr 形分支、`_bind_subscript_target` / `_clear_target` 的下标键，一律先经 `_resolve_const_key` 解析再查表 / 判定；`_resolve_dynamic_call` / `_dynamic_import_literal` / `_DynamicImportSiteVisitor` / `list_dynamic_import_sites` / `check_file` 把 `const_strings` 贯通到底。
4. **成员名是常量但不是导入函数时不管**：`getattr(importlib, k)`（`k = "metadata"`）与字面量 `getattr(importlib, "metadata")` 同款不管——旧门禁按“目标 importlib + 成员名不可见”报站点是误报，本轮放行；成员名不可解析时仍按旧口径（目标 importlib / builtins 时报站点）。
5. **动态导入首参（目标模块名）仍不走常量传播**：`import_module(mod)`（`mod = "backend.integration.x"`）仍按非字面量站点收口——首参常量传播是另一机制（目标可见性），不在本轮口径内，见“已知局限”。
6. **不新增违规种类**：常量还原后的调用沿用既有三分法（可判定字面量 → 边规则；其余 → 站点白名单）；唯一变化是成员名 / 下标键由“不可见”变为“可见”后的判定精化——禁层边由站点升级为边、合法边由站点变为 0 条、非导入 getattr 由站点变为 0 条、未解析下标形由 0 条变为站点。登记表键格式一字不动。
7. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
8. **CI 不用改**：`layering` job 已跑 `scripts/check_layering.py`（ADR-492），口径扩展不新增步骤。
9. **运行时门禁不动**：`layering_runtime_guard.py` 一字未改——任何形态的动态导入在目标首次导入时都走 `find_spec`，字符串常量传播形态照常拦截（本轮以子进程测试锁死）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | `_Bindings` 新增 `const_strings` + `_resolve_const_key` + `_is_getattr_func` / `_resolve_getattr_dynamic` / `_resolve_dynamic_expr` / `_resolve_dynamic_call` / `_dynamic_import_literal` / `_is_dynamic_import_call` / `_DynamicImportSiteVisitor` 常量表贯通 + 收集器 `const_strings` 维护（`_bind_assignment` 记 / 清、 `_clear_name` 清）+ `_bind_subscript_target` / `_clear_target` 下标键经常量解析 + CLI 与违规文案 ADR-491/503 → ADR-491/504 |
| `tests/test_adr504_layering_const_strings.py`（新） | 34 则：getattr 成员名经常量×17、下标键经常量×8、不在口径内 / 不管×4、真实树 / 登记表×2、运行时门禁×2、脚本入口×1 |
| `tests/test_adr503_layering_cross_base_alias.py` | 脚本入口断言的 CLI 文案 ADR-491/503 → ADR-491/504（1 行） |
| `docs/decisions/504-layering-const-strings.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 504 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：属性 / 下标段落补字符串常量传播 |
| `AGENTS.md` §8 | 属性 / 下标目标动态导入陷阱补字符串常量传播口径 |

## 验证

- 目标测试：`tests/test_adr504_layering_const_strings.py` **34 passed**（其中本轮新增 34 则）；与 ADR-491–503 门禁套件合跑 **404 passed**（370 + 34，另 1 skipped 为既有跳过）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py` 后，新测试文件 20 则失败（14 则通过——全是重绑 / 不可解析 / 不在口径内 / 真实树 / 登记表 / 运行时门禁断言，旧门禁对新形态按旧口径报或已不管），恢复后 34 则全过。
- 探针（hidden_files/probe_adr504_const.py，结果见 hidden_files/probe_adr504_const.out）：getattr 成员名经常量 11 处旧站点新边、成员名非导入 2 处旧站点新 0 条、目标不可见 1 处旧 0 新站点、属性绑定成员名 / getattr 经下标绑定取得 2 处旧 0 新边、合法层 1 处旧站点新 0 条、下标键经常量 4 处旧 0 新边、未绑定下标常量键 1 处旧 0 新站点；重绑 / 不可解析 / 不在口径内 8 处新旧一致；真实树新形态 0 处（登记表不用动）；非字面量站点集合与白名单键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/504）”）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（504 行，0 行差异；编号 001–504 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。注：本轮发现 `hidden_files/venv-typetype` 里的 ruff 已漂移到 0.17.2（该版本下全仓 491 处既有报错，与本轮改动无关），已将其装回 pin 的 0.15.12 恢复与先前轮次一致的状态。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr504.txt`）：**7093 passed / 0 failed**（上轮 7059/0，+34 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 双重嵌套 getattr 即时调用形（`getattr(self, "g")(importlib, "import_module") (...)`，`_is_getattr_func` 无 Call 分支）不在口径内：字面量与常量形同款 0 条；执行面 ADR-501 已收口该形态，分层门禁待后续轮次（把执行面的 Call 形递归搬到 `_is_getattr_func`）。赋值链形态（`g2 = getattr(self, "g")` 后 `g2(...)(...)`）已在口径内（ADR-498 同款）。
- 动态导入首参（目标模块名）不走常量传播：`import_module(mod)`（`mod = "backend.integration.x"`）仍按非字面量站点收口；常量只解析下标键 / getattr 成员名。
- 常量只认直接字面量赋值：名字链（`j = k`，`k = "import_module"`）不传播；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- 嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）不在口径内；运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- `getattr(<基>, <非常量>)(...)`（成员名既不是字符串字面量、也不在常量表内）不在口径内；`getattr` 外层调用的目标不是名字时（`getattr(f(), "g")(importlib, "import_module") (...)` 的三重嵌套目标形）不在口径内。
- 别名只认单名右值：`h = self.holder`（别名经属性取得）不在口径内；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。模块级自由名（从未被绑定即被读取，运行时 NameError）在重绑时不失效旧别名——异形代码，全文件单趟近似。
- `__builtins__` 下标 / 属性形（`__builtins__["__import__"] (...)` / `__builtins__.__import__(...)`）不在口径内：分层门禁从未认 `__builtins__` 为 builtins 模块名（执行面 ADR-499 起即认）；此类调用走未解析下标形 / 属性形站点收口（字面量也不豁免），不静默漏过。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），本门禁不重复判定；两表登记键各自独立。
