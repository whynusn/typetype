# ADR-529: 运行时分层门禁剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/layering_runtime_guard.py` 剩余分支盲区目标测试收口（`tests/test_adr529_runtime_guard_coverage_gaps.py` 新增 23 则）+ 文档同步；门禁口径一字未动，生产代码一字未动，QML 一字未动
> 前置：ADR-493（运行时门禁：meta_path 守卫 finder）；ADR-519（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-526/527（上一轮同款收口，其已知局限点名“剩余无测试脚本的目标测试收口，以 coverage --branch 实测为准”）。

## 背景

- 覆盖率实测缺口：`tests/test_adr493_layering_runtime_guard.py` + `tests/test_packaging_inventory.py` 合跑 27 则后，`coverage --branch` 显示 `scripts/layering_runtime_guard.py` 为 61%（188 句、67 句缺失、9 处分支未走完）。缺失集中在四处：ADR-493 的测试以子进程隔离验证行为（CLI 与合成树驱动），子进程跑的分不计入本进程的 coverage；会话级门禁的状态切换（install/uninstall 重复调用、disabled/enabled 上下文管理器）与 CLI 入口（`_iter_tree_modules` / `check_tree_imports` / `main()` / `__main__`）从未就地单测；`_find_importer` 的故障回落分支（`_getframe` 抛错、帧文件名 resolve 抛错、全栈跳过）与 `_GuardFinder.find_spec` 的两条异常分支（重抛违规、其余异常 fail-open）同样未覆盖。若有人把其中一处守卫改错（如 fail-open 改重抛、disabled 退出擅自重开、`__pycache__` 不再跳过、main 违规返回码改 0），行为会静默变化。
- 唯一不可就地复现的形态：帧文件名 resolve 抛错的自然触发是 co_filename 含空字节的真实帧（`CodeType.replace` 造帧已探针验证有效），但 coverage 自身的 tracer 会先对该帧文件名调 realpath 而同样抛 ValueError，导致测试在 coverage 下失败；本轮改以 Path 子类桩化 resolve() 失败覆盖该分支，见下“决定”第 1 条。

## 决定

1. **新测试 `tests/test_adr529_runtime_guard_coverage_gaps.py` +23 则**，分六组：
   - `_load_rules` / 层判定 ×2：scripts/ 在 sys.path 上时直接导入分支（103 行）、目标首段未知层时不判定（143->145 分支）。
   - `_find_importer` ×3：`sys._getframe` 抛 ValueError 时返回 None（180-181 行，`_getframe` 桩化）；帧文件名 resolve() 抛错时跳过该帧（188-189 行，Path 子类桩化 resolve() 失败——守卫文件本身仍走真实 resolve，见上“背景”）；栈上只剩 importlib / builtins 帧时返回 None（199 行，伪造帧链——帧对象只用到 `f_code.co_filename` / `f_back` / `f_globals` 三个属性）。
   - `_GuardFinder.find_spec` / `_check` / `_is_package` ×6：find_spec 重抛 LayeringViolationError（213-214 行）、门禁自身故障时 fail-open 返回 None（215-218 行）、PathFinder 抛错时 `_is_package` 返回 False（234-235 行）、开关关着时 `_check` 直接返回（240 行）、找不到调用方时 `_check` 直接返回（247 行）、违规边经 `_check` 直接抛错（250 行）。
   - install / uninstall ×3：已安装时 install() 不重复挂 finder（263->exit 分支）、`_FINDER` 已是 None 时 uninstall() 无操作（272->exit 分支）、finder 已不在 `sys.meta_path` 上时 uninstall() 吞掉 ValueError（275-276 行）。
   - disabled() / enabled() 上下文管理器 ×3：disabled() 在已关闭时进入、退出后仍关闭（310->exit 分支）、enabled() 在已关闭时进入、退出后恢复关闭（317-323 行，was=False）、enabled() 在已打开时进入、退出后保持打开（322-323 行，was=True）。
   - `_iter_tree_modules` / `check_tree_imports` / `main()` / `__main__` ×6：整树枚举（`__init__` 折包、`__pycache__` 跳过，332-344 行）、整树导入（违规边与非分层导入失败各记 1 条、不中断整树，357-377 行；排序键 else 分支由不在 `_LAYER_FIRST_ORDER` 内的 zeta 层覆盖）、main() 三路返回码（干净 0 / 违规 1 / 导入失败 2，381-399 行；分支逻辑只依赖 check_tree_imports 的返回值，故以桩值单测，整树检测本身由上一组覆盖，真实树 CLI 端到端由 ADR-493 的子进程测试锁定）、脚本作 `__main__` 执行（runpy 就地跑真实仓根、exit 0，403 行；runpy 造的是另一份模块副本，执行前后快照 `sys.meta_path` / `sys.path` 并原样恢复）。
   - 会话门禁保护：凡改全局开关 / `_ROOT` / `sys.meta_path` / `sys.modules` 的测试，一律在 finally / fixture 收尾里恢复会话门禁（`guard.install()` 复位 root 与开关），不留脏状态给后面的测试。
2. **生产代码一字不动**：守卫 finder、判定函数、整树导入、CLI 入口均未改；只加测试锁定。ARCHITECTURE.md 未动——运行时门禁节的事实（判定口径、fail-open、父包跳过、CLI 三路返回码）无变化。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 529 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr529_runtime_guard_coverage_gaps.py`（新） | 23 则：`_load_rules`/层判定×2、`_find_importer`×3、find_spec/_check/_is_package×6、install/uninstall×3、disabled/enabled×3、整树/CLI/`__main__`×6 |
| `docs/decisions/529-runtime-guard-coverage-gaps.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 529 行） |

## 验证

- 目标测试：`tests/test_adr529_runtime_guard_coverage_gaps.py` **23 passed**（首轮 21 则一次写对，2 则 main() 返回码测试失败：main() 的 root 缺省即 src.backend，合成树根对不上、枚举为空而恒返回 0；逐一核对为测试写法问题（生产代码无错）后改以桩值单测 main() 三路分支，整树检测由 check_tree_imports 测试另行覆盖；格式化后 23 则重过）。
- 覆盖率：`tests/test_adr493_layering_runtime_guard.py` + 本文件共 43 则跑完后，`scripts/layering_runtime_guard.py` 分支覆盖率由 61% 升至 **100%**（188 句、0 缺失、58 分支、0 未走完；复核首轮 99% 时新现 188-189 行未覆盖——空字节帧测试在 coverage 下被 tracer 拦下，改桩化后复测达 100%）。
- 变异探针（`hidden_files/probe_adr529_runtime_guard_gaps.py`，改后恢复、恢复后 git diff 仅剩本轮新增测试文件）：
  - 变异 M1：find_spec fail-open 改重抛→1 则失败（fail-open 测试）。
  - 变异 M2：`_check` 删掉 importer is None 提前返回→1 则失败（无调用方测试）。
  - 变异 M3：disabled() finally 一律重开→1 则失败（已关闭时 disabled 测试）。
  - 变异 M4：`_iter_tree_modules` 不跳 `__pycache__`→1 则失败（枚举测试）。
  - 变异 M5：main() 违规返回 1 改 0→1 则失败（违规返回 1 测试）。
  - 变异 M6：`_load_rules` 直接导入分支改抛 ImportError→1 则失败（直接导入测试）。
  - 6 变异全 OK；恢复后 23 全过。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过（format 初版 1 处需重排，已格式化后复测通过）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（529 行）；编号 001–529 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr529.txt`）：**8010 passed / 0 failed**（上轮 7987/0，+23 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `scripts/packaging_inventory.py` 分支覆盖率 72%（26 句缺失：93-94、114、168-187、191-205、209），是 scripts/ 下一处待收口的脚本；`load_rule` 的非法 JSON 仍抛 `JSONDecodeError` traceback（ADR-524 已知局限，调试工具定位用，暂不收敛）。
- 运行时门禁与分层门禁两条链至此全部闭合（478 → 529）；后续候选：packaging_inventory 目标测试收口（以 coverage --branch 实测为准）。
