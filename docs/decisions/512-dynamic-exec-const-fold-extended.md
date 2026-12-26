# ADR-512: 执行面门禁字符串常量折叠扩展形态收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 口径扩展（字符串常量折叠扩展形态：重复 / `%` 字典映射 / `.format()` 关键字实参 / 转换与格式规约）+ 新测试 `tests/test_adr512_dynamic_exec_const_fold_extended.py` + ADR-510 测试四则翻转 + ADR-512 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-510（执行面门禁字符串常量拼接 / 格式化折叠传播）、ADR-511（分层门禁同款扩展形态）。本轮把 ADR-511 的扩展折叠器搬到执行面，收口 ADR-510/511 的已知局限：字符串重复、``%`` 字典映射、``.format()`` 关键字实参、带转换 / 格式规约的占位不在执行面口径内。

## 背景

四种扩展形态是执行面折叠器的最后一处盲区：

- `k = "eval" * 1` 后 `d[k] (...)`——右值是 `BinOp(Mult)`，`_bind_name` 的常量登记分支只认 `_fold_const_str` 能折叠的形态，重复形走“其余右值清除”分支，下标键不可见，执行调用被静默漏过（执行面无站点概念，不可见即不报，比降级更彻底）。反射形（`1 * "eval"`）同款。
- 同款盲区遍及全部常量使用点：内联成员名（`getattr(builtins, "%(m)s" % {"m": "eval"})(...)`）、下标键（`d["ev" * 1] (...)`，`d["ev"]` 已绑）、下标绑定键（`d["{k}".format(k="ev")] = eval` 后 `d["ev"] (...)`）、双重嵌套成员名（`getattr(self, "g")(builtins, "eval" * 1)(...)`）、名字链经重复（`j = k`，`k = "eval" * 1`）——一律按不可见收口。`%` 字典映射（`"%(m)s" % {"m": "eval"}`）、`.format()` 关键字实参（`"{name}".format(name="eval")`）、转换（`"{0!s}".format(...)` / `f"{base!s}"`）与格式规约（`"{:>2}".format(...)` / `f"{base:>2}"`，含嵌套规约 `f"{base:{w}}"`)同款：右值不是已折叠形态，登记分支一律清除。
- 折叠仍是单点改动：常量登记的唯一入口是 `_bind_name`，常量解析的唯一入口是 `_resolve_const_key`——两者共用 `_fold_const_str`，一处扩展覆盖全部常量使用点（下标键、成员名、绑定键、双重嵌套成员名），不用逐个调用点打补丁；内联在调用点的扩展形态表达式同样经 `_resolve_const_key` 折叠。
- 扩展形态的求值是纯字符串运算：`%` / `.format()` / f-string 规约按 Python 真实语义求值（直接调 `template % mapping` / `template.format(*values, **kwargs)` / `format(value, spec)`，全部输入都是已折叠的常量字符串），不执行被测代码；属性占位（`"{0.__class__}".format("eval")`）同样只产出字符串（`"<class 'str'>"`），不触及被测对象。求值失败一律返回 None，不抛异常。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr512_exec_const_fold_extended.py，旧口径结果见 hidden_files/probe_adr512_exec_const_fold_extended_old.out，新口径结果见 hidden_files/probe_adr512_exec_const_fold_extended_new.out）：

- **扩展形态经常量 21 处**（合成树，旧门禁）：重复绑定 / 重复拼接内联 / 反射重复 / 成员名经重复 / 下标键经重复 / `%` 字典映射绑定 / 内联 / 名字实参 / 成员名经字典映射（exec）/ `.format()` 关键字实参绑定 / 内联（exec）/ 位置+关键字混合 / 转换 `!s` / 格式规约不改值 / f-string 格式规约 / 转换 `!s` / 嵌套规约 / 快照（`j = k * 1 + "al"` 后 `k` 重绑）/ 绑定键经关键字实参 / 名字链经重复 / 双重嵌套成员名经重复，旧门禁 21 处均为 0 条（执行面无站点概念，不可见即不报），新门禁逐一报且仅报 1 条执行违规（`动态执行调用 subscript:eval` / `getattr-builtins:eval` / `getattr-builtins:exec`）。
- **新形态后非危险名 10 处**：转换 `!r` 带引号（`"{0!r}".format(...)` / `f"{base!r}"`）/ 重复后第三方 / `%` 字典映射后第三方 / `.format()` 关键字实参后第三方 / f-string 规约补空格后非危险名 / `.format()` 规约补空格后非危险名 / `.format()` 属性占位 / 零重复与负重复折叠为空串（`d[""]` 不是危险名）/ 反射重复后第三方，旧新均为 0 条——折叠值不是危险名时本来就不报，折叠后仍不报（与字面量同款）。其中 `!a` 经探针核实与 `!r` 同款带引号（`ascii()` 是 repr 式求值，`f"{base!a}"` 折叠为 `"'eval'"`），故 `!a` 同样干净。
- **不在口径内 11 处新旧一致**：超限重复（`"a" * 100000`，结果超 4096 字符）/ `%` 字典缺键 / `%` 字典非字符串键 / `.format()` 关键字实参非常量 / `.format()` `**` 解包 / f-string 非法规约（`f"{base:>x}"`）/ `.format()` 非法规约（`"{:>x}"`）/ `%` 字典 `**` 解包 / `%` 字典值非常量 / 重复次数非整数字面量（`"eval" * "b"`）/ 重复次数是 `bool`（`"eval" * True`）/ 零 / 负重复折叠为空串，旧新均为 0 条——折叠失败即不可见，不抛异常。
- **真实树新形态 0 处**：新门禁在真实树上 0 违规——扩展形态常量形不引入误报（真实树无此类执行调用点），登记表不用动；登记表键精确相等（runner 的两处调用）。

## 决定

1. **整数字面量求值 `_fold_const_int(node)`**（ADR-511 同款搬到执行面）：`int` 常量直接取值，一元 `+` / `-` 递归求值；`bool` 不当整数（`True` 是 `int` 子类，但 `"..." * True` 不在口径内）；名字不产出整数（常量表只记字符串）。非整数字面量时返回 None。
2. **折叠长度上限 `_MAX_FOLDED_STR_LEN = 4096`**（ADR-511 同款）：成员名 / 键都是短字符串，单次折叠结果超过上限即不可折叠——既防 `"a" * 100000` 式超大分配，也防 `%` / `.format()` / f-string 里 `{:>100000}` 式宽度规约撑出的超大串。宽度类数字段超过上限时直接判不可折叠，不求值（`_format_width_too_large` 扫数字段；精度段同款数字段一并拒掉，宁可保守回落为不可见）。
3. **字符串重复（`BinOp(Mult)`）**：一边折叠为字符串、一边是整数字面量时按 Python 语义求值（含反射形 `2 * "ab"` 与一元 `+` / `-` 次数；`""` 乘任何次与零 / 负次数折叠为空串 `""`；结果超上限即不可折叠）。其余形态（次数是名字 / 调用结果 / `bool` / 非整数）不折叠。
4. **`%` 字典映射**：右值是字典字面量、全部键与值都可折叠为字符串时按 `template % mapping` 求值（键与值都可是名字；`{**other}` 解包不在口径内；缺键 / 非字符串键 / 求值报错时返回 None）。元组实参与单实参分支一字不动；模板先过宽度上限检查。
5. **`.format()` 关键字实参与转换 / 格式规约**：位置实参与关键字实参都可折叠时按 `template.format(*values, **kwargs)` 真实语义求值——关键字实参（`keyword.arg is None` 的 `**` 解包不在口径内）、转换 `!s` / `!r` / `!a`、格式规约（含嵌套占位）、属性 / 下标占位（`"{0.__class__}"`）同款；求值报错（`IndexError` / `KeyError` / `ValueError` / `TypeError` / `AttributeError`）时返回 None。ADR-510 的 `string.Formatter().parse` 预检随之删除（真实求值 + try/except 已覆盖全部非法形），`import string` 同步删除。
6. **f-string 转换 / 格式规约**：`FormattedValue` 的转换与格式规约同款折叠——规约是 `JoinedStr` 时递归折叠（嵌套规约 `f"{base:{w}}"` 同款，`w` 须可折叠）；转换 `!s` → `str()`、`!r` → `repr()`、`!a` → `ascii()` 后再 `format(converted, spec)`；规约含超限宽度数字段或求值报错时返回 None。无转换无规约时行为与 ADR-510 一字不动。
7. **快照语义不变**：折叠只取折叠时刻源名的当前值——源名后续重绑为别的字符串 / 非字符串 / `del` 时，已折叠的值不受影响（`j = k * 1 + "al"` 后 `k = "open"`，`d[j]` 仍报执行违规）；多级链逐级折叠（`k = "eval" * 1` 后 `j = k` 按折叠值抄录）；先用后定不传播（全文件单趟近似——与成员名 / 下标键的常量判定同一近似口径，见 ADR-501 已知局限）。
8. **不新增违规种类**：折叠后的调用沿用既有三分法；唯一变化是扩展形态名字由“不可见”变为“可见”后的判定精化——危险名由 0 条变为执行违规 1 条、非危险名仍为 0 条、不可折叠形仍为 0 条。登记表键格式一字不动。
9. **登记制不变**：今天全仓仍只有沙箱 runner 的两处执行调用，登记表一字不动。
10. **CI 不用改**：`layering` job 已同步跑 `scripts/check_dynamic_exec.py`（ADR-492/499），口径扩展不新增步骤；CLI 文案 ADR-510 → ADR-512（2 个断言文件同步：`test_adr508_dynamic_exec_const_name_chain.py` 与 `test_adr510_dynamic_exec_const_fold.py`）。
11. **运行时门禁不动**：扩展形态调用不走 `find_spec` 之外的路径——静态门禁是执行面的判定防线，运行时门禁（`find_spec` 守卫 finder）只拦动态导入，与静态折叠无关。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_dynamic_exec.py` | 新增 `_MAX_FOLDED_STR_LEN`（4096）+ `_fold_const_int`（整数字面量求值）+ `_format_width_too_large`（宽度数字段上限检查）+ `_fold_const_str` 扩展四形态（`*` 重复 / `%` 字典映射 / `.format()` 关键字实参 + 转换 / 格式规约 / f-string 转换 / 格式规约含嵌套）+ 删 `string.Formatter().parse` 预检与 `import string` + 模块 / `_resolve_const_key` / `_bind_name` / 违规文案 / CLI 文档字符串与文案 ADR-510 → ADR-512 |
| `tests/test_adr512_dynamic_exec_const_fold_extended.py`（新） | 46 则：重复×12、`%` 字典映射×9、`.format()` 关键字实参 / 转换 / 规约×11、f-string 转换 / 规约 / 嵌套×7、快照 / 绑定键 / 名字链 / 双重嵌套×4、真实树 / 登记表×2、脚本入口×1 |
| `tests/test_adr510_dynamic_exec_const_fold.py` | 四则原“不在口径内”测试翻转：重复 / `%` 字典映射 / `.format()` 关键字实参三则改为报 1 条断言，f-string 格式规约一则改为“折叠为补空格后的非危险名”断言（`f"{base:>10}"`，`base = "eval"` → `"      eval"`，可见但非危险）+ 模块文档字符串同步 + CLI 文案 ADR-510 → ADR-512 |
| `tests/test_adr508_dynamic_exec_const_name_chain.py` | 脚本入口断言的 CLI 文案 ADR-510 → ADR-512（2 处） |
| `docs/decisions/512-dynamic-exec-const-fold-extended.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 512 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：执行面同款扩展形态已由 ADR-512 收口；“动态执行面门禁”节：折叠形态段落同步（扩展形态 + 4096 上限） |
| `AGENTS.md` §8 | 折叠陷阱条目同步（执行面扩展形态自 ADR-512 起折叠传播；分层门禁“执行面同款扩展形态待 ADR-512”改为已收口） |

## 验证

- 目标测试：`tests/test_adr512_dynamic_exec_const_fold_extended.py` **46 passed**（其中本轮新增 46 则）+ `tests/test_adr510_dynamic_exec_const_fold.py` 34 passed；分层 + 执行面门禁套件合跑 **666 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_dynamic_exec.py tests/test_adr508_dynamic_exec_const_name_chain.py tests/test_adr510_dynamic_exec_const_fold.py` 后，新测试文件 22 则失败（24 则通过——全部是不在口径内 / 新形态后非危险名 / 真实树 / 登记表断言，旧门禁对新形态按旧口径判定），恢复后 46 则全过。
- 探针（hidden_files/probe_adr512_exec_const_fold_extended.py，旧口径结果见 hidden_files/probe_adr512_exec_const_fold_extended_old.out，新口径结果见 hidden_files/probe_adr512_exec_const_fold_extended_new.out）：P1–P13/P15/P18/P19/P22/P24–P27 旧为 0 条、新为 1 条，P14/P16/P17/P20/P21/P23/P28–P43 旧新均为 0 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_dynamic_exec.py` 在真实树上 exit 0（“动态执行面规则通过（ADR-512）”）；`python3 scripts/check_layering.py` 同样 exit 0（分层门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（512 行，0 行差异；编号 001–512 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr512.txt`）：**7354 passed / 0 failed**（上轮 7308/0，+46 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 折叠只认扩展后的形态：超限重复（结果超 4096 字符）、`%` 字典缺键 / 非字符串键 / `**` 解包、`.format()` 关键字实参非常量 / `**` 解包 / 非法规约、f-string 非法规约、重复次数非整数字面量（名字 / 调用结果 / `bool`）不在口径内；折叠失败即不可见，不抛异常——执行面无站点概念，不可见即不报，靠 code review 补位。
- 零 / 负重复折叠为空串：`d[""]` 不是危险名，不报执行违规；运行时 `d[""]` 本身是普通下标访问，门禁不管运行时语义。
- 先用后定不传播：`j = k * 1` 在 `k` 赋值之前时 `j` 不记常量（全文件单趟近似，见 ADR-501）；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-501 同款）。
- 快照语义是近似：源名重绑后折叠名字保留旧值——与运行时的真实值一致当且仅当重绑发生在调用之后；门禁不做控制流分析，调用点在重绑之前的折叠使用同样按折叠值判定（与 ADR-501/508/510 的重绑语义同一近似口径）。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-508 同款）；嵌套属性基（`self.obj.ev`）、经其他模块属性取得的执行函数（`mod.holder.ev`）、三重嵌套目标形不在口径内；执行调用不走 `find_spec` 之外的路径，没有运行时兜底之外的静态防线。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的 `eval` 不在门禁内，仍靠 `ui_probe` 静态规则。
- `__import__` / `import_module` 仍归分层门禁（`check_layering.py`），`eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），两表登记键各自独立；分层与执行面两条常量传播链至此全部闭合（478→512）。
