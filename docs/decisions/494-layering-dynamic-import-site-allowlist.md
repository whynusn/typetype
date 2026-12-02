# ADR-494: 非字面量动态导入站点白名单 + 裸包导入分歧契约 — 分层门禁最后一公里

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`scripts/check_layering.py` 站点白名单检查 + 新测试 `tests/test_adr494_layering_dynamic_sites.py`；生产代码与 QML 一字未动
> 前置：ADR-493（运行时分层门禁；遗留链 478→493 已收口）。本轮收口 ADR-493 的两处已知局限：非字面量动态导入的目标静态不可见、裸包导入是静态与运行时唯一分歧。

## 背景

ADR-493 封住了非字面量动态导入的运行时口子，但留了两个明确的尾巴：

- **非字面量动态导入的目标静态不可见，运行时也只在首次导入时可见**。
  `import_module(f"backend.{name}")`、变量拼接的模块名，AST 门禁拿不到
  目标；运行时门禁只在目标首次导入时触发 `find_spec`——目标已被缓存
  时，懒执行的动态边本次不重复判定。两边各看一半，合起来仍有一个
  盲区：非字面量动态导入 + 已缓存目标 + 懒执行。生产代码今天只有沙箱
  runner 的两处受限 `__import__`（变量名形态），盲区是“下一轮顺手写
  出来就静默退化”，不是既有违规。
- **裸包导入是静态与运行时唯一分歧**。`from ..config import
  RuntimeConfig`（名字由包 `__init__` 重导出）：静态门禁按语句点名的
  层包判定为违规边，运行时门禁因父包导入不判定而跳过。ADR-493 只在
  文档里写了这条分歧，没有测试把它锁死——规则或跳过逻辑任一侧悄悄
  改动，分歧就无声消失或扩大。

本轮先探针、再定方案，探针结论直接定了白名单的键：

- **全仓非字面量动态导入调用点恰好 2 处**（`/tmp` 探针，AST 枚举
  `src/backend` + `main.py`，口径：裸 `__import__` / 裸
  `import_module` / 任意属性形 `*.import_module` /
  `*.​__import__`，首参非字符串字面量）：都在
  `integration/ott_script_runner.py`——`_make_safe_import` 内层的
  `_safe_import`（`__import__(name, …)`）与 `_import_allowed_module`
  （`__import__(mod_name, …)`）。两处都只放行 `ALLOWED_MODULES`
  白名单的标准库 / 第三方模块（`json` / `re` / `httpx` /
  `Crypto` / `bs4` 等），不可能指向 backend 层；`ott_sdk/script_safety.py`
  里出现的 `__import__` / `import_module` 只是字符串常量与 AST 比较，
  不是调用点，不计入。
- **字面量动态导入调用点今天是 0 处**：生产代码无字面量动态导入，
  ADR-492 的字面量规则封的是“顺手写出来”的未来形态，与本轮互补。
- **裸包导入的静态判定已实测**：合成树 `presentation/bare.py` 写
  `from ..config import VALUE`，`check_tree` 报且仅报 1 条
  `presentation -> config（导入 config）`；同文件若放在子包
  （`presentation/adapters/bare.py`），`..config` 解析为
  `presentation.config`（同层，不违规——该模块实际不存在，属运行时
  `ModuleNotFoundError`，不是分层问题）。

## 决定

1. **站点白名单，不再追目标**：`scripts/check_layering.py` 新增
   `DYNAMIC_IMPORT_ALLOWLIST`（键：仓库根相对路径 + 包围函数限定名，
   含嵌套函数与类，点号连接；值：登记理由）。`src/backend` +
   `main.py` 里所有非字面量动态导入调用点必须逐个登记，未登记即
   违规。改名 / 移位会使键失效而报违规（有意为之：宁可误报，不可让
   受限入口悄悄换地方）。字面量调用点不计入本站点检查（目标可见，
   走边规则判定）；`importlib.metadata.version(...)` 等非导入调用
   不在口径内。
2. **检查进同一条门禁**：新函数 `check_dynamic_import_sites` /
   `list_dynamic_import_sites`（`_DynamicImportSiteVisitor` 带包围
   作用域栈的 AST 访问器）由 `check_tree` 一并调用——CI 的
   `layering` job 不用改（仍只跑本脚本），ADR-492 的真实树全量断言
   自动覆盖站点白名单；CLI 退出码契约不变（0 = 通过，1 = 有违规），
   输出文案后缀由 ADR-491 改为 ADR-491/494。
3. **白名单今天只有两条**（见上“背景”探针）：
   - `src/backend/integration/ott_script_runner.py` +
     `_make_safe_import._safe_import`：沙箱受限 `__import__`，仅放行
     `ALLOWED_MODULES` 白名单模块，用户脚本执行入口。
   - 同文件 + `_import_allowed_module`：白名单模块预热，只导入
     `ALLOWED_MODULES` 成员。
4. **裸包导入分歧契约**：不改任一侧的行为，只把分歧锁死为测试——
   同一条边（`presentation/bare.py` 的 `from ..config import VALUE`），
   静态 `check_tree` 必报 1 条 `presentation -> config`；运行时
   `check_import` 纯规则口径同样判违规；守卫 finder 的 `_is_package`
   认出目标是包、跳过判定；子进程实测装门禁后该导入照常成功。任一侧
   改动，分歧测试先红。
5. **测试口径**：新测试 13 则——站点检查×7（变量名 `import_module` /
   变量名 `__import__` / 属性形 `builtins.__import__` / 白名单两处放行 /
   同文件换函数必报 / 字面量不计入站点且违规字面量只由边规则报一条 /
   `metadata.version` 不计入）、真实树×2（非字面量站点集合与白名单键
   精确相等、真实树零未登记站点）、分歧契约×3（静态必报 / 规则判违规
   但包跳过 / 子进程照常导入）、脚本入口×1（真实树 exit 0、脏树 exit 1
   且点名站点）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/check_layering.py` | 新增 `DYNAMIC_IMPORT_ALLOWLIST` + `_is_dynamic_import_call` + `_DynamicImportSiteVisitor` + `list_dynamic_import_sites` + `check_dynamic_import_sites`；`check_tree` 一并调用；CLI 文案后缀 ADR-491/494；模块 docstring 补站点白名单与裸包分歧规则 |
| `tests/test_adr494_layering_dynamic_sites.py`（新） | 13 则：站点×7、真实树×2、分歧契约×3、脚本入口×1 |
| `docs/decisions/494-layering-dynamic-import-site-allowlist.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 494 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补站点白名单段落（机制、口径、裸包分歧） |
| `AGENTS.md` §8 | 新增陷阱：非字面量动态导入必须登记白名单 |

## 验证

- 目标测试：`tests/test_adr494_layering_dynamic_sites.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr492_layering_gate_ci.py` +
  `tests/test_adr493_layering_runtime_guard.py` **54 passed**
  （其中本轮新增 13 则）。
- 静态契约在改前 HEAD 上必红：`git stash push
  scripts/check_layering.py` 后，新测试文件收集即失败
  （`AttributeError: module 'check_layering' has no attribute
  'check_dynamic_import_sites'`）；恢复后 13 则全过。
- 探针（/tmp，已删）：真实树非字面量站点恰好 2 处，与白名单键精确
  相等；字面量动态导入调用点 0 处；裸包导入合成树静态报且仅报 1 条。
- 门禁脚本：`python3 scripts/check_layering.py` 在真实树上 exit 0
  （“分层规则通过（ADR-491/494）”）；`python3
  scripts/layering_runtime_guard.py` 同样 exit 0（未改动）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（494 行，0 行差异；编号 001–494 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr494.txt`）：**6750 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6737/0，+13 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- 站点白名单是“调用点可见”，不是“目标可见”：登记的站点仍可能在
  运行时动态拼出 backend 模块名——但两处登记站点都只放行
  `ALLOWED_MODULES` 白名单（无 backend 模块名可通过），且运行时门禁
  在目标首次导入时仍会拦截违规边；两层合起来才算封口，单层不是。
- 限定名键不含行号：同一函数内新增第二个非字面量调用点不改变键、
  不触发白名单失效——但该调用点仍在已登记的函数内，属同一受限入口
  的实现细节；若函数职责扩大，应拆函数并重新登记。
- 别名动态导入（`from importlib import import_module as im; im(name)`）
  不在调用形态口径内：ADR-492 的字面量规则同款口径，见该 ADR；新
  形态出现时先扩口径再登记。
- `eval` / `exec` 拼导入字符串不在本门禁口径内：那是代码执行面，由
  ott-script 安全检查（`ott_sdk/script_safety.py`）负责，不属分层门禁。
- 门禁仍只扫 `src/backend` 生产代码 + 仓根 `main.py`：`tests/` 与
  `tools/` 不在门禁内（ADR-491 同款口径）；QML 侧的层间引用不在门禁
  内，仍靠 `ui_probe` 静态规则（ADR-492/493 同款局限）。
- 遗留链收口：478→…→493→494；至此分层门禁的静态、字面量动态、
  运行时、站点白名单四层全部就位，裸包导入分歧以契约测试锁死。
