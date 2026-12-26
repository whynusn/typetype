# ADR-508: 执行面门禁字符串常量名字链传播收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（字符串常量名字链传播）+ 新测试 `tests/test_adr508_dynamic_exec_const_name_chain.py` + ADR-508 文档与索引；分层门禁、运行时门禁与生产代码、QML 一字未动
> 前置：ADR-501（执行面字符串常量传播）、ADR-507（分层门禁字符串常量名字链传播，ADR-507 同款抄录搬到执行面）。本轮把 ADR-501 的常量表补上名字链，收口 ADR-507 的已知局限：执行面同款名字链仍不传播——常量只认直接字面量赋值，名字链（`j = k`）不传播，下标键 / getattr 成员名是链式名字时按不可见收口。

## 背景

名字链是执行面常量传播的最后一处盲区：

- `k = "eval"` 后 `j = k` 再 `d[j] (...)`——下标键是名字不是字面量，`_resolve_const_key` 查不到 `j`，执行调用被静默漏过（旧门禁 0 条）；`getattr(builtins, j) (...)`（`j = k`，`k = "eval"`）同款。执行面没有站点 / 边之分，只有报与不报——漏过比降级更彻底。
- 同款盲区遍及全部常量使用点：下标绑定键（`d[j] = eval`，`j = k`，`k = "ev"`，之后 `d[j] (...)` 也不报）、`__builtins__` 下标键（`__builtins__[j] (...)`）、双重嵌套外层成员名（`getattr(self, "g")(builtins, m) (...)`，`m = k`，`k = "eval"`）、属性绑定成员名（`getattr(self, j) (...)`，`j = k`，`k = "ev"`，`self.ev = eval`）、下标 getattr 函数（`d[j] (builtins, "eval") (...)`，`j = k`，`k = "g"`，`d["g"] = getattr`）——一律按不可见收口。
- 链式抄录是单点改动：常量表（`const_strings`）的唯一登记点是 `_bind_name`，解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条 `_bind_target` funnel——一处抄录覆盖全部常量使用点（下标键、成员名、绑定键），不用逐个调用点打补丁。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr508_exec_name_chain.py，旧口径结果见 hidden_files/probe_adr508_exec_name_chain_old.out，新口径结果见 hidden_files/probe_adr508_exec_name_chain_new.out）：

- **下标键 / 成员名 / 绑定键 / 双重嵌套经常量链 16 处**（合成树，旧门禁）：`d[j] (...)` / 三级链 `a -> b -> c` / `getattr(builtins, m) (...)` / `d[j] = eval` 后 `d[j] (...)` / `__builtins__[j] (...)` / 双重嵌套外层成员名经链 / 属性绑定成员名经链 / 下标 getattr 函数经链 / 源重绑后快照 / `del` 源后快照 / 自赋值 `k = k` / 解包链 / `for` 绑定链 / 海象链 / 带注解赋值链 / `with` 绑定链，旧门禁全部 0 条，新门禁逐一报且仅报 1 条（种类仍是 `subscript:eval` / `getattr-builtins:eval` / `__builtins__['exec']` / `getattr-attr:eval`，不新增种类）。
- **不在口径内 3 处新旧一致**：先用后定（`j = k` 在 `k` 赋值之前）/ 链自非常量（`k = get_name()`）/ 链名重绑为第三方（`j = "open"`）旧新均为 0 条。
- **经链到非危险名 2 处新旧一致**：`k = "open"` 经链后 `d[j] (...)` / `getattr(builtins, m) (...)` 旧新均为 0 条——不是执行调用，本来就不管。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——名字链常量形不引入误报（真实树无此类执行调用点），登记表不用动。

## 决定

1. **名字链抄录进 `_bind_name` 的常量登记分支**（唯一改动点）：右值是 `ast.Name` 且该名字当前在 `const_strings` 表内时，按快照语义抄录当前值（`self.bindings.const_strings[name] = self.bindings.const_strings[value.id]`）；字符串字面量右值仍直接记录，其余右值仍清除记录。`_resolve_const_key` 与全部判定调用点一字不动——抄录后的名字与字面量同款参与下标键 / getattr 成员名判定。
2. **快照语义**：抄录只取抄录时刻源名的当前值——源名后续重绑为别的字符串 / 非字符串 / `del` 时，已抄录的值不受影响（`j = k` 后 `k = "open"`，`d[j] (...)` 仍报；`del k` 同款）；多级链逐级抄录（`a -> b -> c` 按源码顺序依次登记）；先用后定不传播（全文件单趟近似——与下标键 / 成员名的常量判定同一近似口径，见 ADR-501 已知局限）。
3. **自赋值不清除**：`k = k`（右值名字即自身且在表内）按抄录分支抄录自身值，常量记录保留——旧口径下自赋值走“其余右值清除”分支，会把常量记录清掉（探针 P14 旧为 0 条）。
4. **绑定形态 funnel 不变**：解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条 `_bind_target` / `_clear_target` funnel，链式常量同样记 / 清（`for j in [k]` / `(j := k)` / `with k as j` / `j: str = k` 与单名赋值同款）。
5. **不新增调用种类**：链解析后的调用沿用既有种类编码（`subscript:eval` / `getattr-builtins:eval` / `__builtins__['exec']` / `getattr-attr:eval` 等）——种类描述调用形态，键值已知后形态不变；登记表键格式一字不动。
6. **登记制不变**：今天全仓仍只有沙箱 runner 的两处执行调用，登记表一字不动。
7. **CI 不用改**：`layering` job 已跑 `scripts/check_dynamic_exec.py`（ADR-499），口径扩展不新增步骤。
8. **运行时门禁不动**：执行调用不走 `find_spec`，没有运行时形态可补（ADR-499 同款）；`layering_runtime_guard.py` 一字未改。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | `_bind_name` 常量登记分支补名字链抄录（右值是已记录的常量名时按快照语义抄录当前值）+ 各函数 / 模块文档字符串同步（`_Bindings.const_strings` 字段文档字符串 + `_resolve_const_key` 文档字符串 + 模块文档字符串字符串常量传播段落 + 名字链段落 + 已知局限段落）+ CLI 与违规文案 ADR-502 → ADR-508 |
| `tests/test_adr508_dynamic_exec_const_name_chain.py`（新） | 26 则：下标调用经链×3、成员名 / 下标绑定目标 / `__builtins__` / 双重嵌套经链×7、快照语义×3、不在口径内×3、绑定形态 funnel×5、经链到非危险名×2、真实树 / 登记表×2、脚本入口×1 |
| `docs/decisions/508-dynamic-exec-const-name-chain.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 508 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：执行面段落补名字链快照语义 + ADR-507 段落之后“执行面同款名字链仍不在口径内”改为已由 ADR-508 收口 |
| `AGENTS.md` §8 | 执行面陷阱条目补名字链口径 + 字符串常量名字链传播陷阱（新条目，分层门禁条目同步：执行面同款已由 ADR-508 收口） |

## 验证

- 目标测试：`tests/test_adr508_dynamic_exec_const_name_chain.py` **26 passed**（其中本轮新增 26 则）；与 ADR-499–502 执行面门禁套件合跑 **183 passed**（35 + 44 + 40 + 38 + 26）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py` 后，新测试文件 19 则失败（7 则通过——全是不在口径内 / 经链到非危险名 / 真实树 / 登记表断言，旧门禁对新形态本就不报），恢复后 26 则全过。
- 探针（hidden_files/probe_adr508_exec_name_chain.py，旧口径结果见 hidden_files/probe_adr508_exec_name_chain_old.out，新口径结果见 hidden_files/probe_adr508_exec_name_chain_new.out）：P1–P9/P13–P19 旧为 0 条、新为 1 条，P10/P11/P12/P20/P21 旧新均为 0 条；真实树 0 违规（登记表不用动）。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-508）”）；`python3 scripts/check_layering.py` 同样 exit 0（分层门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（508 行，0 行差异；编号 001–508 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr508.txt`）：**7194 passed / 0 failed**（510.44s；上轮 7168/0，+26 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播；字符串拼接 / 格式化产生的键不在口径内（ADR-507 同款）。
- 先用后定不传播：`j = k` 在 `k` 赋值之前时 `j` 不记常量（全文件单趟近似，见 ADR-501）；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- 快照语义是近似：源名重绑后链式名字保留旧值——与运行时的真实值一致当且仅当重绑发生在调用之后；门禁不做控制流分析，调用点在重绑之前的链式使用同样按抄录值判定（与 ADR-504/507 的重绑语义同一近似口径）。
- 嵌套属性基（`self.obj.ev`）、经其他模块属性取得的执行函数（`mod.holder.ev`）不在口径内；无运行时兜底（执行调用不走 `find_spec`），靠 code review 补位。
- `getattr(<基>, <非常量>)(...)`（成员名既不是字符串字面量也不是已记录的字符串常量名）不在口径内；`getattr` 外层调用的目标不是名字时（`getattr(f(), "g")(builtins, "eval") (...)` 的三重嵌套目标形）不在口径内。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），本门禁不重复判定；两表登记键各自独立。
