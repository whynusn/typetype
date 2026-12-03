# ADR-526: 动态执行面门禁剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/check_dynamic_exec.py` 剩余分支盲区目标测试收口（`tests/test_adr526_dynamic_exec_coverage_gaps.py` 新增 55 则）+ 一处死分支删除 + 文档同步；门禁口径一字未动，QML 一字未动
> 前置：ADR-499/500/501/502/508/510/512/513/515/518（执行面门禁链）；ADR-519（脚本目标测试收口的模式：importlib 按路径导入脚本模块 + 目标测试 + 变异探针 + 端到端/子进程接线锁定）；ADR-525（上一轮同款收口，其已知局限第三条点名本脚本为后续候选）。

## 背景

- 覆盖率实测缺口：9 个门禁测试文件合跑 359 则后，`coverage --branch` 显示 `scripts/check_dynamic_exec.py` 为 91%，缺 52 行、37 处分支未走完。门禁链 ADR-478→518 已把判定口径闭合，但脚本入口形态的分支覆盖从未单独立项：折叠器（`_fold_const_str` / `_fold_const_int` / `_format_width_too_large`）的失败回落分支、解析器（`_resolve_getattr_module` / `_resolve_value` / `_is_getattr_expr` / `_resolve_getattr_call`）的不可见路径、绑定清除（`_bind_name` / `_clear_name` / `_bind_attribute_target` / `_bind_subscript_target`）的重绑清除分支、`del` / `for` 清除目标的各形态、`visit_ImportFrom` / `async for` / `async with` / 推导式星号目标 / `async def` 参数遮蔽、`check_file` / `check_tree` / `main()` 的文件与入口分支。若有人把其中一处守卫改错（如重绑不清、折叠失败改返值），行为会静默变化。
- 死分支：`_call_kind` 属性分支的第二重 `if _is_builtins_name(func.value, …)` 检查恒不可达——`_is_builtins_name` 与 `_resolve_module` 对名字节点的判定条件完全相同（都在 `builtins_names` 表内），凡能通过第二重检查的名字节点必已在第一重 `_resolve_module(…) == "builtins"` 分支返回；两函数皆纯函数、无副作用、返回值相同（`f"builtins.{func.attr}"`）。留着它只会让覆盖率永远缺一行，且误导后人以为存在第二条判定路径。

## 决定

1. **新测试 `tests/test_adr526_dynamic_exec_coverage_gaps.py` +55 则**，分七组（探针 `hidden_files/probe_adr526_dynamic_exec_gaps.py` 实测 41 组触发形态逐一核对，预期违规数全部一次写对，含 2 组初版预期写错后以实测为准修正）：
   - 折叠器剩余盲区 ×12：重复次数一元操作数非整数（430）、`%` 模板中段数字超限（449）、`%` 模板不可见（496）、`%` 元组实参有不可见（501）、`%` 单实参不可见（522）、`%` 求值报 TypeError（525–526）、`.format()` 模板不可见（534）、`.format()` 关键字实参不可见（562）、f-string 段不可见（574）、f-string 规约不可见（580）、f-string 非法转换码白盒（581，语法器产不出该值）、f-string 非法段白盒（587，语法器产不出该形态）——另有 1 则白盒折叠直调总测，10 个失败形态逐一断言 `_fold_const_str` 返回 None，正对照断言可折叠表达式仍出值。
   - 解析器路径盲区 ×11：一参 getattr 作模块（373）、getattr 目标调用形作模块（382）、目标属性路径中间下标（389）、属性路径中间下标（613）、`builtins.getattr` 属性绑定（621）、下标基列表字面量（632）、getattr 属性路径中间下标（696）、getattr 经模块别名取模块后再调（750）、getattr 基非 builtins（753）、getattr 目标拼接式（760）、getattr 成员非危险名（765）。
   - 绑定清除盲区 ×5：builtins 别名重绑清除（896）、getattr 别名重绑清除（900）、`_clear_name("getattr")` 跳过裸名丢弃（937，`import os as getattr` 后裸名仍报 1 条）、属性绑定基下标属性链（959）、下标绑定基下标属性链（983）。
   - 清除目标盲区 ×7：`del` 属性基下标形（1020）、`del` 属性基路径不可见（1022）、`del` 下标基调用形（1026）、`del` 下标基路径不可见（1029）、`del` 清下标绑定（1032）、`for` 星号目标清除（1038–1039，`del` 不接受星号目标，见探针）、非常规清除目标白盒（1045，真实源码产不出）。
   - 导入 / 异步 / 推导式盲区 ×8：`from builtins import getattr`（1063–1064）、`from builtins import open` 两分支皆否（1070）、`from os import eval` 遮蔽（1069）、`from os import getattr` 裸名保留（1069）、`async for`（1115）、`async with`（1124）、推导式星号目标遮蔽（1186–1188）、推导式下标目标不遮蔽（1195）、`async def` 参数遮蔽（1226）。
   - 调用判定 / 文件 / 入口 ×8：`builtins.eval` 直接调用（1296，第一重分支；第二重分支见下死分支删除）、下标调用基路径不可见（1314）、语法错误与目录形 `.py` 的 `check_file`（1382–1383）、`__pycache__` 跳过（1402）、`main()` 干净树返回 0 / 脏树返回 1（1408–1421）、子进程 `--help` 退出 0（`__main__` 接线行为锁定）、非常规赋值目标白盒（1012，真实源码产不出）。
   - 真实树回归 ×2：真实树仍零违规、登记表恰好是 runner 的两处调用。
   - 全部 0 违规组锁定“不可见即不报、重绑即清除”，1 违规组锁定“收口后仍报且仅报 1 条”；口径不变——旧 HEAD 对照：55 则在改前 guard 上全过（`git stash` 验证），本轮只锁既有行为。
2. **生产代码删 1 处死分支（−3 行）**：`_call_kind` 属性分支删第二重 `_is_builtins_name` 检查（见上证明），并在第一重分支旁留注（ADR-526）与模块文档段落。`builtins.eval` 等仍由第一重分支返回（`test_builtins_eval_direct_call` 锁定）。CLI 文案（ADR-518）与口径描述一字未动——口径未变，不改文案、不动既有 10 处 CLI 断言。
3. **其余生产代码一字不动**：折叠器、解析器、绑定收集、清除目标、导入/异步/推导式访客、文件扫描、`main()` 均未改；只加测试锁定与一处死分支删除。ARCHITECTURE.md 未动——执行面门禁节的事实（判定口径、登记制、两处 runner 调用）无变化。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr526_dynamic_exec_coverage_gaps.py`（新） | 55 则：折叠器×12、解析器×11、绑定清除×5、清除目标×7、导入/异步/推导式×8、调用判定/文件/入口×8、真实树回归×2（含 4 则白盒直调：折叠失败总测、非法转换码、非法 f-string 段、非常规赋值/清除目标） |
| `scripts/check_dynamic_exec.py` | −3 行：删 `_call_kind` 死分支；+4 行注释（死分支删除注）；+8 行模块文档段落（ADR-526 收口说明） |
| `docs/decisions/526-dynamic-exec-coverage-gaps-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 526 行） |

## 验证

- 目标测试：`tests/test_adr526_dynamic_exec_coverage_gaps.py` **55 passed**（首轮 47 则一次写对；覆盖率复核新现 6 处后补 7 则、修 2 处误并测试后 54 则；再补白盒折叠总测 1 则后 55 则）。
- 覆盖率：9 个门禁测试文件 + 本文件共 414 则跑完后，`scripts/check_dynamic_exec.py` 分支覆盖率由 91% 升至 **99%**（678 行，仅剩 1432 行 `__main__` 接线——子进程冒烟已锁行为，不在 pytest 进程内故统计缺失，属预期，ADR-525 同款处理）。
- 旧 HEAD 对照：`git stash push scripts/check_dynamic_exec.py` 后 55 则全过、恢复后 55 则全过——口径不变，本轮只锁既有行为（死分支删除前后行为一致的直接证据）。
- 变异探针（`hidden_files/probe_adr526_mutations.py`，改后恢复、恢复后 git diff 仅剩本轮改动）：
  - 变异 M1：449 中段宽度守卫 `return True` 改 `return False`→1 则失败（白盒 449）。
  - 变异 M2：501 元组实参不可见守卫旁路→1 则失败（白盒 501）。
  - 变异 M3：525 `%` 求值异常改返 `"eval"`→2 则失败（白盒 525 + 行为用例）。
  - 变异 M4：896 builtins 别名重绑清除去掉→1 则失败。
  - 变异 M5：900 getattr 别名重绑清除去掉→1 则失败。
  - 变异 M6：1032 `del` 下标绑定清除去掉→1 则失败。
  - 变异 M7：1063 `from builtins import getattr` 分支失效→1 则失败。
  - 变异 M8：581 非法转换码守卫改返 `""`→1 则失败（白盒转换码）。
  - 变异 M9：1195 推导式下标目标谎称遮蔽→1 则失败。
  - 9 变异全 OK；探针初版 M8 旧文本写错（ruff format 后行文已变）已修正重跑。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过（format 初版报测试文件 1 处需重排，已格式化后复测通过）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（526 行）；编号 001–526 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr526.txt`）：**7906 passed / 0 failed**（上轮 7851/0，+55 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `__main__` 接线（1432 行）在 pytest 进程内统计缺失，属预期；子进程冒烟（`--help` 退出 0、干净树退出 0、脏树退出 1）已锁行为。
- 1012 / 1045 两处白盒直调分支（非常规赋值/清除目标）真实源码产不出——赋值 / for / with / 海象 / 解包 / `del` 目标只能是名字 / 属性 / 下标 / 元组 / 列表 / 星号；白盒锁定“非常规目标静默忽略”。
- 581 / 587 两处白盒直调分支（f-string 非法转换码 / 非法段）语法器产不出——转换码只可能是 -1/115/114/97，段只可能是字面量 / FormattedValue；白盒锁定防御性回落。
- `scripts/check_layering.py`（2217 行）等剩余脚本的目标测试收口——后续自洽收口点候选（ADR-525 已知局限第三条的剩余项；本轮只收口执行面脚本）。
- 无路由器时 API 镜像候选不启用（ADR-522 已知局限，待后续决策）。
