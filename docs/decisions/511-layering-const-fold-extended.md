# ADR-511: 分层门禁字符串常量折叠扩展形态收口

<!-- 状态: accepted | 决策日期: 2026-12-03 | 最后验证: 2026-12-03 -->

> 日期：2026-12-03 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 口径扩展（字符串常量折叠扩展形态：重复 / `%` 字典映射 / `.format()` 关键字实参 / 转换与格式规约）+ 新测试 `tests/test_adr511_layering_const_fold_extended.py` + ADR-509 测试四则翻转 + ADR-511 文档与索引；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-509（分层门禁字符串常量拼接 / 格式化折叠传播）、ADR-510（执行面同款拼接 / 格式化折叠传播）。本轮扩展 ADR-509 的共享折叠器 `_fold_const_str`，收口 ADR-509/510 的已知局限：字符串重复、``%`` 字典映射、``.format()`` 关键字实参、带转换 / 格式规约的占位不在口径内。

## 背景

四种扩展形态是折叠器的最后一处盲区：

- `k = "backend.integration.x" * 1` 后 `import_module(k)`——右值是 `BinOp(Mult)`，`_bind_assignment` 的常量登记分支只认 `_fold_const_str` 能折叠的形态，重复形走“其余右值清除”分支，边规则够不着；站点检查把它当“目标不可见”记一处非字面量站点，禁层边被降级为须登记的站点。反射形（`1 * "backend.integration.x"`）同款。
- 同款盲区遍及全部常量使用点：内联首参（`import_module("%(m)s" % {"m": "backend.integration.x"})`）、getattr 成员名（`getattr(importlib, "import_module" * 1)(...)`）、下标键（`d["im" * 1] (...)`，`d["im"]` 已绑）、下标绑定键（`d["{k}".format(k="im")] = importlib.import_module` 后 `d["im"] (...)`）、`__import__` 首参、名字链经重复（`j = k`，`k = "backend.integration.x" * 1`）——一律按不可见收口。其中下标键 / 绑定键经新形态时边与站点双双静默（旧门禁 0 条），比降级更彻底。`%` 字典映射（`"%(m)s" % {"m": "backend.integration.x"}`）、`.format()` 关键字实参（`"{name}".format(name="backend.integration.x")`）、转换（`"{0!s}".format(...)` / `f"{base!s}"`）与格式规约（`"{:>10}".format(...)` / `f"{base:>10}"`，含嵌套规约 `f"{base:{w}}"`)同款：右值不是已折叠形态，登记分支一律清除。
- 折叠仍是单点改动：常量登记的唯一入口是 `_bind_assignment`，常量解析的唯一入口是 `_resolve_const_key`——两者共用 `_fold_const_str`，一处扩展覆盖全部常量使用点（首参、下标键、成员名、绑定键），不用逐个调用点打补丁；内联在调用点的扩展形态表达式同样经 `_resolve_const_key` 折叠。
- 扩展形态的求值是纯字符串运算：`%` / `.format()` / f-string 规约按 Python 真实语义求值（直接调 `template % mapping` / `template.format(*values, **kwargs)` / `format(value, spec)`，全部输入都是已折叠的常量字符串），不执行被测代码；属性占位（`"{0.__class__}".format("x")`）同样只产出字符串（`"<class 'str'>"`），不触及被测对象。求值失败一律返回 None，不抛异常。

本轮先探针、再定方案，探针结论直接定了门禁的口径（hidden_files/probe_adr511_layering_const_fold_extended.py，旧口径结果见 hidden_files/probe_adr511_layering_const_fold_extended_old.out，新口径结果见 hidden_files/probe_adr511_layering_const_fold_extended_new.out）：

- **扩展形态经常量 21 处**（合成树，旧门禁）：重复绑定 / 重复拼接内联 / 反射重复 / 成员名经重复 / 下标键经重复 / `%` 字典映射绑定 / 内联 / 名字实参 / 成员名经字典映射 / `.format()` 关键字实参绑定 / 内联 / 位置+关键字混合 / 转换 `!s` / 格式规约不改值 / f-string 格式规约 / 转换 `!s` / 嵌套规约 / 快照（`j = k * 1 + ".x"` 后 `k` 重绑）/ `__import__` 经关键字实参 / 绑定键经关键字实参 / 名字链经重复，旧门禁 19 处为站点 1 条、2 处（下标键经重复 P5、绑定键经关键字实参 P22）为 0 条，新门禁逐一报且仅报 1 条边违规（`presentation -> integration（动态导入 …）`，不计站点）。
- **新形态后非危险名 10 处**：转换 `!r` 带引号（`"{0!r}".format(...)` / `f"{base!r}"`）/ 重复后第三方 / `%` 字典映射后第三方 / `.format()` 关键字实参后第三方 / f-string 规约补空格后非模块名 / `.format()` `!r` 后第三方 / 零重复与负重复折叠为空串（`import_module("")` 是字面量调用）/ 反射重复后第三方，旧门禁均为站点 1 条、新门禁均为 0 条——折叠值不是模块名 / 成员名时本来就不报，折叠后不再占登记位（与字面量同款）。其中 `!a` 经探针核实与 `!r` 同款带引号（`ascii()` 是 repr 式求值，`f"{base!a}"` 折叠为 `"'backend.integration.x'"`），故 `!a` 同样干净。
- **不在口径内 7 处新旧一致**：超限重复（`"a" * 100000`，结果超 4096 字符）/ `%` 字典缺键 / `%` 字典非字符串键 / `.format()` 关键字实参非常量 / `.format()` `**` 解包 / f-string 非法规约（`f"{base:>x}"`）/ `.format()` 非法规约（`"{:>x}"`），旧新均为站点 1 条——折叠失败即不可见，不抛异常。
- **真实树新形态 0 处**：新门禁在真实树上 exit 0——扩展形态常量形不引入误报（真实树无此类动态导入调用点），登记表不用动；非字面量站点集合与白名单键精确相等。

## 决定

1. **整数字面量求值 `_fold_const_int(node)`**（唯一新增求值辅助）：`int` 常量直接取值，一元 `+` / `-` 递归求值；`bool` 不当整数（`True` 是 `int` 子类，但 `"..." * True` 不在口径内）；名字不产出整数（常量表只记字符串）。非整数字面量时返回 None。
2. **折叠长度上限 `_MAX_FOLDED_STR_LEN = 4096`**：模块名 / 成员名 / 键都是短字符串，单次折叠结果超过上限即不可折叠——既防 `"a" * 100000` 式超大分配，也防 `%` / `.format()` / f-string 里 `{:>100000}` 式宽度规约撑出的超大串。宽度类数字段超过上限时直接判不可折叠，不求值（`_format_width_too_large` 扫数字段；精度段同款数字段一并拒掉，宁可保守回落为站点）。
3. **字符串重复（`BinOp(Mult)`）**：一边折叠为字符串、一边是整数字面量时按 Python 语义求值（含反射形 `2 * "ab"` 与一元 `+` / `-` 次数；`""` 乘任何次与零 / 负次数折叠为空串 `""`；结果超上限即不可折叠）。其余形态（次数是名字 / 调用结果 / `bool` / 非整数）不折叠。
4. **`%` 字典映射**：右值是字典字面量、全部键与值都可折叠为字符串时按 `template % mapping` 求值（键与值都可是名字；`{**other}` 解包不在口径内；缺键 / 非字符串键 / 求值报错时返回 None）。元组实参与单实参分支一字不动；模板先过宽度上限检查。
5. **`.format()` 关键字实参与转换 / 格式规约**：位置实参与关键字实参都可折叠时按 `template.format(*values, **kwargs)` 真实语义求值——关键字实参（`keyword.arg is None` 的 `**` 解包不在口径内）、转换 `!s` / `!r` / `!a`、格式规约（含嵌套占位）、属性 / 下标占位（`"{0.__class__}"`）同款；求值报错（`IndexError` / `KeyError` / `ValueError` / `TypeError` / `AttributeError`）时返回 None。ADR-509 的 `string.Formatter().parse` 预检随之删除（真实求值 + try/except 已覆盖全部非法形），`import string` 同步删除。
6. **f-string 转换 / 格式规约**：`FormattedValue` 的转换与格式规约同款折叠——规约是 `JoinedStr` 时递归折叠（嵌套规约 `f"{base:{w}}"` 同款，`w` 须可折叠）；转换 `!s` → `str()`、`!r` → `repr()`、`!a` → `ascii()` 后再 `format(converted, spec)`；规约含超限宽度数字段或求值报错时返回 None。无转换无规约时行为与 ADR-509 一字不动。
7. **快照语义不变**：折叠只取折叠时刻源名的当前值——源名后续重绑为别的字符串 / 非字符串 / `del` 时，已折叠的值不受影响（`j = k * 1 + ".x"` 后 `k = "os"`，`import_module(j)` 仍报禁层边）；多级链逐级折叠（`k = "backend.integration.x" * 1` 后 `j = k` 按折叠值抄录）；先用后定不传播（全文件单趟近似——与成员名 / 下标键 / 首参的常量判定同一近似口径，见 ADR-504 已知局限）。
8. **不新增违规种类**：折叠后的调用沿用既有三分法；唯一变化是扩展形态名字由“不可见”变为“可见”后的判定精化——禁层边由站点 1 条（下标键 / 绑定键经新形态由 0 条）变为边 1 条、非危险名由站点 1 条变为 0 条、不可折叠形仍为站点 1 条。登记表键格式一字不动。
9. **登记制不变**：今天全仓仍只有沙箱 runner 的两处非字面量站点，登记表一字不动。
10. **CI 不用改**：`layering` job 已同步跑 `scripts/check_layering.py`（ADR-492/499），口径扩展不新增步骤；CLI 文案 ADR-509 → ADR-511（6 个断言文件同步）。
11. **运行时门禁不动**：扩展形态调用不走 `find_spec` 之外的路径——静态门禁是分层面的判定防线，运行时门禁（`find_spec` 守卫 finder）照常在目标首次导入时拦截，与静态折叠无关（子进程测试锁死：重复形禁层导入 exit 3）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_MAX_FOLDED_STR_LEN`（4096）+ `_fold_const_int`（整数字面量求值）+ `_format_width_too_large`（宽度数字段上限检查）+ `_fold_const_str` 扩展四形态（`*` 重复 / `%` 字典映射 / `.format()` 关键字实参 + 转换 / 格式规约 / f-string 转换 / 格式规约含嵌套）+ 删 `string.Formatter().parse` 预检与 `import string` + 模块 / `_resolve_const_key` / 收集器 / `check_tree` / CLI 文档字符串与文案 ADR-509 → ADR-511 |
| `tests/test_adr511_layering_const_fold_extended.py`（新） | 46 则：重复×12、`%` 字典映射×9、`.format()` 关键字实参 / 转换 / 规约×11、f-string 转换 / 规约 / 嵌套×7、快照 / `__import__` / 绑定键 / 名字链×4、真实树 / 登记表×1、运行时门禁×1、脚本入口×1 |
| `tests/test_adr509_layering_const_fold.py` | 四则原“不在口径内”测试翻转为边违规断言（重复 / `%` 字典映射 / `.format()` 关键字实参 / f-string 格式规约）+ 模块文档字符串同步 + CLI 文案 ADR-509 → ADR-511 |
| `tests/test_adr503_layering_cross_base_alias.py` / `test_adr504_layering_const_strings.py` / `test_adr505_layering_nested_getattr.py` / `test_adr506_layering_import_first_arg_const.py` / `test_adr507_layering_const_name_chain.py` | 脚本入口断言的 CLI 文案 ADR-509 → ADR-511（各 1 处） |
| `docs/decisions/511-layering-const-fold-extended.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 511 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：折叠形态段落同步（扩展形态 + 4096 上限） |
| `AGENTS.md` §8 | 折叠陷阱条目同步（扩展形态自 ADR-511 起折叠传播 + 长度上限） |

## 验证

- 目标测试：`tests/test_adr511_layering_const_fold_extended.py` **46 passed**（其中本轮新增 46 则）+ `tests/test_adr509_layering_const_fold.py` 34 passed；分层 + 执行面门禁套件合跑 **620 passed**（`tests/test_adr49*.py tests/test_adr50*.py tests/test_adr51*.py`）。
- 静态契约在改前 HEAD 上必红：`git stash push scripts/check_layering.py tests/test_adr503_layering_cross_base_alias.py tests/test_adr504_layering_const_strings.py tests/test_adr505_layering_nested_getattr.py tests/test_adr506_layering_import_first_arg_const.py tests/test_adr507_layering_const_name_chain.py tests/test_adr509_layering_const_fold.py` 后，新测试文件 33 则失败（13 则通过——全部是不在口径内 / 真实树 / 登记表 / 运行时门禁断言，旧门禁对新形态按旧口径判定），恢复后 46 则全过。另：`!a` 断言初版误写为边违规，实测 `ascii()` 是 repr 式求值（带引号）故为干净，已按实测修正为零违规断言。
- 探针（hidden_files/probe_adr511_layering_const_fold_extended.py，旧口径结果见 hidden_files/probe_adr511_layering_const_fold_extended_old.out，新口径结果见 hidden_files/probe_adr511_layering_const_fold_extended_new.out）：P1–P13/P15–P17/P19–P23 旧为站点 1 条（P5/P22 旧为 0 条）、新为边 1 条，P14/P18/P24–P28/P36–P38 旧为站点 1 条、新为 0 条，P29–P35 旧新均为站点 1 条；真实树 0 违规（登记表不用动）；登记表键精确相等。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0（“分层规则通过（ADR-491/511）”）；`python3 scripts/check_dynamic_exec.py` 同样 exit 0（执行面门禁未动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（511 行，0 行差异；编号 001–511 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr511.txt`）：**7308 passed / 0 failed**（上轮 7262/0，+46 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 折叠只认扩展后的形态：超限重复（结果超 4096 字符）、`%` 字典缺键 / 非字符串键 / `**` 解包、`.format()` 关键字实参非常量 / `**` 解包 / 非法规约、f-string 非法规约、重复次数非整数字面量（名字 / 调用结果 / `bool`）不在口径内；折叠失败即不可见，不抛异常——分层门禁按非字面量站点收口，靠 code review 补位。
- 零 / 负重复折叠为空串：`import_module("")` 是字面量调用，不报边也不报站点（空串不是层路径）；运行时 `import_module("")` 本身会报 `ValueError`，门禁不管运行时语义。
- 先用后定不传播：`j = k * 1` 在 `k` 赋值之前时 `j` 不记常量（全文件单趟近似，见 ADR-504）；函数参数同名遮蔽常量名时仍按常量判定——与门禁其余名字口径一致的全文件单趟近似（ADR-504 同款）。
- 快照语义是近似：源名重绑后折叠名字保留旧值——与运行时的真实值一致当且仅当重绑发生在调用之后；门禁不做控制流分析，调用点在重绑之前的折叠使用同样按折叠值判定（与 ADR-504/507/509 的重绑语义同一近似口径）。
- 名字链只认单名右值：属性 / 下标右值（`j = d["k"]` / `j = obj.k`）不传播（ADR-508 同款）；嵌套属性基（`self.obj.im`）、经其他模块属性取得的动态导入函数（`mod.holder.import_module`）、三重嵌套目标形不在口径内；动态导入调用不走 `find_spec` 之外的路径，没有运行时兜底之外的静态防线。
- 门禁只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的动态导入不在门禁内，仍靠 `ui_probe` 静态规则。
- `eval` / `exec` / `compile` 仍归执行面门禁（`check_dynamic_exec.py`），`__import__` / `import_module` 仍归分层门禁（`check_layering.py`），两表登记键各自独立；执行面同款扩展形态（重复 / `%` 字典映射 / `.format()` 关键字实参 / 转换与格式规约）仍不传播，待 ADR-512。
