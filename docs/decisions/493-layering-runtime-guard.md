# ADR-493: 运行时分层门禁（meta_path 守卫 finder）— 封死非字面量动态导入的盲区

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：新脚本 `scripts/layering_runtime_guard.py` + `scripts/check_layering.py` 边判定抽取 + `tests/conftest.py` 会话级安装 + 新测试 `tests/test_adr493_layering_runtime_guard.py`；生产代码与 QML 一字未动
> 前置：ADR-492（静态门禁 + 动态导入字面量规则 + CI `layering` job；遗留链 478→492 已收口）。本轮收口 ADR-492 的已知局限：字面量之外的动态模块名 AST 门禁无法静态解析。

## 背景

ADR-492 封住了“顺手写字面量动态导入”这一最常见的绕过形态，但留了一个
明确的口子：

- **非字面量动态导入静态不可见**。`import_module(f"backend.{name}")`、
  变量拼接的模块名，AST 扫描拿不到目标模块，规则无法判定。生产代码
  今天是零动态导入（仅沙箱 runner 的受限 `__import__(name, …)` 变量名
  形态），所以这是“封口”而非“修复”——但没有运行时防线在，下一轮
  顺手写出来就是静默退化，且静态门禁永远发现不了。

本轮先探针、再定方案，探针结论直接改写了方案：

- **初版方案（`sys.addaudithook("import", …)`）已被实测推翻**。
  CPython 3.12.3 上：`import` 语句与内置 `__import__` 触发 `"import"`
  审计事件，但 `importlib.import_module(...)` 不触发——审计事件由
  `__import__` 的 C 入口 raise，`import_module` 直接走 Python 层
  `_gcd_import`，绕过了它（同一进程内三种形态对照探针：语句与
  `__import__` 各触发 3 条事件，`import_module` 0 条，模块照常导入）。
  而 `import_module` 正是 ADR-492 局限里最常见的动态导入形态；
  audit hook 只能覆盖静态门禁已经覆盖的形态，补不上缺口。
  探针还确认了三点可复用的机制：审计事件报绝对模块名（相对导入已
  解析）、沿调用栈跳过 importlib 帧可定位调用方、hook 内抛异常可
  中止导入——但这些只对 `__import__` 形态有效。
- **改走 `sys.meta_path` 守卫 finder**。`find_spec` 是三种形态共同的
  必经点：`import` 语句 / `__import__` / `import_module` 在目标模块
  首次导入时都会走它（对照探针：变量名 `import_module` 在 audit hook
  下放行、在 finder 下拦截，调用方帧定位正确）。finder 只判定、不接
  管加载（恒返回 None），正常导入继续走后面的标准 finder；且 finder
  可卸载（audit hook 没有移除接口），测试可清理、会话可重装。

## 决定

1. **新脚本 `scripts/layering_runtime_guard.py`**（只用标准库）：
   - `_GuardFinder`：挂在 `sys.meta_path` 首位；`find_spec` 只判定、
     恒返回 None；违规边抛 `LayeringViolationError`（`ImportError`
     子类）中止本次导入。判定本身不导入任何模块，不会递归触发自身；
     守卫自身故障时 fail-open（不拦本次导入，静态门禁仍是后盾），
     绝不因守卫代码的 bug 掀翻无关导入。
   - 父包导入不判定：`from ..config.runtime_config import X` 会先触发
     对 `src.backend.config`（层包本身）的 `find_spec`，但那只是导入
     机制的中间步骤——包执行的只是本层 `__init__`，其跨层依赖在
     `__init__` 自身导入时以包名作调用方另行判定；调用方真正的边在子
     模块上。`_is_package`（`PathFinder.find_spec` 直查文件系统，不走
     `sys.meta_path`）识别包目标并跳过；查不到（模块不存在）时不拦，
     让正常流程报 `ModuleNotFoundError`。唯一分歧是裸包导入
     （`from ..config import RuntimeConfig`，名字由包 `__init__`
     重导出）：静态门禁判违规，运行时跳过——生产代码无此写法
     （已 grep 核实），静态门禁仍是该形态的后盾。
   - `check_import(importer, target, root)`：纯函数，调用方模块名 +
     目标模块名 -> 违规信息或 None；判定走 `check_layering.py` 的
     `_edge_violation_names`，与静态门禁同一份规则。
   - 调用方定位：沿调用栈找第一帧非 importlib / 非 builtins /
     非本文件（守卫自身帧）的模块名；找不到返回 None、不拦截
     （宁可漏报，不可误拦）。
   - `install()` / `uninstall()` / `enable()` / `disable()` /
     `disabled()` / `enabled()`：安装幂等；开关供测试临时放行。
   - CLI：`python3 scripts/layering_runtime_guard.py` 在全新进程里
     装门禁、导入整棵 `src/backend` 树；exit 0 = 无违规，1 = 有运行
     时分层违规，2 = 有模块因非分层原因导入失败。模块按文件系统枚举
     （`rglob *.py`），不用 `pkgutil.walk_packages`——后者为递归会先
     导入各层包，包 `__init__` 链上的违规会被它静默吞掉并剪掉整棵子
     树，检查结果不可信（本轮实测：CLI 曾因此“通过”，而全量收集已报
     11 处父包边违规）。导入顺序按调用方层优先（presentation /
     workers / application 在 integration / ports 之前），让违规方向
     的边在目标被缓存前先被首次导入触发。
2. **判定函数只写一份**：`scripts/check_layering.py` 的边判定抽成
   `_edge_violation_names(src_layer, src_short, target, short, verb)`
   （纯模块名口径），静态扫描（`_edge_violation` 委托）与运行时门禁
   共用；行为一字未变（ADR-491 的 12 则与 ADR-492 的 9 则测试全过
   可证）；已无调用的 `_is_leaf` 随之删除。
3. **会话级安装**：`tests/conftest.py` 在收集前装一次
   （root 默认为 `"src.backend"`），之后整个全量都在门禁下跑；
   函数体内懒执行的动态导入在测试里首次执行即被拦截。测试文件以
   `layering_runtime_guard` 之名从 `sys.modules` 取同一对象，
   不另起一份状态。
4. **生产启动不装本门禁**：`main.py` 一字未动。门禁是开发期防线——
   生产代码里零动态导入，沙箱 runner 的受限 `__import__(name, …)`
   只放行白名单标准库模块、不触 backend 层；运行时守卫的全局性
   （改 `sys.meta_path`）风险不值得为零收益承担。见“已知局限”。
5. **测试口径**：新测试 20 则——判定纯函数×6（违规边、允许边、
   叶子/开放层、ott_sdk 零依赖、入口与组合根、非 backend 忽略）、
   子进程隔离×7（变量名 `import_module`、字面量 `import_module`、
   变量名 `__import__`、静态导入、合法动态导入放行、包下叶子动态
   导入放行、关开关后放行）、会话接线与 CLI×7（会话已安装 + 测试
   模块导入不受拦、finder 恒返回 None、包/模块区分、开关上下文恢复、
   安装/卸载往返、静态脚本 CLI、真树 CLI）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `scripts/layering_runtime_guard.py`（新） | `_GuardFinder` + `check_import` + 安装/开关 + CLI 全树导入检查 |
| `scripts/check_layering.py` | 边判定抽成 `_edge_violation_names`（静态/运行时共用）；`_edge_violation` 委托；删 `_is_leaf`；docstring 补运行时门禁口径 |
| `tests/conftest.py` | 收集前按文件位置加载守卫模块并 `install()`（与 test_adr491 加载 check_layering.py 同款） |
| `tests/test_adr493_layering_runtime_guard.py`（新） | 18 则：判定×6、子进程×6、会话接线与 CLI×6 |
| `docs/decisions/493-layering-runtime-guard.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 493 行） |
| `docs/ARCHITECTURE.md` | “分层门禁”节：补运行时门禁段落（机制、覆盖口径、audit hook 已推翻） |
| `AGENTS.md` §7 + §8 | CI 表补运行时门禁行；新增陷阱：`import_module` 不触发 `import` 审计事件 |

## 验证

- 目标测试：`tests/test_adr493_layering_runtime_guard.py` +
  `tests/test_adr491_layering_conformance.py` +
  `tests/test_adr492_layering_gate_ci.py` **41 passed**
  （其中本轮新增 20 则）。
- 静态契约在改前 HEAD 上必红：`git stash push` 仅还原
  `scripts/check_layering.py` / `tests/conftest.py`、并移走新脚本后，
  新测试文件收集即失败（`ModuleNotFoundError: No module named
  'layering_runtime_guard'`）；恢复后 20 则全过。
- 首轮全量收集 11 处报错，全部是父包边误拦：会话级门禁把
  `from ..config.runtime_config import X` 的父包导入
  （`src.backend.config`）判为 `integration/application -> config`
  违规，而静态门禁只看语句点名的叶子模块、从不报此类边。根因有二：
  （1）运行时门禁缺“父包导入不判定”规则，已补 `_is_package` 跳过
  （见“决定”）；（2）CLI 全树检查曾用 `pkgutil.walk_packages`
  枚举，包 `__init__` 链上的违规被它静默吞掉并剪掉整棵子树，导致
  CLI“通过”而全量收集已红——CLI 已改按文件系统枚举。修复后首轮
  全量重跑（见“基线比对”）。
- 守卫脚本：`python3 scripts/layering_runtime_guard.py` 在真实树上
  exit 0（“运行时分层检查通过（ADR-493）”，198/198 模块）；`python3
  scripts/check_layering.py` 同样 exit 0。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（493 行，0 行差异；编号 001–493 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，
  `uv.lock`）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr493.txt`）：**6737 passed / 0 failed**（仓内 `.venv` pytest 9.0.3，342.11s；上轮 6717/0，+20 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。

## 已知局限

- 首次导入覆盖：`find_spec` 只在目标模块首次导入时触发；目标已被
  缓存时，`import` 语句不走 `find_spec`，该条边本次不重复判定——
  静态门禁仍覆盖其字面量形态；懒执行的动态边由测试会话门禁在各
  测试的首次执行时覆盖。CLI 全树检查的断言是“首次导入边无违规”，
  不是“全部静态边无违规”。
- 父包导入不判定，裸包导入是唯一分歧：`from ..config import
  RuntimeConfig`（名字由包 `__init__` 重导出）静态门禁判违规，
  运行时跳过；生产代码无此写法（已 grep 核实），静态门禁仍是该
  形态的后盾。
- 找不到调用方帧（importlib 内部触发的导入）时不拦截：宁可漏报，
  不可误拦。
- 门禁只覆盖 `src/backend` 树 + 仓根 `main.py` 入口；`tests/` 与
  `tools/` 不在门禁内（测试为验证目的直引任何层是合理的）；
  QML 侧的层间引用不在门禁内（ADR-492 同款局限）。
- CI `layering` job 仍只跑静态脚本，不跑运行时门禁：运行时门禁由
  多平台测试 job 的全量测试覆盖；两者是互补的两层（脚本快、测试全），
  不是重复（ADR-492 同款设计）。
- 结论的 Python 版本相关性：audit hook 的否定结论在 CPython 3.12.3
  上实测；本方案不依赖审计事件，不受未来审计语义改动影响。
  `find_spec` 的调用方帧结构若随 importlib 实现改动，`_find_importer`
  的跳帧逻辑需同步复核（测试 `test_runtime_guard_blocks_*` 会先红）。
