# ADR-621: smoke.py 目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-08 | 最后验证: 2026-12-08 -->

> 日期：2026-12-08 ｜ 状态：已接受 ｜ 范围：`tests/test_adr621_smoke.py` 新增 20 则；生产代码一字未动，QML 一字未动
> 前置：ADR-620（snapshot.py 收口；其 tools 全量覆盖快照为本轮基线）；ADR-529 / ADR-532（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-615（ui_probe 小文件收口）。

## 背景

- 覆盖率实测缺口：本轮先跑新鲜基线（`test_adr615` + `test_adr620` + `tests/ui_probe/test_snapshot.py`，74 passed），`--source=tools` 下 smoke.py 为 28%（96 句 / 67 缺失 / 38 分支 / 3 未走完弧，与 ADR-620 时点全量快照一致）。
- 缺失的性质：全部是进程内可测但无直接测试的分支——`run_smoke` 整函数（冒烟编排：fixture 加载、stale key 警告、harness 循环、verbose 三档打印、报告组装）、`run_selfcheck` 整函数（绑定环检测器自检）、`main()` 整函数（CLI：--repo-root/--report/--fixtures/--selfcheck-loop/-v）、`__main__` 守卫、`_singleton_files` 的 singleton 命中弧、`discover_targets` 的 append 弧。已覆盖的 28% 来自 ADR-615/620 的测试（`test_snapshot.py` 对 `discover_targets` 的空仓调用等）。
- 本轮收口 smoke.py 全部进程内可测部分：真实 harness 直调 `run_smoke` / `run_selfcheck` / `main()` 全路径；替身 harness 确定性覆盖分支逻辑；纯单元组直测发现与排除；`__main__` 守卫用 runpy 以 `__main__` 名重跑覆盖。其余 tools/ 缺失（scenario / app_run / suite）仍须依赖 QML 引擎或真机，留待后续轮次按同一模式逐个收口。

## 决定

1. **新测试 `tests/test_adr621_smoke.py` +20 则**，分六组——只加测试锁定，生产代码一字未动：
- 纯单元 ×4（无需 Qt 应用）：`_singleton_files` 命中多行 singleton（含缩进/双空格/非 singleton 行不命中、子目录 qmldir）与无 qmldir/无 singleton 行返回空集；`discover_targets` 真仓返回全部 114 个 `.qml`（有序、无 singleton 可排除，见决策记录）与假仓排除 singleton、空仓返回空表。
- run_smoke 真实组 ×4（discover_targets 用 monkeypatch 钉住，免全量扫仓；仓库根临时小 QML：tiny / 绑定环 / 坏 QML）：ok+坏目标 + fixture 注入（`label` 读回 `"from-fixture"`、summary total 2 / load_failed 1）；verbose 三档打印全分支（ok 行 + `[fixtures: label]` 备注、绑定环 warning 行、FAIL 行 + 错误行、无 stale 警告；summary binding_loops 1 / warnings 1）；stale key 警告（显式 fixtures 文件 + 默认路径两弧：默认 `tools/ui_probe/fixtures.json` 唯一 key `src/qml/settings/FontManagerDialog.qml` 全 stale）。
- run_smoke 替身组 ×3（替身 OffscreenHarness，不碰 Qt）：verbose 打印（fixture 备注、warning 打印、info 不打印——severity 过滤假弧锁定、错误行 `(:3)`、summary 与 close 断言）；load 抛错时 finally 仍关 harness；默认 fixtures 路径（tmp 仓无默认文件 → 空注入）。
- run_selfcheck ×3：真实自检返回 0（合成环被捕获，`"自检通过"` 在位）；替身加载失败返回 1；替身 ok 但无环返回 1。
- main() CLI ×5（run_smoke / run_selfcheck 钉住，免真仓扫仓）：--selfcheck-loop 委托（返回码与解析后 repo_root 双断言）；失败报告写盘 + 返回 1（summary 行、FAIL 行、`boom (:2:5)`）；全过返回 0；--fixtures 透传（解析后绝对路径断言）；真实端到端（-v + --report 写盘、summary 全 0、stderr 有 ok 行）。
- `__main__` 守卫 ×1：`runpy.run_module("ui_probe.smoke", run_name="__main__")`，argv 带 `--selfcheck-loop` → SystemExit(0)。
2. **变异探针 `hidden_files/probe_adr621_smoke.py`**：28 个，抓获 28，预期无操作 0，问题 0（日志 `hidden_files/probe_adr621_smoke.log`）；探针全程恢复校验哈希一致；探针后目标测试重跑 20 passed（防 stale .pyc：探针脚本每轮恢复后删目标模块 `.pyc`，ADR-610 同款加固）。变异原文匹配数逐个实测为 1。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试 20 passed（定向覆盖跑 204 passed，含 test_adr615/617/618/619/620；首轮 19 passed，1 则真仓 singleton 断言失败——真仓实测无 singleton 声明，见决策记录；修后 20 passed）。
- 覆盖率：定向覆盖跑后 smoke.py 全部 100%（96 句、0 缺失、38 分支、0 未走完弧）。
- ruff check 全仓通过；ruff format --check 通过（首轮测试文件 1 处格式问题，已修）。
- 变异探针 `hidden_files/probe_adr621_smoke.py`：28 个，抓获 28，预期无操作 0，问题 0；探针全程恢复校验哈希一致；探针后目标测试重跑 20 passed。
- 全量（覆盖跑，第一遍 `--source=src`）：**11016 passed / 0 failed / 1 warning**（上轮 10996 passed / 0 failed，+20 恰为本轮新增测试）。src/ 19785 句仍 100%（0 缺失、0 未走完弧）。
- 全量第二遍（`--source=tools,scripts`）：**11016 passed / 0 failed / 1 warning**；唯一 warning 为既有 tarfile DeprecationWarning（test_update_adapter.py），与上轮相同、与改动无关。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-613/614/615/616/617/618/619/620 轮相同；14 警告为既有无关文档缺状态标记）。
- 推送导出已刷新到本轮提交，状态 prepared_not_pushed；仍等用户创建已批准的 typetype-only fine-grained PAT（2026-12-07 19:25 批准，尚未建好/确认），未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 基线比对

- 全量（本轮，`hidden_files/coverage_adr621_full_run.log`）：**11016 passed / 0 failed**（上轮 10996/0，总数 11016，+20 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- tools 全量（重跑，`hidden_files/coverage_adr621_tools.txt`）：smoke.py 在全量跑里同样全部 100%（96 句 0 缺失、38 分支 0 未走完）；tools/ 整体 88% → **89%**（4256 句 / 缺失 533 → **466**，恰为 smoke.py 的 67 缺失）。
- 结论：新增失败 0，可提交。

## 已知局限

- tools/ 仍未 100%：剩余缺失在 scenario（334）/ app_run（66）/ suite（66），留待后续轮次按同一模式逐个收口；本轮只锁了 smoke。下一轮候选：app_run.py（66 缺失，0%）——真机验收是快照链的下一环；或 suite.py（66 缺失，0%）。scenario.py（334 缺失）体量大，可能需要拆多轮或先收口其进程内可测子部分。
- `run_smoke` 的真实组只跑 3 个小目标：全量冒烟（114 个目标）在子进程测试 `tests/ui_probe/test_qml_smoke.py` 里已锁定；进程内直调只锁编排分支，不重复全量扫仓。
- `run_selfcheck` 的加载失败与无环两弧在进程内不可复现（需改坏检测逻辑才能触发），由替身确定性覆盖；真实组只锁 ok+有环的正向弧。

## 决策记录

- **为什么真仓 singleton 断言改成“无 singleton”**：首轮测试断言 `_singleton_files(REPO_ROOT)` 非空，实测全部 9 个 qmldir 均无 singleton 行、返回空集——真仓目前没有任何 singleton 声明。排除逻辑由假仓测试锁定；真仓测试改为锁死“无 singleton → discover 返回 src/qml 下全部 .qml”这一事实，而不是虚构一个 singleton。
- **为什么 __main__ 守卫用 --selfcheck-loop 而不用无目标 argv**：smoke 的 main() 无目标时走 `run_smoke`，tmp 仓构造 harness 会解析不存在的 `src/backend/presentation/bridge.py` 而抛 FileNotFoundError；--selfcheck-loop 只加载合成环探针，快且确定。snapshot 的无目标 argv 守卫模式在此不适用。
- **为什么 run_smoke 的真实组用仓库根临时 QML 而不用 tmp_path**：`run_smoke` 要求目标 `relative_to(repo_root)`；tmp_path 在仓外，相对路径会抛 ValueError。沿用 ADR-620 的仓库根临时文件模式（module 级 fixture，用后删除），目标相对名即文件名，fixture 映射直观。
- **为什么 verbose 的 info 级消息要单独锁定不过滤**：severity 过滤的假弧（info 不打印）与真弧（warning 打印）在同一循环内；替身组用一条 info 消息锁死假弧，防过滤条件被放宽到全打印（M7 变异只收窄条件，假弧测试防的是反向放宽）。
- **为什么默认 fixtures 路径要单独一则测试**：`fixtures_path=None` 时默认路径是真仓文件（唯一 key 全 stale）；显式传路径的测试走不到该弧。单独一则既锁了默认路径拼接，也锁了 stale 警告的真仓 key 文本。
- **为什么全量警告从上轮 2 条降到 1 条**：上轮第二条是 runpy 重跑模块的 RuntimeWarning；本轮守卫测试沿用 ADR-620 同款 `warnings.catch_warnings` 屏蔽，全量跑不再出现，只剩既有 tarfile DeprecationWarning——不是漏测，是屏蔽生效。
