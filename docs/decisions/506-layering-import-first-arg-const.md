# ADR-506: 分层门禁动态导入首参经常量传播收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（动态导入首参经常量传播）+ 新测试 `tests/test_adr506_layering_import_first_arg_const.py` + ADR-506 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-504（分层门禁字符串常量传播）、ADR-505（分层门禁双重嵌套 getattr 即时调用形）。本轮把 ADR-504 的常量传播搬到动态导入首参，收口 ADR-505 的已知局限：动态导入首参（目标模块名）不走常量传播——`import_module(mod)`（`mod = "backend.integration.x"`）仍按非字面量站点收口。

## 背景

字符串常量传播（ADR-504）只解析下标键 / getattr 成员名，动态导入首参一直是盲区：

- `mod = "backend.integration.x"` 后 `import_module(mod)`——首参是名字不是字面量，`_dynamic_import_literal` 返回 None，边规则够不着；站点检查把它当“目标不可见”记一处非字面量站点，禁层边被降级为须登记的站点，合法层调用（`mod = "backend.ports.x"`）也白白占一个登记位，目标其实可见。
- 同款盲区遍及全部调用形态：`__import__(mod)` / 别名 `im(mod)` / `getattr(importlib, "import_module")(mod)` / 成员名经常量 `getattr(importlib, k)(mod)` / 下标 `d["im"] (mod)` / 双重嵌套 `getattr(self, "g")(importlib, "import_module")(mod)`——首参一律走站点，边规则一律 0 条。
- 相对形也不例外：`mod = "...integration.x"` 后 `import_module(mod)` 同样只记站点，`_resolve_dynamic_literal` 的相对解析根本走不到。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr506_first_arg_const.py，旧口径结果见 hidden_files/probe_adr506_first_arg_const_old.out，新口径结果见 hidden_files/probe_adr506_first_arg_const_new.out）：

- **首参经常量禁层 11 处**（合成树，旧门禁）：`import_module(mod)` / `__import__(mod)` / 别名 `im(mod)` / `getattr(importlib, "import_module")(mod)` / 成员名经常量 `getattr(importlib, k)(mod)` / 下标 `d["im"] (mod)` / 双重嵌套 `getattr(self, "g")(importlib, "import_module")(mod)` / 相对形 `mod = "...integration.x"` / 先用后定 / 多余参数 `import_module(mod, package="x")` / 模块级常量，旧门禁均为站点 1 条、新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **合法层 / 第三方 / 重绑为合法层 3 处**：`mod = "backend.ports.x"` / `mod = "os"` / `mod` 先禁层后重绑为 `"backend.ports.x"`，旧门禁均为站点 1 条、新门禁均为 0 条——合法边与第三方本来就不报，首参解析后不再占登记位（与字面量 `"os"` 同款）。
- **不在口径内 3 处新旧一致**：首参是参数（`import_module(name)`）/ 重绑为非常量（`mod = get_name()`）/ 关键字形（`import_module(name=mod)`），旧新门禁均为站点 1 条。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——首参经常量形不引入误报（真实树无此类动态导入调用点），登记表不用动；非字面量站点集合与白名单键精确相等。

## 决定

1. **`_dynamic_import_literal` 首参经 `_resolve_const_key` 解析**（ADR-504 同款函数复用）：字符串字面量直接取值，常量表内的名字取其记录值，其余（参数、调用结果、关键字形——`node.args` 为空）返回 None。首参解析后沿用既有边规则：`_resolve_dynamic_literal` 的相对解析与 `_target_layer` / `_edge_violation` 一字不动。
2. **`_DynamicImportSiteVisitor.visit_Call` 的“可判定字面量”同步扩展**：`_resolve_dynamic_call(...) is not None` 且 `_resolve_const_key(first, const_strings) is not None` 时记为字面量、不计入站点；`first` 为 None（无位置参数）时 `_resolve_const_key` 返回 None，关键字形仍记站点。
3. **重绑与先用后定沿用常量表既有语义**（ADR-504 同款，不另立规则）：重绑为别的字符串 / 非字符串 / `del` 时清除记录，按最后一次赋值判定；先用后定同样解析（全文件单趟近似——与成员名 / 下标键的常量判定同一近似口径，见 ADR-504 已知局限）。
4. **不新增违规种类**：首参解析后的调用沿用既有三分法；唯一变化是首参由“不可见”变为“可见”后的判定精化——禁层边由站点 1 条变为边 1 条、合法层与第三方由站点 1 条变为 0 条、首参不在常量表内仍为站点 1 条。登记表键格式一字不动。
5. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
6. **CI 不用改**：`layering` job 已跑 `scripts/check_layering.py`（ADR-492），口径扩展不新增步骤。
7. **运行时门禁不动**：`layering_runtime_guard.py` 一字未改——任何形态的动态导入在目标首次导入时都走 `find_spec`，首参经常量形态照常拦截（本轮以子进程测试锁死）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | `_dynamic_import_literal` 首参经 `_resolve_const_key` 解析 + `_DynamicImportSiteVisitor.visit_Call` 字面量判定同步 + 各函数 / 模块文档字符串补首参常量传播口径（`_dynamic_import_literal` / `_DynamicImportSiteVisitor` / `check_dynamic_import_sites` / `check_tree` / 模块文档字符串 + 允许表注释）+ CLI 与违规文案 ADR-491/505 → ADR-491/506 |
| `tests/test_adr506_layering_import_first_arg_const.py`（新） | 22 则：首参经常量禁层×11、合法层 / 第三方 / 重绑为合法层×3、不在口径内站点×3、真实树 / 登记表×2、运行时门禁×2、脚本入口×1 |
| `tests/test_adr504_layering_const_strings.py` | 首参对照测试 `test_dynamic_import_first_arg_const_not_propagated` 改名 `test_dynamic_import_first_arg_const_propagated`、断言由站点 1 条改为边违规（ADR-504 时不在口径内，ADR-506 已收口）+ 模块文档字符串同步 + 脚本入口断言的 CLI 文案 ADR-491/505 → ADR-491/506 |
| `tests/test_adr505_layering_nested_getattr.py` | 首参对照测试 `test_nested_getattr_nonliteral_first_arg_is_site` 改名 `test_nested_getattr_const_first_arg_flagged`、断言由站点 1 条改为边违规（ADR-505 时不在口径内，ADR-506 已收口）+ 模块文档字符串同步 + 脚本入口断言的 CLI 文案 ADR-491/505 → ADR-491/506 |
| `tests/test_adr503_layering_cross_base_alias.py` | 脚本入口断言的 CLI 文案 ADR-491/505 → ADR-491/506（1 行） |
| `docs/decisions/506-layering-import-first-arg-const.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 506 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：字符串常量传播段落补首参经常量传播 + 双重嵌套段落之后补 ADR-506 段落 |
| `AGENTS.md` §8 | 首参经常量传播陷阱（新条目） |

## 验证

- 目标测试：`tests/test_adr506_layering_import_first_arg_const.py` **22 passed**（其中本轮新增 22 则）；与 ADR-491–505 门禁套件合跑 **446 passed**（424 + 22）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py` 后，新测试文件 15 则失败（9 则通过——全是不在口径内站点 / 真实树 / 登记表 / 运行时门禁断言，旧门禁对新形态按旧口径报站点），恢复后 22 则全过；两则旧对照测试在旧 HEAD 上按旧名断言旧行为同样通过（`test_dynamic_import_first_arg_const_not_propagated` / `test_nested_getattr_nonliteral_first_arg_is_site`）。
- 探针（hidden_files/probe_adr506_first_arg_const.py，旧口径结果见 hidden_files/probe_adr506_first_arg_const_old.out，新口径结果见 hidden_files/probe_adr506_first_arg_const_new.out）：P1/P4–P9/P14–P17 旧为站点 1 条、新为边 1 条，P2/P3/P11 旧为站点 1 条、新为 0 条，P10/P12/P13 旧新均为站点 1 条；真实树新形态 0 处（登记表不用动）；非字面量站点集合与白名单键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/506）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（506 行，0 行差异；编号 001–506 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过（782 文件）。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr506.txt`）：**7142 passed / 0 failed**（上轮 7120/0，+22 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 首参名字不在常量表内（参数、调用结果、重绑为非常量）不在口径内：仍按非字面量站点收口；运行时门禁兜底。
- 关键字形（`import_module(name=mod)`）不在口径内：`node.args` 为空，首参不解析，仍按非字面量站点收口。
- 常量只认直接字面量赋值：名字链（`j = k`，`k = "backend.integration.x"`）不传播；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- `__builtins__` 下标 / 属性形（`__builtins__["__import__"] (...)` / `__builtins__.__import__(...)`）不在口径内：分层门禁从未认 `__builtins__` 为 builtins 模块名（执行面 ADR-499 起即认）；此类调用走未解析下标形 / 属性形站点收口（字面量也不豁免），不静默漏过。
- 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，外层调用的目标不是名字）与 `self.g` 未绑定为 getattr 时的嵌套形不在口径内（ADR-505 同款）；嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）不在口径内；运行时门禁兜底。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），本门禁不重复判定；两表登记键各自独立。
