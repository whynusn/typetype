# ADR-505: 分层门禁双重嵌套 getattr 即时调用形收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（双重嵌套 getattr 即时调用形）+ 新测试 `tests/test_adr505_layering_nested_getattr.py` + ADR-505 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-501（执行面门禁双重嵌套 getattr 即时调用形）、ADR-504（分层门禁字符串常量传播）。本轮把 ADR-501 的 Call 形递归搬到分层门禁，收口 ADR-504 的已知局限：双重嵌套 getattr 即时调用形（`getattr(self, "g")(importlib, "import_module") (...)`）不在口径内——`_is_getattr_func` 无 Call 分支，字面量与常量形同款 0 条。

## 背景

执行面 ADR-501 早已收口双重嵌套 getattr 即时调用形，但分层门禁一直没有：

- 内层 getattr 返回的函数立即再调用：`getattr(self, "g")(importlib, "import_module")("backend.integration.x")`（`self.g = getattr`）——外层调用的 func 本身是一次 getattr 调用，既不是裸名也不是属性形，边规则与站点检查双双够不着，旧门禁 0 条。
- `getattr(builtins, "getattr")` 形同理：`getattr(builtins, "getattr")(importlib, "import_module")("...")`——内层 `getattr(builtins, "getattr")` 的返回值就是 getattr 本身，但 `_resolve_getattr_dynamic` 只在成员名是导入函数名时返回种类，成员名是 `"getattr"` 本身时返回 None，同样 0 条。
- 赋值链形态（`g2 = getattr(self, "g")` 后 `g2(...)(...)`）早已在口径内（ADR-498 同款），即时调用形只是少了中间赋值这一步，判定上不应有差别。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr505_nested.py，旧口径结果见 hidden_files/probe_adr505_nested_old.out，新口径结果见 hidden_files/probe_adr505_nested.out）：

- **双重嵌套即时调用形 9 处**（合成树，旧门禁）：`getattr(self, "g")(importlib, "import_module")(...)` / `getattr(builtins, "getattr")(importlib, "import_module")(...)` / 内层成员名经常量（`k = "g"`）/ 外层参数经常量（`il = importlib`，`m = "import_module"`）/ `getattr(builtins, "getattr")(builtins, "__import__")(...)` / getattr 别名 `g(builtins, "getattr")(...)` / 属性形 `self.g(builtins, "getattr")(...)` / 下标形 `d["g"] (builtins, "getattr")(...)` / 三重嵌套 `getattr(builtins, "getattr")(builtins, "getattr")(...) (...)`，旧门禁均为 0 条，新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **赋值链 2 处**：`im = getattr(self, "g")(importlib, "import_module")` 后 `im(...)` 与 `g2 = getattr(builtins, "getattr")` 后 `g2(...)(...)`，旧门禁均为 0 条，新门禁逐一报且仅报 1 条边违规。
- **未解析的嵌套形 3 处**：外层成员名非常量（`getattr(self, "g")(importlib, name)(...)`）/ 外层目标不可见（`getattr(self, "g")(foo, "import_module")(...)`）/ 首参非常量（`getattr(self, "g")(...)(mod)`），旧门禁均为 0 条，新门禁逐一报且仅报 1 条站点违规——未解析 getattr 形按站点收口，字面量也不豁免（ADR-496 同款）。
- **合法层 1 处**：`getattr(self, "g")(importlib, "import_module")("backend.ports.x")`，旧新门禁均为 0 条——边规则下合法边本来就不报。
- **成员名非导入 1 处**：`getattr(self, "g")(importlib, "metadata")(...)`，旧新门禁均为 0 条——常量让门禁分清“是导入函数”与“只是 getattr 调用”，不是放宽。
- **只取到 getattr 本身 1 处**：`getattr(self, "g")(builtins, "getattr")` 不再调用，旧新门禁均为 0 条——只判定“动态导入调用”，不判定“取得引用”（执行面 ADR-499 同款口径）。
- **不在口径内 3 处新旧一致**：三重嵌套目标形 `getattr(f(), "g")(...)(...)`（外层调用的目标不是名字）/ `self.g` 未绑定为 getattr 时的嵌套形 / `getattr(il, "getattr")`（`il` 是 importlib 别名，基不是 builtins，运行时即 AttributeError），旧新门禁均为 0 条。
- **builtins 别名 1 处**：`getattr(b, "getattr")(...)(...)`（`b = builtins`），旧门禁 0 条，新门禁报 1 条边违规。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——双重嵌套 getattr 即时调用形不引入误报（真实树无此类动态导入调用点），登记表不用动；非字面量站点集合与白名单键精确相等。

## 决定

1. **`_is_getattr_func` 新增 Call 分支**（ADR-501 同款递归）：func 本身是一次返回 getattr 的 getattr 调用时，剥掉一层 Call 后仍是 getattr 调用即认——`_resolve_getattr_dynamic(func, …) == "getattr"`；每层剥掉一层 Call，AST 严格变小，递归必终止（与 `_resolve_getattr_dynamic` 互递归，每轮同样剥掉一层 Call）。
2. **`_resolve_getattr_dynamic` 新增成员名 `"getattr"` 分支**：成员名是 `"getattr"` 本身且基是 builtins 原名或其一元组模块别名时返回 `"getattr"`——`getattr(builtins, "getattr")` 的返回值就是 getattr 本身，供双重嵌套的 Call 形递归判定；基不是 builtins（如 `getattr(importlib, "getattr")`，运行时即 AttributeError）不认。属性绑定命中分支在前（`getattr(self, "g")`，`self.g` 绑定为 getattr 本身，已返回 `"getattr"`），本分支只补 builtins 目标形。
3. **调用判定沿用既有三分法**：双重嵌套即时调用形经 `_resolve_dynamic_expr` 的 Call 分支递归还原后，可判定字面量走边规则、其余（成员名 / 目标不可解析、首参非常量）走站点白名单；只取到 getattr 本身的调用不是动态导入，不管；赋值链（`im = getattr(self, "g")(importlib, "import_module")` / `g2 = getattr(builtins, "getattr")`）经 `_resolve_dynamic_expr` 的 Call 分支还原为绑定，同样走三分法。三重嵌套（`getattr(builtins, "getattr")(builtins, "getattr")(...) (...)`）由递归自带，无需另加分支。
4. **`"getattr"` 绝不充当边种类**：`_resolve_dynamic_call` 只把 `import_module` / `__import__` 当动态导入种类，`("builtins", "getattr")` 绑定只供 `_resolve_getattr_dynamic` 与赋值绑定（`g = getattr`）还原（ADR-497 同款）。
5. **不新增违规种类**：嵌套还原后的调用沿用既有三分法；唯一变化是外层调用的 func 由“不可见”变为“可见”后的判定精化——禁层边由 0 条变为边 1 条、未解析嵌套形由 0 条变为站点 1 条、合法边与非导入 getattr 仍为 0 条。登记表键格式一字不动。
6. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
7. **CI 不用改**：`layering` job 已跑 `scripts/check_layering.py`（ADR-492），口径扩展不新增步骤。
8. **运行时门禁不动**：`layering_runtime_guard.py` 一字未改——任何形态的动态导入在目标首次导入时都走 `find_spec`，双重嵌套形态照常拦截（本轮以子进程测试锁死）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | `_is_getattr_func` 新增 Call 分支 + `_resolve_getattr_dynamic` 新增成员名 `"getattr"` 分支（基是 builtins 时返回 `"getattr"`）+ 各函数文档字符串补双重嵌套口径（`_resolve_dynamic_expr` / `_resolve_dynamic_call` / `_dynamic_import_literal` / `_is_dynamic_import_call` / `_DynamicImportSiteVisitor` / `check_dynamic_import_sites` / `check_tree`）+ CLI 与违规文案 ADR-491/504 → ADR-491/505 |
| `tests/test_adr505_layering_nested_getattr.py`（新） | 27 则：双重嵌套字面量×9、常量形×2、赋值链×2、未解析嵌套站点×3、不在口径内 / 不管×6、真实树 / 登记表×2、运行时门禁×2、脚本入口×1 |
| `tests/test_adr504_layering_const_strings.py` | 两则嵌套对照测试由断言 0 条改为断言边违规（ADR-504 时不在口径内，ADR-505 已收口）+ 模块文档字符串同步 + 脚本入口断言的 CLI 文案 ADR-491/504 → ADR-491/505 |
| `tests/test_adr503_layering_cross_base_alias.py` | 脚本入口断言的 CLI 文案 ADR-491/504 → ADR-491/505（1 行） |
| `docs/decisions/505-layering-nested-getattr.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 505 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：字符串常量传播段落补双重嵌套 getattr 即时调用形 |
| `AGENTS.md` §8 | 双重嵌套 getattr 即时调用形陷阱（新条目） |

## 验证

- 目标测试：`tests/test_adr505_layering_nested_getattr.py` **27 passed**（其中本轮新增 27 则）；与 ADR-491–504 门禁套件合跑 **424 passed**（另 1 skipped 为既有跳过）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py` 后，新测试文件 17 则失败（10 则通过——全是不在口径内 / 不管 / 真实树 / 登记表 / 运行时门禁断言，旧门禁对新形态按旧口径报或已不管），恢复后 27 则全过。
- 探针（hidden_files/probe_adr505_nested.py，旧口径结果见 hidden_files/probe_adr505_nested_old.out，新口径结果见 hidden_files/probe_adr505_nested.out）：N1–N9/N15/N16/N21 旧 0 条、新为边 1 条，N12/N13/N18 旧 0 条、新为站点 1 条，N10/N11/N14/N17/N19/N20 旧新均为 0 条；真实树新形态 0 处（登记表不用动）；非字面量站点集合与白名单键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/505）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（505 行，0 行差异；编号 001–505 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过（781 文件）。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr505.txt`）：**7120 passed / 0 failed**（上轮 7093/0，+27 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `getattr(f(), "g")(importlib, "import_module") (...)` 的三重嵌套目标形（外层调用的目标不是名字）不在口径内：`_resolve_getattr_dynamic` 要求目标是名字；执行面 ADR-501 同款不在口径内。
- `self.g` 未绑定为 getattr 时的嵌套形不在口径内：属性绑定表查无此键，不认；运行时门禁兜底。
- `getattr(il, "getattr")`（`il` 是 importlib 别名，基不是 builtins）不在口径内：运行时即 AttributeError，不认。
- 动态导入首参（目标模块名）不走常量传播：`import_module(mod)`（`mod = "backend.integration.x"`）仍按非字面量站点收口；常量只解析下标键 / getattr 成员名。
- 常量只认直接字面量赋值：名字链（`j = k`，`k = "import_module"`）不传播；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- 嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）不在口径内；运行时门禁兜底（任何形态的动态导入在目标首次导入时都走 `find_spec`）。
- `getattr(<基>, <非常量>)(...)`（成员名既不是字符串字面量、也不在常量表内）不在口径内；`getattr` 外层调用的目标不是名字时（`getattr(f(), "g")(importlib, "import_module") (...)` 的三重嵌套目标形）不在口径内。
- 别名只认单名右值：`h = self.holder`（别名经属性取得）不在口径内；基名被重绑后旧别名对象上的绑定不追踪（名字口径的既定近似，与 ADR-498 的属性 / 下标绑定同款）。模块级自由名（从未被绑定即被读取，运行时 NameError）在重绑时不失效旧别名——异形代码，全文件单趟近似。
- `__builtins__` 下标 / 属性形（`__builtins__["__import__"] (...)` / `__builtins__.__import__(...)`）不在口径内：分层门禁从未认 `__builtins__` 为 builtins 模块名（执行面 ADR-499 起即认）；此类调用走未解析下标形 / 属性形站点收口（字面量也不豁免），不静默漏过。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），本门禁不重复判定；两表登记键各自独立。
