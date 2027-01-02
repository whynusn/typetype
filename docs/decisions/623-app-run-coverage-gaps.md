# ADR-623: app_run.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr623_app_run.py` 新增 14 则；生产代码一字未动，QML 一字未动
> 前置：ADR-622（suite.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-615（ui_probe 小文件收口）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`test_adr615` + `test_adr617` + `test_adr618` + `test_adr619` + `test_adr620` + `test_adr621` + `test_adr622`，219 passed），`--source=tools` 下 app_run.py 为 0%（66 句 / 66 缺失 / 8 分支 / 0 未走完弧，与 ADR-622 时点全量快照一致）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`run_app_probe` 整函数（真机验收编排：sys.path 接入、沙箱隔离、bootstrap/shutdown、事件循环、窗口快照、消息汇总五计数）、`main()` 整函数（CLI：--out/--pretty/紧凑输出、--no-isolate 透传、os._exit 码）、`__main__` 守卫。已覆盖的 0% 说明此前没有任何测试在进程内 import 过 app_run 模块（`tests/ui_probe/test_app_run.py` 只在子进程里跑真机）。
- 本轮收口 app_run.py 全部进程内可测部分：真实客户端启动用替身 main 模块钉住（不真启动）；采集器/快照/沙箱用替身钉住；`__main__` 守卫用 runpy 以 `__main__` 名重跑覆盖。其余 tools/ 缺失（scenario 334）仍须依赖 QML 引擎或真机场景，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr623_app_run.py` +14 则**，分三组——只加测试锁定，生产代码一字未动：
- run_app_probe ×8（替身运行时）：全量 payload 一则（schema/repo_root/platform/wait_ms/窗口四值/isolation/tree/消息五字段/汇总五计数/bootstrap argv/快照节点为 contentItem 子项/采集器调用顺序/沙箱调用一次/wait_ms=0 零次 processEvents）；wait_ms=60 跑事件循环一则（多次 processEvents、实参为 AllEvents/50）；--no-isolate 跳过沙箱一则；无 contentItem 窗口一则（title None→""、根节点即窗口本身）；repo_root 已在 sys.path 一则（不重复插入）；repo_root 不在 sys.path 一则（插入首位、事后清理）；bootstrap 抛错一则（finally 仍卸载、detach/reinstall 没跑到）；shutdown 期零追加一则（shutdown 切片为空）。
- main() CLI ×5（run_app_probe 钉住回传定型 payload、os._exit 钉住）：--out + --pretty 写盘一则（缩进 2 格、退出码 0、清理沙箱一次、wait_ms/platform/isolated 透传）；--out 紧凑一则（恰好一个换行、键后无空格、错误 2 时退出码 1）；无 --out 打印 JSON 一则（不打印验收行）；--no-isolate 透传一则；默认 repo-root 取 cwd 一则（wait_ms 默认 1500、platform 默认 offscreen、isolated 默认 True）。
- `__main__` 守卫 ×1：`runpy.run_module("ui_probe.app_run", run_name="__main__")`，argv 带 --no-isolate --wait-ms 0 --out（假 main + 源模块级替身 + os._exit 钉住，免真机启动）→ exit 0、清理一次、报告落盘且 isolation 为未隔离。
2. **变异探针 `hidden_files/probe_adr623_app_run.py`**：42 个，抓获 42，预期无操作 0，问题 0（日志 `hidden_files/probe_adr623_app_run.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 14 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1（首轮 41 抓获、1 问题：M8 原文串把跨行写法写成单行致匹配数 0，非产品问题，修串后抓获）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 14 passed（定向覆盖跑 233 passed，含 test_adr615/617/618/619/620/621/622；首轮 232 passed / 1 failed：test_main_default_repo_root_is_cwd 的替身只记了 args 未记 kwargs，KeyError——测试替身问题，补记后 233 passed）。
- 覆盖率：定向覆盖跑后 app_run.py 全部 100%（66 句、0 缺失、8 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（首轮测试文件 1 处格式问题，已修）。
- 变异探针 `hidden_files/probe_adr623_app_run.py`：42 个，抓获 42，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 14 passed。首轮探针 41 抓获、1 问题：M8 原文串缩进/跨行写错致匹配数 0（非产品问题，修串后抓获）。
- 全量（覆盖跑，第一遍 `--source=src`）：**11045 passed / 0 failed / 1 warning**（上轮 11031 passed / 0 failed，+14 恰为本轮新增测试）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：**11043 passed / 2 failed / 1 warning**；2 个失败均为 `tests/test_adr480_adr_index_generator.py`——本轮新建 ADR 文档后索引 README 未及重生成（第一遍跑时该文档尚不存在故通过，第二遍时已存在；原因见决策记录）。重生成索引（`scripts/regen_adr_index.py --apply`，+1 行）后该文件重跑 10 passed；其余测试两遍均全过。唯一 warning 为既有 tarfile DeprecationWarning（test_update_adapter.py），与上轮相同、与改动无关。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616/617/618/619/620/621/622 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr623_full_run.log`）：**11045 passed / 0 failed**（上轮 11031/0，总数 11045，+14 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr623_tools.txt`）：app_run.py 在全量跑里同样全部 100%（66 句 0 缺失、8 分支 0 未走完）；tools/ 整体 91% → **92%**（4256 句 / 缺失 400 → **334**，恰为 app_run.py 的 66 缺失）。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 scenario（334），留待后续轮次按同一模式逐个收口；本轮只锁了 app_run。下一轮候选：scenario.py（334 缺失）先收口其进程内可测子部分——场景执行依赖真实客户端/隔离组件，子进程隔离行为由 `tests/ui_probe/test_scenario.py` 锁定，进程内只锁编排分支。
- `run_app_probe` 的真实客户端启动路径（bootstrap 真跑 + 真实 QML 事件循环）不在进程内覆盖口径内：行为由 `tests/ui_probe/test_app_run.py` 的子进程测试锁定；本轮只锁编排分支（sys.path/沙箱/采集器调用顺序/快照节点选择/汇总计数/退出码），不重复真机启动。
- `main()` 的 `os._exit` 在进程内用替身钉住：真实退出语义（硬退出绕开 Qt 静态析构）由子进程测试锁定，不在本轮重复。

## 决策记录

- **为什么收口 app_run 而不是 scenario**：ADR-622 遗留的两个候选各 66/334 缺失；app_run 是真机验收的编排层（bootstrap/shutdown/采集器/快照全部可替身钉住），一轮内可确定性收口到 100%；scenario 334 句含大量场景执行分支（YAML 驱动、隔离组件、断言语义），体量约为 app_run 的 5 倍，需拆多轮。
- **为什么 bootstrap 期消息由假 bootstrap 注入而不是直接改采集器 messages**：采集器在 `run_app_probe` 内创建，测试在调用前拿不到实例；假 bootstrap 在 `collector.install` 之后被调用，往 `instances[-1]` 追加消息与真实时序一致（bootstrap 期消息经 logging sink 进采集器），且 shutdown 追加消息走同一实例，两期切片（`before_shutdown`）才能被真实测到。
- **为什么 `__main__` 守卫测试用 --no-isolate 而不用默认隔离**：守卫路径跑真实 `enter_sandbox` 会在进程内改 HOME/XDG_* 并注册 atexit 清理；--no-isolate 让沙箱分支走 None 弧，隔离本身由 `run_app_probe` 直调测试锁定（`sandbox_calls` 断言），守卫测试只锁 `__main__` 入口与 `main()` 编排。
- **为什么守卫测试钉住源模块级属性而不是 app_run 模块属性**：runpy 以 `__main__` 名重跑模块时重新执行 `from .env/.message_capture/.snapshot` 导入，绑定的是源模块当时的属性；直接钉 `app_run_mod` 的属性影响不到 fresh 命名空间，须钉 `ui_probe.env` / `ui_probe.message_capture` / `ui_probe.snapshot` 三处（ADR-621 同款 runpy 模式的扩展）。
- **为什么 M8 首轮匹配数 0**：原文串把跨行的 `root_item` 赋值写成单行，源码是 `root_window.contentItem()` 与 `if hasattr(...)` 分两行；修串为两行拼接后抓获（非产品问题）。
- **为什么第二遍全量 2 failed 而第一遍全过**：两遍跑的是同一套代码与测试，差别只在时序——ADR-623 文档是在第一遍进行中创建的，test_adr480 在第一遍里跑在文档创建之前（按字母序早），在第二遍里跑在文档创建之后；索引 README 未及重生成，生成器 --check 报新行缺失。不是产品回归：重生成索引后该文件 10 passed；compare_full_run 以第一遍日志为准，新增失败 0。
- **为什么紧凑输出断言同时查换行数与键后无空格**：indent 恒 2 变异只破换行数，separators 恒默认变异只破键后空格；两条断言各锁一个分支（M34/M35 各自由一则抓获）。
