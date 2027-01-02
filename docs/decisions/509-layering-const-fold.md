# ADR-509: 分层门禁字符串常量拼接 / 格式化传播收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（字符串常量拼接 / 格式化折叠传播）+ 新测试 `tests/test_adr509_layering_const_fold.py` + ADR-509 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-504（分层门禁字符串常量传播）、ADR-506（动态导入首参经常量传播）、ADR-507（分层门禁字符串常量名字链传播）。本轮加共享折叠器 `_fold_const_str`，收口 ADR-507/508 的已知局限：字符串拼接 / 格式化产生的键不在口径内——常量只认直接字面量赋值与名字链，拼接 / 格式化后的键按不可见收口。

## 背景

拼接 / 格式化是常量传播的最后一处盲区：

- `k = "backend." + "integration.x"` 后 `import_module(k)`——首参是名字，名字在常量表里查不到（`_bind_assignment` 只认字面量与名字链右值，拼接右值走“其余右值清除”分支），边规则够不着；站点检查把它当“目标不可见”记一处非字面量站点，禁层边被降级为须登记的站点，合法层调用（`k = "backend." + "ports.x"`）也白白占一个登记位。
- 同款盲区遍及全部常量使用点：内联首参（`import_module("backend." + "integration.x")`）、getattr 成员名（`getattr(importlib, "import" + "_module")(...)`）、下标键（`d["i" + "m"] (...)`，`d["im"]` 已绑）、下标绑定键（`d[k] = …`，`k = "im" + ""`）、双重嵌套首参、名字链经拼接（`j = k`，`k = "backend." + "integration.x"`）——一律按不可见收口。其中下标键经拼接时边与站点双双静默（旧门禁 0 条），比降级更彻底。`%` 格式化（`"%s" % "backend.integration.x"`）、`.format()`（`"{}.{}".format("backend.integration", "x")`）、f-string（`f"{base}.x"`）同款：右值不是字面量也不是名字，登记分支一律清除。
- 折叠是单点改动：常量登记的唯一入口是 `_bind_assignment`，常量解析的唯一入口是 `_resolve_const_key`——两者共用一个新折叠器 `_fold_const_str`，一处折叠覆盖全部常量使用点（首参、下标键、成员名、绑定键），不用逐个调用点打补丁；内联在调用点的拼接 / 格式化表达式（`import_module("a" + "b")`）同样经 `_resolve_const_key` 折叠。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr509_const_fold.py，旧口径结果见 hidden_files/probe_adr509_const_fold_old.out，新口径结果见 hidden_files/probe_adr509_const_fold_new.out）：

- **拼接 / 格式化经常量 21 处**（合成树，旧门禁）：内联首参拼接 / 绑定拼接 / 名+字面量 / 字面量+名 / 三连拼 / `%` 绑定 / `%` 内联 / `%` 名字实参 / `.format()` 花括号 / `.format()` 数字占位 / f-string 字面量段 / f-string 名字段 / 成员名拼接 / 下标键拼接 / 快照（`j = k + ".x"` 后 `k` 重绑）/ `__import__` 拼接 / 双重嵌套首参拼接 / 名字链经拼接 / 成员名经 `%`，旧门禁 20 处为站点 1 条、1 处（下标键拼接 P16）为 0 条，新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **合法层 / 第三方 / 成员名非导入 3 处**：`k = "backend." + "ports.x"` / `k = "o" + "s"` / `getattr(importlib, "meta" + "data")("x")`，旧门禁均为站点 1 条、新门禁均为 0 条——合法边与第三方本来就不报，成员名非导入本来就不管，折叠后不再占登记位（与字面量同款）。
- **不在口径内 8 处新旧一致**：字符串重复（`"..." * 1 + "x"`）/ `%` 字典映射 / `.format()` 关键字实参 / 带格式规约的 f-string（`f"{base:>10}"`）/ `.format()` 非常量实参 / 拼接非字符串（`"..." + 1`）/ f-string 名字非常量 / `%` 实参数量不匹配，旧新均为站点 1 条——折叠失败即不可见，不抛异常。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——拼接 / 格式化常量形不引入误报（真实树无此类动态导入调用点），登记表不用动；非字面量站点集合与白名单键精确相等。

## 决定

1. **共享折叠器 `_fold_const_str(node, const_strings)`**（唯一新增函数）：静态可折叠字符串表达式求值——字面量直接取值；名字在表内时取记录值；`+` 拼接（两边都折叠为字符串时递归折叠，`"a" + "b" + "c"` 与 `k + ".x"` 同款）；`%` 格式化（模板与全部实参都可折叠时按 Python 语义求值，元组实参与单实参同款）；无关键字实参的 `.format()`（模板与全部位置实参都可折叠，占位只允许 `{}` / `{N}`，无转换与格式规约时按 Python 语义求值）；f-string（全部段是字面量或可折叠名字、无转换与格式规约时拼接）。任一部分不可折叠或求值报错（实参数量不匹配、类型不对、占位越界等）时返回 None——折叠失败即不可见，不抛异常。
2. **`_resolve_const_key` 委托给 `_fold_const_str`**：字面量 / 名字两支并入折叠器，全部调用点（首参、下标键、成员名、绑定键）一字不动——内联在调用点的拼接 / 格式化表达式与绑定后的名字同款按折叠值判定。
3. **`_bind_assignment` 的常量登记分支改调折叠器**：右值静态可折叠为字符串时记折叠值（字面量直接记；名字链 `j = k` 仍按快照语义抄录源名的当前值——折叠器的名字分支读表时值即当前值；拼接 / 格式化右值记折叠时刻的表值）；其余右值（非字符串常量 / 不可折叠）清除记录。登记仍在 `_resolve_dynamic_expr` 之后——右值里的 `d[k]` 按旧表解析，不受本次赋值影响。
4. **快照语义不变**：折叠只取折叠时刻源名的当前值——源名后续重绑为别的字符串 / 非字符串 / `del` 时，已折叠的值不受影响（`j = k + ".x"` 后 `k = "os"`，`import_module(j)` 仍报禁层边）；多级链逐级折叠（`k = "a" + "b"` 后 `j = k` 按折叠值抄录）；先用后定不传播（全文件单趟近似——与成员名 / 下标键 / 首参的常量判定同一近似口径，见 ADR-504 已知局限）。
5. **不新增违规种类**：折叠后的调用沿用既有三分法；唯一变化是拼接 / 格式化名字由“不可见”变为“可见”后的判定精化——禁层边由站点 1 条（下标键经拼接由 0 条）变为边 1 条、合法层与第三方由站点 1 条变为 0 条、成员名非导入由站点 1 条变为 0 条、不可折叠形仍为站点 1 条。登记表键格式一字不动。
6. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
7. **CI 不用改**：`layering` job 已跑 `scripts/check_layering.py`（ADR-492），口径扩展不新增步骤。
8. **运行时门禁不动**：`layering_runtime_guard.py` 一字未改——任何形态的动态导入在目标首次导入时都走 `find_spec`，拼接 / 格式化形态照常拦截（本轮以子进程测试锁死）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_fold_const_str`（`+` / `%` / `.format()` / f-string 四形态折叠）+ `_resolve_const_key` 委托给折叠器 + `_bind_assignment` 常量登记分支改调折叠器 + 各函数 / 模块文档字符串同步（模块文档字符串字符串常量传播段落 + `_DynamicImportAliasCollector` 类文档字符串 + `_Bindings.const_strings` 字段文档字符串 + `_resolve_const_key` 文档字符串）+ CLI 与违规文案 ADR-491/507 → ADR-491/509 + `check_tree` 文档字符串 ADR-495/496/497/498/503/504/505/506/507 → ADR-495/496/497/498/503/504/505/506/507/509 |
| `tests/test_adr509_layering_const_fold.py`（新） | 34 则：拼接×7、 `%`×3、`.format()`×2、f-string×2、成员名 / 下标键 / 快照 / `__import__` / 双重嵌套 / 名字链 / 成员名经 `%`×7、不在口径内×8、成员名非导入×1、真实树 / 登记表×1、运行时门禁×2、脚本入口×1 |
| `tests/test_adr503_layering_cross_base_alias.py` / `tests/test_adr504_layering_const_strings.py` / `tests/test_adr505_layering_nested_getattr.py` / `tests/test_adr506_layering_import_first_arg_const.py` / `tests/test_adr507_layering_const_name_chain.py` | 脚本入口断言的 CLI 文案 ADR-491/507 → ADR-491/509（各 1 行） |
| `docs/decisions/509-layering-const-fold.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 509 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：字符串常量传播段落补拼接 / 格式化折叠 + ADR-507 段落之后补 ADR-509 段落 |
| `AGENTS.md` §8 | ADR-507 陷阱条目同步（拼接 / 格式化自 ADR-509 起折叠传播）+ 字符串常量拼接 / 格式化折叠传播陷阱（新条目） |

## 验证

- 目标测试：`tests/test_adr509_layering_const_fold.py` **34 passed**（其中本轮新增 34 则）；与 ADR-491–508 门禁套件合跑 **540 passed**。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py tests/test_adr506_layering_import_first_arg_const.py tests/test_adr507_layering_const_name_chain.py` 后，新测试文件 23 则失败（11 则通过——全是不在口径内站点 / 真实树 / 运行时门禁断言，旧门禁对新形态按旧口径判定），恢复后 34 则全过。
- 探针（hidden_files/probe_adr509_const_fold.py，旧口径结果见 hidden_files/probe_adr509_const_fold_old.out，新口径结果见 hidden_files/probe_adr509_const_fold_new.out）：P1–P5/P8–P15/P17–P21 旧为站点 1 条（P16 旧为 0 条）、新为边 1 条，P6/P7/P30 旧为站点 1 条、新为 0 条，P22–P29 旧新均为站点 1 条；真实树新形态 0 处（登记表不用动）；非字面量站点集合与白名单键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/509）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（509 行，0 行差异；编号 001–509 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr509.txt`）：**7228 passed / 0 failed**（417.85s；上轮 7194/0，+34 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 折叠只认四形态：字符串重复（`"ab" * 2`）、`%` 字典映射（`"%(m)s" % {...}`）、`.format()` 关键字实参（`"{name}".format(name=...)`）、带转换 / 格式规约的占位（`"{0!r}"` / `"{:>10}"` / `f"{base:>10}"`）不在口径内；折叠失败即不可见，按非字面量站点收口，不静默漏过。
- 先用后定不传播：`j = k + ".x"` 在 `k` 赋值之前时 `j` 不记常量（全文件单趟近似，见 ADR-504）；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- 快照语义是近似：源名重绑后折叠名字保留旧值——与运行时的真实值一致当且仅当重绑发生在调用之后；门禁不做控制流分析，调用点在重绑之前的折叠使用同样按折叠值判定（与 ADR-504/507 的重绑语义同一近似口径）。
- 执行面同款拼接 / 格式化仍不传播：`check_dynamic_exec.py` 的 `_bind_name` 常量登记分支与 `_resolve_const_key` 未改（`k = "ev" + "al"` 后 `d[k] (...)` / `getattr(builtins, k) (...)` 仍按不可见收口）；执行调用无运行时兜底，靠 code review 补位，待后续轮次按本轮同款折叠收口。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-507 同款）；嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）、三重嵌套目标形不在口径内；运行时门禁兜底。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），本门禁不重复判定；两表登记键各自独立。
