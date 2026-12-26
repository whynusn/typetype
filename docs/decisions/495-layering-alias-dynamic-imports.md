# ADR-495: 别名动态导入口径扩展 + 动态导入三分法 — 分层门禁别名盲区收口

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 别名还原（`_collect_dynamic_import_aliases` / `_resolve_dynamic_call`）+ 未解析属性形按站点收口 + 新测试 `tests/test_adr495_layering_alias_imports.py`；运行时门禁与生产代码、QML 一字未动
> 前置：ADR-494（非字面量动态导入站点白名单；遗留链 478→494 已收口）。本轮收口 ADR-492/494 的同一条已知局限：别名动态导入（`from importlib import import_module as im; im(name)`）不在调用形态口径内。

## 背景

ADR-492 的字面量规则与 ADR-494 的站点检查都只认动态导入的原名形态：

- 字面量边规则（`_dynamic_import_literal`）只认 `importlib.import_module("...")` / 裸 `import_module("...")` / 裸 `__import__("...")`；
- 站点检查（`_is_dynamic_import_call`）只认裸名与任意属性形 `*.import_module` / `*.​__import__`。

别名写法同时躲过两边：`from importlib import import_module as im` 之后，`im("backend.integration.x")` 既不是裸 `import_module`（边规则不认），也不是属性形（站点检查不认）；`import importlib as il` 之后，`il.import_module("...")` 是属性形、站点检查只在非字面量时才报——字面量被当作“目标可见、走边规则”而豁免，但边规则要求 `func.value.id == "importlib"`，别名同样不认。`import builtins as b` / `from builtins import __import__ as bi` 同理。

本轮先探针、再定方案，探针结论直接定了口径扩展的范围（/tmp 探针，已删）：

- **别名盲区实测 5 处全漏**（合成树，`check_tree`）：`im("backend.integration.x")` / `il.import_module("...")` / `b.__import__("...")` / `bi("...")` 四种别名字面量禁层边与 `im(name)` 别名非字面量站点，改前门禁全部 0 违规；对照组裸 `importlib.import_module("...")` 正常报 1 条边违规。别名写法是静态门禁的盲区，不是既有违规（真实树探针：全仓无别名动态导入调用点，属性形动态导入调用点 0 处，裸调用点只有白名单内的两处）。
- **未解析属性形是同款盲区**：`loader.import_module("backend.integration.x")`（`loader` 不是 importlib / builtins 及其别名）字面量被站点检查豁免、边规则不认，改前同样 0 违规。
- **运行时门禁不受别名影响**：子进程探针（装守卫 finder 后导入含 `im("synth.integration.secret")` 的模块）exit 3、`BLOCKED: presentation -> integration`——任何形态的动态导入在目标首次导入时都走 `find_spec`，别名只改变调用的拼写、不改变导入路径。运行时门禁本轮一字未动。

## 决定

1. **别名还原，不再只认原名**：新增 `_collect_dynamic_import_aliases(tree)`（全文件 `ast.walk` 收集 `importlib` / `builtins` 的导入绑定：模块别名记一元组，如 `il -> ("importlib",)`；成员别名记二元组，如 `im -> ("importlib", "import_module")`、`bi -> ("builtins", "__import__")`；无 `as` 的导入也登记，名字即模块/成员本身；同名后绑覆盖先绑）与 `_resolve_dynamic_call(node, aliases)`（调用节点 → `"import_module"` / `"__import__"` 或 None：裸调用、原名调用、别名还原后的调用）。
2. **动态导入三分法**（判定口径，写进脚本顶部注释）：可判定字面量（调用可解析为动态导入且首参是字符串字面量）→ 边规则判定（与静态导入同一条规则）；其余一切动态导入形态（非字面量、别名非字面量、未解析的属性形——字面量也不豁免，边规则判不了目标）→ 站点白名单（必须登记，未登记即违规）；与两者无关的调用（`importlib.metadata.version(...)` 等）→ 不管。站点检查“字面量豁免”的前提从“首参是字面量”收紧为“可判定字面量”。
3. **两处调用点同步改口径**：`check_file` 按文件收集别名后传给 `_dynamic_import_literal`；`_DynamicImportSiteVisitor` 构造时接别名，`visit_Call` 以 `_is_dynamic_import_call(node, aliases)`（解析成功或任意属性形）收调用点、以“可解析 + 首参字面量”算豁免。`check_tree` 与 CLI 退出码契约不变；CLI 文案后缀由 ADR-491/494 改为 ADR-491/495。
4. **运行时门禁不动**：别名不改变 `find_spec` 路径，子进程测试锁死 `im(...)` / `b.__import__(...)` 禁层边照常被拦截（exit 3）；`layering_runtime_guard.py` 一字未改。
5. **测试口径**：新测试 17 则——边规则×9（别名字面量禁层×4、允许层×1、第三方×1、相对字面量×1、无 `as` 回归×1、`metadata.version` 不管×1）、站点×3（别名非字面量×2、未解析属性形字面量按站点×1）、真实树×2（零违规、非字面量站点集合与白名单键精确相等）、运行时子进程×2（`im` / `b.__import__` 各 1）、脚本入口×1（真实树 exit 0、别名字面量脏树 exit 1 且点名动态导入）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `_collect_dynamic_import_aliases` + `_resolve_dynamic_call`；`_dynamic_import_literal` / `_is_dynamic_import_call` 接别名参数；`_DynamicImportSiteVisitor` 构造接别名、“可判定字面量”才豁免站点；`check_file` / `list_dynamic_import_sites` 按文件收集别名；CLI 文案后缀 ADR-491/494 → ADR-491/495；模块 docstring 补别名段落与三分法 |
| `tests/test_adr495_layering_alias_imports.py`（新） | 17 则：边规则×9、站点×3、真实树×2、运行时子进程×2、脚本入口×1 |
| `docs/decisions/495-layering-alias-dynamic-imports.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 495 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补别名还原与三分法段落 |
| `AGENTS.md` §8 | 新增陷阱：别名动态导入须按别名还原判定，未解析属性形字面量也不豁免 |

## 验证

- 目标测试：`tests/test_adr495_layering_alias_imports.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr492_layering_gate_ci.py` +
  `tests/test_adr493_layering_runtime_guard.py` +
  `tests/test_adr494_layering_dynamic_sites.py` **71 passed**
  （其中本轮新增 17 则）。
- 静态契约在改前 HEAD 上必红：`git stash push
  scripts/check_layering.py` 后，新测试文件 8 则行为测试失败
  （4 则别名字面量边规则 + 1 则相对字面量 + 1 则别名非字面量站点
  + 1 则未解析属性形站点 + 1 则脚本入口），其余 9 则为“干净”断言
  与运行时门禁测试（运行时门禁本轮未改，通过是预期的）；恢复后
  17 则全过。
- 探针（/tmp，已删）：改前 5 种别名/未解析形态全部 0 违规，改后
  逐一报且仅报 1 条；真实树属性形动态导入调用点 0 处、裸调用点
  仅白名单内 2 处；运行时子进程别名禁层边 exit 3 被拦截。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491/495）”）；`python3
  scripts/layering_runtime_guard.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（495 行，0 行差异；编号 001–495 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr495.txt`）：**6767 passed / 0 failed**（仓内 `.venv` pytest 9.0.3，371.69s；上轮 6750/0，+17 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 局部同名变量遮蔽别名时仍按别名判定：`def f(im): return im("...")`（`im` 是参数、不是导入别名）会被当作动态导入——与门禁其余名字口径一致（裸 `import_module` 同样不区分局部定义）；生产代码无此写法，误报时改名即可。函数内局部 `import ... as` 同样被收集（`ast.walk` 全文件），属同一口径。
- 赋值别名（`im = importlib.import_module`）与 `getattr(importlib, "import_module")(...)` 不在口径内：前者需赋值追踪、后者需数据流分析，出现时先扩口径再登记；今天全仓 0 处。
- `__builtins__.__import__(...)` 是未解析的属性形：字面量也不豁免，按站点收口（宁可多报，不可静默漏过）。
- `eval` / `exec` 拼导入字符串不在本门禁口径内：那是代码执行面，由 ott-script 安全检查（`ott_sdk/script_safety.py`）负责，不属分层门禁（ADR-494 同款局限）。
- 门禁仍只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与 `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁内，仍靠 `ui_probe` 静态规则（ADR-492/493 同款局限）。
- 遗留链收口：478→479→480→481→482→483→484→485→486→487→488→489→490→491→492→493→494→495；至此分层门禁的静态、字面量动态、运行时、站点白名单、别名还原五层全部就位，动态导入判定三分法以测试锁死。
