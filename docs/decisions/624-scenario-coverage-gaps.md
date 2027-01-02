# ADR-624: scenario.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr624_scenario.py` 新增 87 则；生产代码一字未动，QML 一字未动
> 前置：ADR-623（app_run.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-615（ui_probe 小文件收口）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`test_adr615` + `test_adr617` + `test_adr618` + `test_adr619` + `test_adr620` + `test_adr621` + `test_adr622` + `test_adr623`，233 passed），`--source=tools` 下 scenario.py 为 9%（399 句 / 349 缺失 / 162 分支 / 1 未走完弧）。tools 全量口径下（ADR-623 时点）scenario.py 为 12%（334 缺失）——差值来自全量里其余测试对 scenario 的间接覆盖（如 ADR-622 的 suite 替身）。
- 缺失的性质：全部是场景 DSL 引擎的编排与断言分支——`evaluate_expect` 整函数（16 种断言谓词）、`evaluate_until` 整函数（轮询/超时/消息合并）、`ScenarioRunner` 编排（`apply_seed` / `setup` 双模式 / `teardown` / `run_step` 九动作 / `run` 汇总）、`run_scenario_isolated`（子进程隔离两路）、`run_selfcheck`、`main()` CLI、`__main__` 守卫。真实客户端启动与真实 QML 场景执行由 `tests/ui_probe/test_scenario.py` 在子进程里锁定，本轮只锁进程内可测分支。
- 本轮收口 scenario.py 全部进程内可测部分：87 则新测试后 399 句 0 缺失、162 分支剩 1 条未走完弧（525->539，见已知局限——按构造不可达）；tools/ 剩余缺失为 0（见验证）。

## 决定

1. **新测试 `tests/test_adr624_scenario.py` +87 则**，分八组——只加测试锁定，生产代码一字未动：
- evaluate_expect ×20（假 driver + 假 resolve_all/node_text/read_prop）：未知字段 raise、no_new_messages 三态（通过/失败/禁用）、exists False 三态（无命中/有命中/context 选择器跳过 resolve_all）、定位失败包装与 count 重抛、count/count_gte 四态、text_contains/text_equals 各两态、prop_equals/prop_contains（含非字符串值必失败）、prop_true/prop_false（含 1 不是 True）、prop_gt/prop_lt（含非数值必失败）、visible/enabled（bool 折叠：1 视作 True）、min_width/min_height（含非数值双失败）、多谓词组合全过一则。
- evaluate_until ×8（evaluate_expect 换成按序脚本替身）：rest 为空、纯消息断言只判一次、立即成立、失败一次后成立（pump 恰一次 50ms）、超时失败 break、超时出错 raise（“等待 0ms、1 次后仍失败”）、rest 成立后消息合并、rest 超时后消息仍只判一次。
- Runner 基础 ×3 + apply_seed ×9：`__init__` 默认值、new_messages 窗口推进与 200 字符截断、isolation_info 两态；seed 为空/非 app 模式拒绝/config 默认补 schema_version/显式版本保留/files json+text/坏前缀/空相对路径/路径越界/缺 json-text 各一则（`sys.modules` 假 app_paths + 假 RuntimeConfig，SCHEMA_VERSION=99）。
- setup/teardown ×7（假 harness / 假 main 模块）：component 加载成功（load 实参、根节点、driver 装配、wait_ms=0 零次 processEvents）、QQuickItem 根按 spec 尺寸 setWidth/setHeight、加载失败 raise（含 load_errors 文案）、app 模式（bootstrap argv、沙箱、sys.path 插入/已在路径上不重复插入、isolation_info）、teardown 调 shutdown + harness.close、无 runtime/harness 时只卸载采集器。
- run_step ×17（假 driver + 假 evaluate_expect/evaluate_until/invoke_callable/snapshot_node）：未知动作 raise、wait.until（默认 expect 为 `{"exists": True}`、失败标 fail）、wait/pump（默认 100ms）、assert 有/无 timeout（timeout 走 evaluate_until）、assert 失败标 fail、click、type（默认空文本/ime、带 expect 两态）、key、call（标量/非标量转 str、带 expect 失败）、set（有/无 props）、snapshot（无 find 拍根节点、有 find 拍定位节点、max_nodes 默认 500）、动作异常标 fail（`RuntimeError: boom`）。
- run() ×3：setup 抛错跳过步骤但仍 teardown、快乐路径汇总计数（步骤 2/通过 1/失败 1/错误 1/警告 2/绑定环 1、seeded 透传）、teardown 抛错被吞掉。
- 文件/发现/隔离 ×7：expand_placeholders 三占位、run_scenario_file（schema 正确/缺省接受/错误 raise）、discover_scenarios（只收 .yaml、排序）、run_scenario_isolated 三态（有报告+退出期消息追加、有报告无退出期消息、无报告 setup_error + 末尾 1500 字符截断；三态均断言隔离目录被删、`--in-process` 在位）。
- run_selfcheck ×5 + main() CLI ×8 + `__main__` 守卫 ×1：自检 ok 与四种 false 变体（失败数不对/轮询没等够 250ms/必过步缺失/必过步失败）；CLI 自检 0/1、无场景返回 2、进程内打印紧凑 JSON、失败返回 1、--all 走隔离 runner、--out + --pretty 写盘与 PASS 行、紧凑写盘（恰好一个换行、键后无空格）与 FAIL 行、setup_error 计失败；守卫用 runpy 重跑（无场景 argv → 退出码 2，RuntimeWarning 预期内消掉）。
2. **变异探针 `hidden_files/probe_adr624_scenario.py`**：75 个，抓获 75，预期无操作 0，问题 0（日志 `hidden_files/probe_adr624_scenario.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 87 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固；另加逐条落盘，首轮崩溃后可定位）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 87 passed（定向覆盖跑 320 passed，含 test_adr615/617/618/619/620/621/622/623；首轮 84 passed：3 则后补——type 无 expect、call 有 expect 无失败、隔离报告无 late 消息——补后 87 passed，见决策记录）。
- 覆盖率：定向覆盖跑后 scenario.py 399 句 0 缺失、162 分支剩 1 未走完弧（525->539，见已知局限），99%。
- ruff check 全仓通过；ruff format --check 通过（首轮测试文件 1 处格式问题，已修；探针脚本格式已对齐）。
- 变异探针 `hidden_files/probe_adr624_scenario.py`：75 个，抓获 75，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 87 passed。首轮探针在 M67 处挂起 300 秒超时崩溃（见决策记录）：M67 把 --all/--scenario 分支互换，main() 的 --all 测试改走真实 `discover_scenarios` + 真实子进程场景（数分钟真机跑），第二轮探针改逐条落盘 + 单次 60 秒超时捕获后，M67 以 TIMEOUT 抓获，其余 74 个均以断言失败抓获。
- 全量（覆盖跑，第一遍 `--source=src`）：**11132 passed / 0 failed / 1 warning**（上轮 11045 passed / 0 failed，+87 恰为本轮新增测试）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：**11132 passed / 0 failed / 1 warning**；tools/ 整体 92% → **99%**（4256 句 / 缺失 334 → **0**，剩 1 未走完弧 525->539，见已知局限）。唯一 warning 为既有 tarfile DeprecationWarning（test_update_adapter.py），与上轮相同、与改动无关。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-623 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr624_full_run.log`）：**11132 passed / 0 failed**（上轮 11045/0，总数 11132，+87 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr624_tools.txt`）：scenario.py 在全量跑里同样 399 句 0 缺失、剩 1 未走完弧；tools/ 整体 92% → **99%**。
- 结论：新增失败 0，可提交。

## 已知局限

- scenario.py 剩 1 条未走完弧 525->539：最后一个 elif（`action == "snapshot"`）的 False 弧。按构造不可达——elif 链覆盖全部 9 个 _ACTIONS 成员（wait/pump/assert/click/type/key/call/set 在前），未知动作在 try 之前就 raise，能走到 525 行求值的只剩 snapshot（条件恒真）；字节码反汇编核实 525 行的 `POP_JUMP_IF_FALSE` 目标确为 539 行。399/399 语句、161/162 分支即是本模块不改生产代码的天花板。
- `run_scenario_isolated` 的真实子进程路径（隔离 HOME 创建、子进程退出码、Qt 退出期消息）由 `tests/ui_probe/test_scenario.py` 锁定；本轮只锁父进程编排（argv 构造、报告回传、late 消息合并、无报告兜底、目录清理）。
- `setup` 的 app 模式真实 bootstrap 路径（真 Bridge / 真配置 / 真 worker）不在进程内覆盖口径内：行为由 `tests/ui_probe/test_scenario.py` 的 app 场景锁定；本轮只锁编排分支（sys.path/沙箱/apply_seed 调用/attach-detach-reinstall 顺序/driver 装配）。
- M67 的抓获方式是超时而非断言：变异把 main() 的 --all/--scenario 分支互换后，测试改走真实场景子进程（数分钟），探针 60 秒超时判为抓获。含义正确（变异确实改变了行为且测试不再通过），但抓获信号是超时不是断言；若将来探针要区分这两类，需给该测试加“真实 runner 未被调用”的显式断言。

## 决策记录

- **为什么收口 scenario 而不是别的模块**：ADR-623 遗留的唯一候选就是 scenario（334 缺失，全量口径）；其余 tools/ 文件在 ADR-623 时点已 100%，本轮收口后 tools/ 缺失归零。
- **为什么 evaluate_expect 的三处求值函数用模块级替身而不是真实 Selector/节点**：真实 `resolve_all`/`node_text`/`read_prop` 需要真实 QML 对象树；16 种断言谓词 × 通过/失败两态全部要走真实树不可行。替身只钉求值函数的返回值，`evaluate_expect` 自身的分支（谓词组合、early return、异常包装）全部真实执行；真实求值函数由 ADR-617/618 的 selector/interact 测试锁定。
- **为什么 evaluate_until 超时测试用 timeout_ms=0**：deadline = 调用时刻本身，第一次求值失败后 `time.monotonic() >= deadline` 恒真，确定性走 break/raise 弧，不依赖真实等待；fail-then-pass 用 5000ms + 脚本替身，pump 恰一次。
- **为什么 apply_seed 的 app_paths 用 sys.modules 假模块而不是真实 config**：真实 `app_paths` 指向用户真实配置目录（`~/.config/typetype/`），写测试会污染；tests/conftest.py 的 autouse fixture 只重定向 `runtime_config` 命名空间内的函数，不重定向 `app_paths` 本身。假模块进 `sys.modules`（monkeypatch.setitem，单测后还原），`from src.backend.config import app_paths` 走模块缓存取到替身。
- **为什么 setup 的 component 模式用假 harness 而不用真实 OffscreenHarness**：真实 harness 会创建 QApplication + QML 引擎并加载真实 QML 文件，单测变慢且失败面变大（QML 编译错会误伤）；本轮只锁 setup 的编排分支（load 实参、根节点尺寸、driver 装配、加载失败文案），真实加载由 `tests/ui_probe/test_scenario.py` 的 component 场景锁定。
- **为什么 run_scenario_isolated 的三态测试都断言隔离目录被删**：`finally: shutil.rmtree` 是“谁创建谁清理”的契约（AGENTS.md §4）；M61 探针（rmtree 改空操作）由三则共同抓获。
- **为什么首轮定向覆盖 84 passed 后补 3 则**：99% 时剩 4 条未走完弧——type 无 expect（496->539）、call 有 expect 无失败（517->539）、隔离报告无 late 消息（689->706）各补一则后剩 1 条（525->539，见已知局限）。
- **为什么首轮探针在 M67 挂起 300 秒**：探针脚本首版无逐条落盘、无单次超时捕获；M67 互换 main() 的 --all/--scenario 分支后，`test_main_all_uses_isolated_runner` 的 monkeypatch 替身全部失效（`run_scenario_file` 替身被绕过、真实 `discover_scenarios` 扫到全仓 12 个场景、真实 `run_scenario_isolated` 起子进程跑真机），单次 pytest 跑超 300 秒触发 subprocess.TimeoutExpired，探针崩溃、日志未落盘。修复：探针加逐条落盘 + 单次 60 秒超时捕获（超时即判抓获）；scenario.py 本身由探针 finally 恢复校验，git diff 确认无残留。教训：任何可能改走真实子进程/真机的变异，探针必须有单次超时兜底。
- **为什么 M58 要给隔离报告加一条既有消息**：M58 把 late 消息追加改成 `+ [] or [...]`——空消息列表时 `or` 短路仍追加 late，变异不可观测；报告里预置 1 条既有消息后，`or` 左侧为真、late 被丢掉，测试抓获。
