# ADR-507: 分层门禁字符串常量名字链传播收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（字符串常量名字链传播）+ 新测试 `tests/test_adr507_layering_const_name_chain.py` + ADR-507 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-504（分层门禁字符串常量传播）、ADR-506（分层门禁动态导入首参经常量传播）。本轮把 ADR-504 的常量表补上名字链，收口 ADR-504/506 的已知局限：常量只认直接字面量赋值，名字链（`j = k`）不传播——首参 / 下标键 / getattr 成员名是链式名字时按不可见收口。

## 背景

名字链是常量传播的最后一处盲区：

- `k = "backend.integration.x"` 后 `j = k` 再 `import_module(j)`——首参是名字不是字面量，`_resolve_const_key` 查不到 `j`，边规则够不着；站点检查把它当“目标不可见”记一处非字面量站点，禁层边被降级为须登记的站点，合法层调用（`k = "backend.ports.x"`）也白白占一个登记位。
- 同款盲区遍及全部常量使用点：getattr 成员名（`m = k`，`k = "import_module"`）、下标键（`d[j] (...)`，`j = k`，`k = "im"`）、下标绑定键（`d[j] = importlib.import_module`）、双重嵌套首参（`mod = k`）——一律按不可见收口。其中下标键经链时边与站点双双静默（旧门禁 0 条），比降级更彻底。
- 链式抄录是单点改动：常量表（`const_strings`）的唯一登记点是 `_bind_assignment`，解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条 funnel——一处抄录覆盖全部常量使用点（首参、下标键、成员名、绑定键），不用逐个调用点打补丁。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr507_name_chain.py，旧口径结果见 hidden_files/probe_adr507_name_chain_old.out，新口径结果见 hidden_files/probe_adr507_name_chain_new.out）：

- **首参 / 成员名 / 下标键 / 双重嵌套经常量链 15 处**（合成树，旧门禁）：`import_module(j)` / 三级链 `a -> b -> c` / `getattr(importlib, m)(...)` / `d[j] (...)` / `d[j] = …` / 双重嵌套首参经链 / 源重绑后快照 / `del` 源后快照 / 自赋值 `k = k` / 解包链 / `for` 绑定链 / 海象链 / 带注解赋值链 / 相对形经链 / `__import__(j)`，旧门禁 13 处为站点 1 条、2 处（下标键经链 P6/P7）为 0 条，新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **合法层 / 第三方 / 成员名非导入 3 处**：`k = "backend.ports.x"` / `k = "os"` / `k = "metadata"` 经链，旧门禁均为站点 1 条、新门禁均为 0 条——合法边与第三方本来就不报，成员名非导入本来就不管，链解析后不再占登记位（与字面量同款）。
- **不在口径内 3 处新旧一致**：先用后定（`j = k` 在 `k` 赋值之前）/ 链自非常量（`k = get_name()`）旧新均为站点 1 条；链名重绑为第三方（`j = "os"`）旧新均为 0 条。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——名字链常量形不引入误报（真实树无此类动态导入调用点），登记表不用动；非字面量站点集合与白名单键精确相等。

## 决定

1. **名字链抄录进 `_bind_assignment` 的常量登记分支**（唯一改动点）：右值是 `ast.Name` 且该名字当前在 `const_strings` 表内时，按快照语义抄录当前值（`self.const_strings[name] = self.const_strings[value.id]`）；字符串字面量右值仍直接记录，其余右值仍清除记录。`_resolve_const_key` 与全部判定调用点一字不动——抄录后的名字与字面量同款参与首参 / 下标键 / 成员名判定。
2. **快照语义**：抄录只取抄录时刻源名的当前值——源名后续重绑为别的字符串 / 非字符串 / `del` 时，已抄录的值不受影响（`j = k` 后 `k = "backend.ports.x"`，`import_module(j)` 仍报禁层边；`del k` 同款）；多级链逐级抄录（`a -> b -> c` 按源码顺序依次登记）；先用后定不传播（全文件单趟近似——与成员名 / 下标键 / 首参的常量判定同一近似口径，见 ADR-504 已知局限）。
3. **自赋值不清除**：`k = k`（右值名字即自身且在表内）按抄录分支抄录自身值，常量记录保留——旧口径下自赋值走“其余右值清除”分支，会把常量记录清掉（探针 P14 旧为站点 1 条）。
4. **绑定形态 funnel 不变**：解包 / `for` / `with` / 海象 / 带注解赋值目标走同一条 `_bind_assignment` / `_clear_target` funnel，链式常量同样记 / 清（`for j in [k]` / `(j := k)` / `j: str = k` 与单名赋值同款）。
5. **不新增违规种类**：链解析后的调用沿用既有三分法；唯一变化是链式名字由“不可见”变为“可见”后的判定精化——禁层边由站点 1 条（下标键经链由 0 条）变为边 1 条、合法层与第三方由站点 1 条变为 0 条、成员名非导入由站点 1 条变为 0 条、链自非常量 / 先用后定仍为站点 1 条。登记表键格式一字不动。
6. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
7. **CI 不用改**：`layering` job 已跑 `scripts/check_layering.py`（ADR-492），口径扩展不新增步骤。
8. **运行时门禁不动**：`layering_runtime_guard.py` 一字未改——任何形态的动态导入在目标首次导入时都走 `find_spec`，名字链形态照常拦截（本轮以子进程测试锁死）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | `_bind_assignment` 常量登记分支补名字链抄录（右值是已记录的常量名时按快照语义抄录当前值）+ 各函数 / 模块文档字符串同步（`_DynamicImportAliasCollector` 类文档字符串 + 模块文档字符串字符串常量传播段落）+ CLI 与违规文案 ADR-491/506 → ADR-491/507 + `check_tree` 文档字符串 ADR-495/496/497/498/503/504/505/506 → ADR-495/496/497/498/503/504/505/506/507 |
| `tests/test_adr507_layering_const_name_chain.py`（新） | 26 则：首参经常量链×4、成员名 / 下标键 / 双重嵌套经链×4、快照语义×3、不在口径内×3、绑定形态 funnel×4、相对形 / `__import__` / 成员名非导入×3、真实树 / 登记表×2、运行时门禁×2、脚本入口×1 |
| `tests/test_adr504_layering_const_strings.py` | 名字链对照测试 `test_getattr_member_const_chain_not_propagated_is_site` 改名 `test_getattr_member_const_chain_propagated_flagged`、断言由站点 1 条改为边违规（ADR-504 时不在口径内，ADR-507 已收口）+ 模块文档字符串同步 + 脚本入口断言的 CLI 文案 ADR-491/506 → ADR-491/507 |
| `tests/test_adr503_layering_cross_base_alias.py` / `tests/test_adr505_layering_nested_getattr.py` / `tests/test_adr506_layering_import_first_arg_const.py` | 脚本入口断言的 CLI 文案 ADR-491/506 → ADR-491/507（各 1 行）；ADR-506 测试模块文档字符串“不在口径内”列表同步（名字链已由 ADR-507 收口） |
| `docs/decisions/507-layering-const-name-chain.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 507 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：字符串常量传播段落补名字链快照语义 + ADR-506 段落之后补 ADR-507 段落 |
| `AGENTS.md` §8 | ADR-506 陷阱条目同步（名字链自 ADR-507 起抄录传播）+ 字符串常量名字链传播陷阱（新条目） |

## 验证

- 目标测试：`tests/test_adr507_layering_const_name_chain.py` **26 passed**（其中本轮新增 26 则）；与 ADR-491–506 门禁套件合跑 **480 passed**（446 + 26 + ADR-490 附带 8 则）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py tests/test_adr506_layering_import_first_arg_const.py` 后，新测试文件 19 则失败（7 则通过——全是不在口径内站点 / 链名重绑为第三方 / 真实树 / 登记表 / 运行时门禁断言，旧门禁对新形态按旧口径判定），恢复后 26 则全过；旧对照测试在旧 HEAD 上按旧名断言旧行为同样通过（`test_getattr_member_const_chain_not_propagated_is_site`）。
- 探针（hidden_files/probe_adr507_name_chain.py，旧口径结果见 hidden_files/probe_adr507_name_chain_old.out，新口径结果见 hidden_files/probe_adr507_name_chain_new.out）：P1/P2/P5/P8/P9/P13–P20 旧为站点 1 条、新为边 1 条，P6/P7 旧为 0 条、新为边 1 条，P3/P4/P21 旧为站点 1 条、新为 0 条，P10/P11 旧新均为站点 1 条，P12 旧新均为 0 条；真实树新形态 0 处（登记表不用动）；非字面量站点集合与白名单键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/507）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（507 行，0 行差异；编号 001–507 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过（783 文件）。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮重跑，`hidden_files/full_run_adr507_rerun.txt`）：**7168 passed / 0 failed**（507.91s；上轮 7142/0，+26 恰为本轮新增测试）。首跑 7167 passed / 1 failed，唯一失败是 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 的 `app-load-text-chain` 时序抖动（未找到本地文库节点 `打词必备单字`）——与改动无关（本轮只改门禁脚本与测试 / 文档，未动生产代码与 QML），同一代码单独重跑场景文件 6 passed，已证实为环境性失败（ADR-490 同款）；重跑全量后全绿。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播；字符串拼接 / 格式化产生的键不在口径内（ADR-501 同款）。
- 先用后定不传播：`j = k` 在 `k` 赋值之前时 `j` 不记常量（全文件单趟近似，见 ADR-504）；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- 快照语义是近似：源名重绑后链式名字保留旧值——与运行时的真实值一致当且仅当重绑发生在调用之后；门禁不做控制流分析，调用点在重绑之前的链式使用同样按抄录值判定（与 ADR-504 的重绑语义同一近似口径）。
- 执行面同款名字链仍不传播：`check_dynamic_exec.py` 的 `const_strings` 登记分支未改（`k = "eval"` 后 `j = k` 再 `d[j] (...)` / `getattr(builtins, j) (...)` 仍按不可见收口）；执行调用无运行时兜底，靠 code review 补位，待后续轮次按本轮同款抄录收口。
- 常量名字链经 `__builtins__` 下标 / 属性形不在口径内：分层门禁从未认 `__builtins__` 为 builtins 模块名（执行面 ADR-499 起即认）；此类调用走未解析下标形 / 属性形站点收口（字面量也不豁免），不静默漏过。
- 三重嵌套目标形（`getattr(f(), "g")(...)(...)`，外层调用的目标不是名字）与 `self.g` 未绑定为 getattr 时的嵌套形不在口径内（ADR-505 同款）；嵌套属性基（`self.obj.im`）、经其他模块属性取得的导入函数（`mod.holder.im`）不在口径内；运行时门禁兜底。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），本门禁不重复判定；两表登记键各自独立。
