# ADR-615: ui_probe 四小文件目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`tests/test_adr615_ui_probe_small_files.py` 新增 32 则；生产代码一字未动，QML 一字未动
> 前置：ADR-614（mock bridge 生成链收口；其 tools 全量覆盖快照实为 ADR-613 时点、10733  passed，本轮先重测基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`tests/test_adr614… + test_qml_pages + test_qml_shortcuts + tests/ui_probe`，82 passed），`--source=tools` 下四文件合计 236 句 / 32 缺失 / 98 分支 / 9 未走完弧：
  - `lint.py` 97%（3 缺失：69、138、198；2 未走完弧）；
  - `env.py` 64%（15 缺失：55-58、104-108、113-118；1 未走完弧）；
  - `report.py` 76%（14 缺失：37、40、77、84-86、95、107、133-169；6 未走完弧，含 79->78、99->98 两条循环回边）；
  - `__init__.py` 100%（ADR-614 的 reload 测试已锁死，基线确认仍 100%）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——既有测试只在真实仓上断言“零发现”（`scan_tree` / `scan_undeclared_signal_params_tree` 均要求 findings 为空，正向发现分支从未走过）、只在子进程里走沙箱创建分支（`enter_sandbox` 的创建分支与 `dispose_owned_homes` 只在 app_run / 场景子进程里执行，本进程 coverage 计不到）、只喂过“脏但不全”的报告聚合输入（`build_ui_report` 的快照/装配失败/场景汇总分支、`build_report` 整函数、`to_json` / `write` 从未被调过）。
- 本轮收口四文件全部进程内可测部分：合成 QML 文件喂给两条静态规则（正向发现 + 声明形式跳过 + 注释剔除）、`enter_sandbox` 创建分支与 `_ensure_atexit` 两次调用、`build_ui_report` 各聚合分支与 `build_report` 整函数。其余 tools/ 缺失（loader / scenario / interact / selector 等）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr615_ui_probe_small_files.py` +32 则**，分四组——只加测试锁定，生产代码一字未动：
- lint 规则 1（`scan_window_attached_in_connections`）×9：Connections 内引用 `Window.window` 正向发现 1 条（含行号/规则名/附加属性/片段断言）；三附加属性（`Window.active` / `Window.visibility` / `Window.window`）同块各 1 条；`QQC.Connections` 限定块头同样命中；块头与引用同行且块未闭合命中；自包含单行 `Connections { ... }` 不命中（已知局限，见下）；Item 内引用与 `//` 注释内引用均不命中；多余 `}` 在栈空时不弹栈、不报错；`scan_tree` 在合成根上正向发现 1 条。
- lint 规则 3（`scan_undeclared_signal_params`）×11：Qt 内置信号默认值路径（`onClicked` 用 `mouse`）正向发现 1 条；自定义信号经 `_parse_signal_defs` 传入 `type_signals` 路径发现 1 条；单行表达式体发现；体到文件尾未闭合（`while bal > 0 and j < len(lines)` 的 EOF 弧）照常发现；`function(mouse)` 与 `(mouse) =>` 两种声明形式跳过；参数未使用不误报；处理函数在类型块外跳过；参数名只在块注释里出现不误报（同时直测 `_strip_block_comments` 跨行注释置空保行号与 `_body_words`）；`scan_undeclared_signal_params_tree` 在合成根上正向发现 1 条。
- env 沙箱 ×6：`_ensure_atexit` 两次调用分别走注册分支与提前返回分支（全局标志用 monkeypatch 钉回 False，与执行顺序无关；多注册一次 atexit 无害，清理幂等）；`UI_PROBE_HOME` 指向不存在的目录时走创建分支（覆盖 `existing and is_dir()` 的“存在但非目录”弧），两次创建均改写 HOME / XDG_* / `QML_DISABLE_DISK_CACHE=1`，`dispose_owned_homes()` 返回 2 且目录消失、再调返回 0（第二次创建嵌套在第一次的 HOME 之下，因 HOME 已被改写——行为锁定见下）；复用分支直接返回既有目录、不登记清理（`dispose` 返回 0）；`create_isolated_home` 显式 base 与默认 base（`Path.home()`）各一；`isolated_env` 只改副本、不动本进程环境。
- report 聚合 ×6：`SmokeReport` 往返（`to_json` → `write` → `load_report` → 相等）与 `failed_targets` / `binding_loop_targets`；`build_ui_report` 冒烟加载失败分支与 info 级消息的循环回边（79->78）；快照 `root is None` 分支与正常根不误报；场景装配失败分支、通过步骤的循环回边（99->98）与失败步骤、场景汇总 `warnings=3` 分支；真机 `warnings` / `binding_loops` 汇总；`build_report` 整函数聚合（两结果：加载失败/绑定环/警告计数 2/1/1/1）与空结果汇总全零。
2. **变异探针 `hidden_files/probe_adr615_small_files.py`**：10 个，抓获 10，预期无操作 0，问题 0（日志 `hidden_files/probe_adr615_small_files.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 32 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1（M4 的转义串用 `repr()` 验过，见 AGENTS.md 反斜杠教训）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 32 passed（首轮 31 则中 1 则测试写法问题：`home1.parent == Path.home()` 在 `enter_sandbox` 已把 HOME 改写成 home1 后不成立——改先记 `real_home` 再断言后重过；另补复用分支 1 则，共 32 则）。
- 覆盖率：定向覆盖跑（31 则旧版 + test_adr614 + test_qml_pages/test_qml_shortcuts + tests/ui_probe，113 passed）后四文件全部 100%（236 句、0 缺失、98 分支、0 未走完弧）；复用分支 1 则在定向跑之后才补，但其覆盖弧（`is_dir` True）此前已由 `tests/ui_probe/test_isolation.py` 走过，全量跑复核。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已格式化后目标测试重跑 32 passed）。
- 变异探针 `hidden_files/probe_adr615_small_files.py`：10 个，抓获 10，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 32 passed。
- 全量（覆盖跑）：**10796 passed / 0 failed / 1 warning**（上轮 10764 passed / 0 failed；总数 +32 恰为本轮新增测试）。compare_full_run.py 对空基线报新增失败 0。唯一 warning 为既有 tarfile DeprecationWarning。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr615_full_run.log`）：**10796 passed / 0 failed**（上轮 10764/0，+32 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（本轮，`hidden_files/coverage_adr615_tools.txt`）：四文件在全量跑里同样全部 100%（lint 111 / env 49 / report 68 / `__init__` 8，合计 236 句 0 缺失）；tools/ 整体 76% → 79%（4256 句 / 缺失 1013 → 905）；`__init__` 全量 100% 亦证实 ADR-614 的 tools 快照（75%）确为旧快照。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 loader / scenario / interact / selector / message_capture / fixtures / snapshot / smoke / suite / app_run（子进程执行与需 QML 引擎的模块），留待后续轮次按同一模式逐个收口；本轮只锁了 lint / env / report / `__init__`。
- 自包含单行 `Connections { onClicked: Window.window }` 不被规则 1 命中：作用域判定取整行处理之后的状态，行内闭合后栈已空。仓内无此写法（`scan_tree` 全仓零发现仍成立），但属于扫描器的已知盲区；若后续出现此写法，需把判定改为逐字符处理中检查或先判后弹栈——那是生产代码行为变更，另立 ADR，不在本轮只加测试的口径内。
- 第二次 `enter_sandbox` 创建的沙箱嵌套在第一次的 HOME 之下：第一次调用把本进程 HOME 改写成 home1，第二次 `create_isolated_home(None)` 的根 `Path.home()` 就是 home1。`dispose_owned_homes` 仍能删干净（返回 2），行为已锁定；真机场景里每次调用都是独立子进程，不受此影响。
- `enter_sandbox` 复用分支不调用 `_ensure_atexit`：复用目录的生命周期属于调用方，本进程不越权清理（env.py 文档约定）。
- `$HOME` 下残留若干 `ui-probe-home-*` 目录（本轮基线跑前后各时点均有）：场景/app_run 子进程创建的沙箱在子进程退出时应由 atexit 清理，实测有残留，属既有行为，不在本轮口径内；本轮新增的进程内创建分支测试均经 `dispose_owned_homes` 清理、无残留。

## 决策记录

- **为什么先收这四文件而不是 scenario.py**：缺口最大的是 scenario.py（334 缺失），但其主体是场景执行引擎，分支多与 QML 引擎、真机 bootstrap、子进程隔离纠缠，一轮收不完；四小文件合计 236 句，缺失 32 句 + 9 弧，全部是纯函数与进程内可测分支，一轮可到 100%，且失效模式（静态规则漏报、沙箱隔离失效、报告聚合误判）此前全无进程内测试锁定，性价比最高。
- **为什么 ADR-614 的 tools 覆盖快照不可直接沿用**：`coverage_adr614_tools.txt` 的全量跑是 10733 passed（ADR-613 时点，14:10），在 ADR-614 的 31 则测试落地之前；其中 `__init__` 75% 与 `mock_bridge` 18% 是旧快照。本轮先重测新鲜基线（82 passed）再动手，`__init__` 基线即 100%，避免对着过期数字下药。
- **为什么 `_ensure_atexit` 用 monkeypatch 钉标志而不是只调两次 `enter_sandbox`**：`_ATEXIT_READY` 是模块全局，是否已注册取决于同一进程里此前有没有调过创建分支；直接调两次 `enter_sandbox` 的覆盖性随执行顺序漂移。钉回 False 再调两次，两条弧的覆盖与顺序无关。
- **为什么 `home1.parent` 断言要先记 `real_home`**：`Path.home()` 读 `$HOME`，而 `enter_sandbox` 的 `apply_env_overrides` 会把本进程 HOME 改写成新沙箱；断言时再取 `Path.home()` 拿到的是 home1 而非调用时的根。这是测试写法问题，不是生产 bug（ADR-610 同款：先怀疑测试，再怀疑生产）。
