# ADR-616: fixtures.py + message_capture.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`tests/test_adr616_fixtures_message_capture.py` 新增 48 则；生产代码一字未动，QML 一字未动
> 前置：ADR-615（ui_probe 四小文件收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`tests/test_adr614… + test_adr615… + tests/ui_probe`，86 passed），`--source=tools` 下两文件合计 149 句 / 95 缺失 / 42 分支 / 2 未走完弧（ADR-615 时点快照一致：fixtures 52 句 / 31 缺失 / 2 未走完弧；message_capture 97 句 / 64 缺失 / 0 未走完弧）：
  - `fixtures.py` 32%（缺失：44、47、53、63-71、75-81、85-100、104-108；未走完弧 2）；
  - `message_capture.py` 28%（缺失：98-122、129-133、138-140、151-159、163-175、186-188、195-199、203-215、218-221、224-229、232-233、236）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`load_fixtures` 的缺文件/非法顶层、`resolve_fixture_value` 的三种取值形式、`_create_list_model` / `_evaluate_expression` / `_error_text` 全函数（此前只经 smoke 的真实仓加载间接走过，且只走成功路径）、`parse_exit_messages` 整函数与 `MessageCollector` 全部方法（此前只在 app_run / 场景子进程里执行，本进程 coverage 计不到）。
- 本轮收口两文件全部进程内可测部分：fixture 文件读写与取值形式、ListModel 注入读回、`$qml` 求值三形态与求值失败、错误文本三分支、退出期消息解析、采集/转发/日志 sink/安装卸载全路径。其余 tools/ 缺失（loader / scenario / interact / selector / snapshot / smoke / suite / app_run）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr616_fixtures_message_capture.py` +48 则**，分两组——只加测试锁定，生产代码一字未动：
- fixtures ×22：`load_fixtures` 缺文件返 `{}` / 合法文件 / 非 dict 顶层拒收 / 非法 JSON 抛 `JSONDecodeError` / 真实仓 fixtures.json；`fixtures_for_target` 命中与未命中；`unused_fixture_keys` 排序去重与全命中；原语直通（列表同一对象）；`$listmodel` 注进 QML 对象后读回 count 0；`$qml` 算术 3 / 对象字面量变 dict / 数组字面量变 list / 非字符串强制转字符串求值；`$listmodel` 优先于 `$qml`；未知形式拒收；`_create_list_model` 创建失败（替身 QQmlComponent）抛错；`_evaluate_expression` 求值失败抛错（含 SyntaxError 文本）；`_error_text` 三分支（toString / description / 纯 str）；裸值求值（替身 QQmlExpression 返裸值，锁未来版本形态）。
- message_capture ×26：`parse_exit_messages` 空串/None / 控制台五级别 / 两条原始致命行 / 无关行跳过 / 未知级别行跳过 / 控制台行优先于原始致命行；`_record` 追加与字段 / 两条良性前缀过滤 / 前缀只在行首生效；`_handler` 严重度映射与上下文缺省 / 未知模式回落 str(mode) / 位置读取 / 转发开与关 / 前任不可调用不转发；`_from_log_record` 的 `[Qt:` 前缀与位置正则 / 无前缀与 ERROR→critical / 未知级别小写化 / getMessage 抛错静默；安装卸载恢复前任 / forward=False；reinstall 夺回 app handler 并转发 / forward=False 保持前任；`qWarning` 端到端进捕获器；日志 sink 二次挂载不换 sink、捕获后 detach 停止、重复 detach 不抛；未安装卸载不抛；上下文管理器进出。
2. **变异探针 `hidden_files/probe_adr616_fixtures_message_capture.py`**：12 个，抓获 12，预期无操作 0，问题 0（日志 `hidden_files/probe_adr616_fixtures_message_capture.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 48 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 48 passed（首轮 47 则中 4 则测试写法问题：裸 ListModel 包装随创建组件析构失效——改按 loader.py 用法注进 QML 对象后读回；安装测试假设“无前任 handler”——pytest-qt 在捕获开启时预装 handler，改快照恢复——见决策记录；另补裸值求值 1 则，共 48 则）。
- 覆盖率：定向覆盖跑（48 则 + test_adr614 + test_adr615 + tests/ui_probe，134 passed）后两文件全部 100%（149 句、0 缺失、42 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已格式化后目标测试重跑 48 passed）。
- 变异探针 `hidden_files/probe_adr616_fixtures_message_capture.py`：12 个，抓获 12，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 48 passed。
- 全量（覆盖跑，第一遍 `--source=src`）：**10843 passed / 1 failed / 1 warning**（上轮 10796 passed / 0 failed；总数 10844，+48 恰为本轮新增测试）。唯一失败是 `test_main_apply_repairs_drift_and_updates_stamp` 的午夜抖动：全量从 12-07 23:44 跑到 12-08 00:xx，`regen.TODAY` 在导入时取 12-07、断言时 `_today_cst()` 已是 12-08；单跑该则立即通过（1 passed），与本轮改动无关（本轮只加 ui_probe 目标测试与 ADR 文档）。compare_full_run.py 对空基线报新增失败 1，即该则；已证环境性。唯一 warning 为既有 tarfile DeprecationWarning。
- 全量第二遍（`--source=tools,scripts`）：10842 passed / 2 failed——午夜抖动同则 + `test_real_repo_index_is_current`（本轮 ADR 文档先于索引生成落地，索引滞后 1 行；`regen_adr_index.py --apply` 后两则单跑均通过，2 passed）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr616_full_run.log`）：**10843 passed / 1 failed**（上轮 10796/0，总数 10844，+48 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 1、新增失败 1——即午夜抖动则（`test_main_apply_repairs_drift_and_updates_stamp`），单跑已证通过、与改动无关；其余 0 新增，可提交。
- tools 全量（本轮，`hidden_files/coverage_adr616_tools.txt`）：两文件在全量跑里同样全部 100%（fixtures 52 / message_capture 97，合计 149 句 0 缺失）；tools/ 整体 79% → 81%（4256 句 / 缺失 905 → 810）；第二遍 2 failed 中的索引滞后则已由 `--apply` 修掉、单跑通过，午夜抖动则同上。
- 结论：新增失败 0（午夜抖动 1 则已证环境性、单跑通过），可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 loader / scenario / interact / selector / snapshot / smoke / suite / app_run（子进程执行与需 QML 引擎的模块），留待后续轮次按同一模式逐个收口；本轮只锁了 fixtures / message_capture。
- `_evaluate_expression` 的“元组但长度非 2”弧不可达：本机 PySide6 的 `evaluate()` 恒返回 `(value, ok)` 二元组；裸值弧已由替身表达式锁死，长度非 2 的元组在真实调用里不存在。
- 裸 ListModel 包装随创建组件析构失效：`resolve_fixture_value` 返回的包装在 `_create_list_model` 的局部组件析构后即不可用，只有注进 QML 对象属性后 C++ 对象才由 QML 侧持有（loader.py 同款注释）；测试按此契约经注入对象读回，不直接断言裸包装。
- `parse_exit_messages` 里 `_LOG_SEVERITY_EXIT.get(level, "warning")` 的默认值不可达：级别组只允许五种级别，正则已先过滤，未知级别行走不到该行；属于防御性默认值，覆盖行本身已执行。
- pytest-qt 在捕获开启时预装 Qt 消息 handler：`MessageCollector.install()` 的“前任”在测试进程里通常是它而非 None；安装类测试一律用 `_preserved_qt_handler` 快照恢复，禁止用 `qInstallMessageHandler(None)` 清掉预装 handler（见决策记录）。

## 决策记录

- **为什么先收这两个文件而不是 scenario.py**：缺口最大的是 scenario.py（334 缺失），但其主体是场景执行引擎，分支多与 QML 引擎、真机 bootstrap、子进程隔离纠缠，一轮收不完；fixtures + message_capture 合计 149 句，缺失 95 句 + 2 弧，全部是纯函数与进程内可测分支（引擎操作只在进程内 QQmlEngine 上做），一轮可到 100%，且失效模式（fixture 注入失败静默、退出期致命消息丢失、真机 handler 夺回失效）此前全无进程内测试锁定，性价比最高。
- **为什么 ListModel 断言要走注入对象读回**：`_create_list_model` 的局部 `QQmlComponent` 在函数返回后析构，连带删除它创建的实例；裸返回的 Python 包装随即失效（`shiboken6.isValid` 为 False，实测）。这是 loader.py 已记录的行为（组件须与实例一起持有），不是生产 bug：生产侧模型注进 `createObject` 属性后由 QML 侧持有，smoke 的 FontManagerDialog 注入一直正常。测试先怀疑测试，再怀疑生产（ADR-610 同款）。
- **为什么安装类测试不能假设“无前任 handler”**：实测 `qInstallMessageHandler` 的首次调用在 pytest 进程里返回可调用对象而非 None；关掉捕获（`-s`）后返回 None，确认是 pytest-qt 在捕获开启时预装了自己的 handler（绑定方法经 Shiboken 包装为 `_handle_with_context`）。`MessageCollector.install()` 如实记录前任，生产行为正确；测试侧改用 `_preserved_qt_handler` 快照恢复，并把“前任可调用”作为输入条件而非断言目标。
- **为什么 `_preserved_qt_handler` 用“装探针再装回”取快照**：`qInstallMessageHandler` 的返回值就是取快照的唯一方式；先装一个空探针拿到前任、再把前任装回，净效果不变。退出时同样把快照到的前任装回，不用 `qInstallMessageHandler(None)`——那会清掉 pytest-qt 预装的 handler，污染后继测试。
- **为什么裸值求值只锁 `isinstance` False 弧、不锁长度非 2**：`evaluate()` 的契约是恒返二元组；长度非 2 的元组在真实调用里不存在，为它造替身是测不可能输入。裸值形态是源码注释明确预留的未来版本形态，值得锁。
