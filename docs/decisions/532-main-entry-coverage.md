# ADR-532: 五脚本 `__main__` 接线目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/` 下五脚本 `__main__` 接线目标测试收口（`tests/test_adr532_main_entry_coverage.py` 新增 19 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-480（索引生成器入仓 + CI 门禁）；ADR-519（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-531（上一轮同款收口，其已知局限点名“以 runpy 进程内收口其余五脚本的 `__main__` 接线”）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=scripts`（ADR-531）显示，除已 100% 的 `layering_runtime_guard.py` / `packaging_inventory.py` / `regen_adr_index.py` 外，其余五脚本各剩最后 1 句 + 1 处分支未走完，且缺失行恰好全是各自的 `__main__` 接线行：`check_layering.py` 2217 行（`sys.exit(main())`）、`check_dynamic_exec.py` 1432 行（同款）、`debug_rule.py` 108 行（`main()`）、`gen_version_manifest.py` 181 行（同款）、`char_stats_sync.py` 1240 行（`raise SystemExit(main())`）。此前各脚本的子进程冒烟只锁了“能跑起来”，不在覆盖率追踪内；若有人把接线改错（如退出码写死、漏掉 `sys.exit`、接线改名不执行），行为会静默变化——而这正是五脚本“入口确实执行主逻辑且退出码如实透传”的最后一道防线。
- 五处接线的形态差异：两门禁脚本是 `sys.exit(main())`（`main()` 返回 int）；`debug_rule.py` / `gen_version_manifest.py` 是裸 `main()`（`main()` 自身以 `sys.exit` 退出或正常返回 `None`）；`char_stats_sync.py` 是 `raise SystemExit(main())`（`main()` 返回 int 再包一层 `SystemExit`）。测试须按形态分别锁定退出码透传，不能只触达行号。

## 决定

1. **新测试 `tests/test_adr532_main_entry_coverage.py` +19 则**，沿用 ADR-531 的 `runpy.run_path(..., run_name="__main__")` 做法，在 pytest 进程内逐一跑通接线（stub 的 `sys.argv` 驱动 `main()`，断言退出码如实透传，并以输出断言锁定“入口确实执行了主逻辑”），分五组：
   - `check_layering.py` ×3：干净树退出 0（且输出“分层规则通过”）、domain→infrastructure 违规树退出 1（且报“分层违规 1 条”）、非法 flag 退出 2。
   - `check_dynamic_exec.py` ×3：干净树退出 0（且输出“动态执行面规则通过”）、未登记文件裸 `eval` 退出 1（且报“动态执行面违规 1 条”）、非法 flag 退出 2。
   - `debug_rule.py` ×5：无参数退出 1（且 stderr“必须指定 --rule-file 或 --rule-json”）、规则文件不存在退出 1、`--help` 退出 0、替身解释器返回空条目退出 0（且输出“未抓到任何条目”与首条请求 URL）、返回 1 条正常返回（不抛 `SystemExit`，且输出“抓到 1 条”与条目行）。替身经共享模块对象注入：`httpx.Client` 与 `ott_rule_interpreter.OttRuleInterpreter` 均在 runpy 副本可见（`test_debug_rule.py` 同款替身，进程内复用）。
   - `gen_version_manifest.py` ×4：无参数且无环境变量退出 1（且 stderr“必须提供 --version”）、`--help` 退出 0、现生成 Ed25519 密钥 + `--version/--assets/--sha256/--out` 正常返回（写出的 `version.json` 含签名、stderr 含 `UPDATE_SIGNING_PUBKEY=`）、非法 sha256 退出 1。五处 `UPDATE_*` 环境变量以 fixture 隔离（`UPDATE_OUT` 环境回退的 ADR-519 教训）。
   - `char_stats_sync.py` ×4：`--help` 退出 0、无参数退出 2（子解析器 `required=True`）、空库 `daily` 退出 0（且 stdout 解析为 `[]`）、非法日期 `daily` 退出 2。
2. **生产代码一字不动**：五脚本的收集/判定/主流程/接线均未改；只加测试锁定。ARCHITECTURE.md 未动——各脚本节的事实（分层规则、执行面口径、调试入口语义、签名生成语义、字符统计 CLI 语义）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 532 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr532_main_entry_coverage.py`（新） | 19 则：`check_layering`×3、`check_dynamic_exec`×3、`debug_rule`×5、`gen_version_manifest`×4、`char_stats_sync`×4 |
| `docs/decisions/532-main-entry-coverage.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 532 行） |

## 验证

- 目标测试：`tests/test_adr532_main_entry_coverage.py` **19 passed**（先行探针 `hidden_files/probe_adr532_main_entry.py` 18 组全过后转写；`ruff format` 重排后重过）。
- 覆盖率：全量 `coverage --branch --source=scripts`（`hidden_files/coverage_adr532_full.txt`，8069 passed / 1 failed——失败 1 则为覆盖引入的场景时序抖动，见下）后，`scripts/` 八脚本**全部 100%**（`hidden_files/coverage_adr532_scripts.txt`）：`char_stats_sync.py` 580 句 / 96 分支、`check_dynamic_exec.py` 678 句 / 418 分支、`check_layering.py` 822 句 / 510 分支、`debug_rule.py` 71 句 / 20 分支、`gen_version_manifest.py` 116 句 / 42 分支、`layering_runtime_guard.py` 188 句 / 58 分支、`packaging_inventory.py` 105 句 / 32 分支、`regen_adr_index.py` 82 句 / 24 分支；合计 2642 句、0 缺失、1200 分支、0 未走完。
- 覆盖引入的场景抖动：全量覆盖跑中 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 失败（`app-load-text-chain` 找不到节点 `text='打词必备单字'`）；本轮只新增一个测试文件、生产代码一字未动，不可能影响该场景。无覆盖重跑该测试（结果见下“基线比对”），定性为覆盖追踪拖慢时序所致、非回归（ADR-531 同款：覆盖跑中 `app-typing-keyboard-nav` 失败、无覆盖重跑通过）。
- 变异探针（`hidden_files/probe_adr532_mutations.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr532_mutations.log`）：
  - 变异 M1：`check_layering.py` 接线 `sys.exit(main())`→`sys.exit(0)`→3 则失败（干净树输出断言 + 违规树 + 参数非法）。
  - 变异 M2：`check_dynamic_exec.py` 接线同款→3 则失败。
  - 变异 M3：`debug_rule.py` 接线 `main()`→`pass`→5 则失败（该组全灭：入口不再执行主逻辑）。
  - 变异 M4：`gen_version_manifest.py` 接线同款→4 则失败。
  - 变异 M5：`char_stats_sync.py` 接线 `raise SystemExit(main())`→`main()`→2 则失败（空库 `daily` 与非法日期：退出码不再透传；`--help` 与无参数仍由 `main()` 内抛 `SystemExit`，不受影响）。
  - 变异 M6：`check_layering.py` 接线 `sys.exit(main())`→`sys.exit(1)`→3 则失败。
  - 6 变异全 OK；恢复后 19 全过。M1/M6 干净树失败在输出断言上（接线被绕过时 `main()` 根本没跑、stdout 为空），说明“退出码 + 输出”双断言缺一不可。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过（format 初版 1 处需重排，已格式化后复测通过）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（532 行）；编号 001–532 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr532.txt`）：**8070 passed / 0 failed**（上轮 8051/0，+19 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 场景抖动复核：无覆盖重跑 `tests/ui_probe/test_scenario.py::test_every_scenario_passes` 通过，确认覆盖跑的 1 则失败为时序抖动、非回归。
- 结论：新增失败 0，可提交。

## 已知局限

- `load_rule` 的非法 JSON 仍抛 `JSONDecodeError` traceback（ADR-524 已知局限，调试工具定位用，暂不收敛）。
- `scripts/` 八脚本至此分支覆盖率全部 100%；下一处缺口须以 `coverage --branch` 实测 `src/` 下其余模块（本轮未测），或收口 `load_rule` 非法 JSON traceback。
