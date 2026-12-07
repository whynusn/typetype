# ADR-622: suite.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr622_suite.py` 新增 15 则；生产代码一字未动，QML 一字未动
> 前置：ADR-621（smoke.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-615（ui_probe 小文件收口）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`test_adr615` + `test_adr617` + `test_adr618` + `test_adr619` + `test_adr620` + `test_adr621`，219 passed），`--source=tools` 下 suite.py 为 0%（66 句 / 66 缺失 / 14 分支 / 0 未走完弧，与 ADR-621 时点全量快照一致）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`_run_stage` 整函数（子进程跑一层：PYTHONPATH 拼接、报告缺失即 stage_error）、`main()` 整函数（一键验收编排：四层跳过、场景汇总、lint、build_ui_report 聚合、stage_error 插首位、out 落盘、判定打印与返回码）、`__main__` 守卫。已覆盖的 0% 说明此前没有任何测试在进程内 import 过 suite 模块（`tests/ui_probe/` 里无 suite 测试；一键验收只在人工命令里跑）。
- 本轮收口 suite.py 全部进程内可测部分：子进程用替身钉住（不真跑冒烟/快照/真机子进程）；场景发现与执行用替身钉住；lint 用真实 `scan_tree`（tmp 仓无 QML 返回空表）与钉住的发现行；聚合走真实 `build_ui_report`；`__main__` 守卫用 runpy 以 `__main__` 名重跑覆盖。其余 tools/ 缺失（scenario 334 / app_run 66）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr622_suite.py` +15 则**，分四组——只加测试锁定，生产代码一字未动：
- _run_stage ×3（参数化三层 + PYTHONPATH 两弧 + 缺报告一则）：替身 `subprocess.run` 写盘回传 JSON，锁死 argv（层命令逐层各异、out 在 `--repo-root` 之前、cwd/timeout=900/capture_output/text/encoding/errors）；PYTHONPATH 有值时首项为仓内 tools、未设置时 strip 后不留尾部分隔符；无报告时返回 `{"stage_error": "exit=3: " + "E" * 300}`、stderr 打印 `无报告产出（exit=3）` 与 1500 字尾部。
- main() 跳过与路径 ×4：全跳过返回 0（strict 替身保证三层零调用）、默认相对 out 落在 repo_root 下且紧凑输出（单行、键后无空格）、--pretty 缩进 2 格、--out 绝对路径直写、相对嵌套路径拼到 repo_root 下；generated_at 可解析；mkdtemp 包装记录 prefix `ui-probe-suite-` 与 dir=HOME，事后 workdir 已删。
- main() 阶段与场景 ×5：三层全过 + 场景 0 条返回 0（_run_stage 按 smoke/snapshot/app_run 顺序调用、workdir 名含前缀）；场景 3 条混合（通过/步骤失败/装配失败）summary total 3 / passed 1 / failed 2、两条失败行全打印、判 FAIL；冒烟加载失败与 lint 发现走真实 `build_ui_report` 判 FAIL、返回 1；stage_error 被插到 failures 首位且截断 200 字、返回 1。
- `__main__` 守卫 ×1：`runpy.run_module("ui_probe.suite", run_name="__main__")`，argv 全跳过 + tmp 仓 → SystemExit(0)（tmp 仓无 QML，真实 scan_tree 返回空表）。
2. **变异探针 `hidden_files/probe_adr622_suite.py`**：28 个，抓获 28，预期无操作 0，问题 0（日志 `hidden_files/probe_adr622_suite.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 15 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 15 passed（定向覆盖跑 219 passed，含 test_adr615/617/618/619/620/621；首轮 14 passed，1 则快照层 argv 下标写错位置——假 run 按 argv[4] 写盘，snapshot 的 out 在 argv[5]，见决策记录；修后 15 passed）。
- 覆盖率：定向覆盖跑后 suite.py 全部 100%（66 句、0 缺失、14 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（首轮测试文件 1 处格式问题，已修）。
- 变异探针 `hidden_files/probe_adr622_suite.py`：28 个，抓获 28，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 15 passed。首轮探针 25 抓获、3 问题：M11/M18 原文串缩进/前缀写错致匹配数 0（非产品问题，修串后抓获）、M15 恒缩进未抓获（紧凑断言只查键后无空格，缩进输出仍满足；补单行断言后抓获）。探针变异在目标测试里两次把报告写进真实仓根（M14/M26 的相对 out 落 cwd，`ui_report.json`）与十个未删 workdir（M21 的 rmtree 改空操作，`~/ui-probe-suite-*`），均已清理、工作树干净；另首轮目标测试的假 run 曾按 argv[4] 写盘，在仓根留下一个名为 `--out` 的假报告文件，已删除。
- 全量（覆盖跑，第一遍 `--source=src`）：**11031 passed / 0 failed / 1 warning**（上轮 11016 passed / 0 failed，+15 恰为本轮新增测试）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：**11031 passed / 0 failed / 1 warning**；唯一 warning 为既有 tarfile DeprecationWarning（test_update_adapter.py），与上轮相同、与改动无关。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616/617/618/619/620/621 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr622_full_run.log`）：**11031 passed / 0 failed**（上轮 11016/0，总数 11031，+15 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr622_tools.txt`）：suite.py 在全量跑里同样全部 100%（66 句 0 缺失、14 分支 0 未走完）；tools/ 整体 89% → **91%**（4256 句 / 缺失 466 → **400**，恰为 suite.py 的 66 缺失）。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 scenario（334）/ app_run（66），留待后续轮次按同一模式逐个收口；本轮只锁了 suite。下一轮候选：app_run.py（66 缺失，0%）——真机验收是快照链的下一环，进程内直调 `run_app_probe` 需真实客户端启动，比 suite 的纯编排更重；或 scenario.py（334 缺失）先收口其进程内可测子部分。
- `_run_stage` 的真实子进程路径（`subprocess.run` 真跑冒烟/快照/真机）不在进程内覆盖口径内：行为由 `tests/ui_probe/` 的子进程测试锁定；本轮只锁编排分支（argv/env/缺报告/回传解析），不重复全量跑层。
- `main()` 的场景块在进程内用替身覆盖：真实 `run_scenario_isolated` 的子进程隔离行为由 `tests/ui_probe/test_scenario.py` 锁定，不在本轮重复。

## 决策记录

- **为什么收口 suite 而不是 app_run**：ADR-621 遗留的两个候选各 66 缺失；suite 是纯编排（子进程/场景/lint/聚合全部可替身钉住），一轮内可确定性收口到 100%；app_run 的 `run_app_probe` 需进程内启动真实客户端（真 Bridge/真配置/真 worker），更重且有 Qt 进程内状态串扰风险，留待下一轮单独处理。
- **为什么假 run 写盘用 argv[-3] 而不用 argv[4]**：三层 argv 长度不一（smoke/app_run 的 out 在 argv[4]，snapshot 因 `--all` 多一位在 argv[5]）；out 恒在 `--repo-root` 之前第三位，`argv[-3]` 通吃三层。首轮按 argv[4] 写盘时 snapshot 测试拿到 stage_error，且假报告被写进仓根一个名为 `--out` 的文件（snapshot argv[4] 恰好是 `--out` 字面量），已删除。
- **为什么 M15 首轮未抓获**：恒缩进变异下 `json.dumps(indent=2, separators=(",", ":"))` 仍产出键后无空格的输出，旧断言只查无空格键值对；补单行断言（紧凑输出恰好一个换行）后抓获。
- **为什么场景混合测试用 3 条而不是 2 条**：passed 计数与 failed 计数的 `setup_error` 条件各需一条装配失败场景才能走完两弧；2 条只能覆盖 failed≠0 的弧，`setup_error` 单独为真时 passed 误计与 failed 漏计都抓不到。
- **为什么 stage_error 测试用真实 build_ui_report 而不用替身**：真实聚合函数本身会把 stage_error 原样放进 sections（只看 targets/summary，不碰 stage_error），main 的插入循环再把它提到 failures 首位；用真实函数既锁了插入逻辑，也锁了聚合不丢 stage_error 这一事实。
- **为什么 __main__ 守卫测试用 tmp 仓而不用真仓**：守卫路径跑真实 `scan_tree(repo_root)`；真仓有 QML 且 lint 现状未知，tmp 仓无 `src/**/*.qml`，返回空表、判定 PASS、SystemExit(0) 确定，与 ADR-620/621 的守卫模式同款。
