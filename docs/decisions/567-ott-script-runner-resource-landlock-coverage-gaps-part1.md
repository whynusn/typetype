# ADR-567: ott_script_runner 资源限制与 Landlock 段剩余单点盲区目标测试收口（Part 1）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`ott_script_runner.py`（OTT 脚本沙箱子进程入口，1122 行）资源限制与 Landlock 段 Part 1 剩余单点盲区目标测试收口（`tests/test_adr567_src_gaps.py` 新增 28 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-566（其“下轮候选”点名 `ott_script_runner.py`（193 缺失）为下一处；本轮收口其中资源限制与 Landlock 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-566 轮，`hidden_files/coverage_adr566_src.txt`）显示 `src/` 整体 87%（19780 句、2253 缺失、353 未走完弧），其中 `integration/ott_script_runner.py` 56%（462 句 / 193 缺失 / 12 未走完弧），剩余 193 缺失句中 50 句落在 Part 1 范围（缺失行号跨度约 84 行，含多行语句与注释/空行）。
- 本轮只收资源限制段与 Landlock 段（`_set_resource_limits` / Landlock syscall 助手 `_landlock_create` / `_landlock_add_rule` / `_landlock_restrict_self` / `_landlock_set_no_new_privs` / `landlock_available` / `_apply_landlock`）；seccomp 段（`seccomp_available` / `_seccomp_arch_key` / `_expected_arch` / `_apply_seccomp`）、受限 builtins 与白名单导入段、凭据/配置解析与网络门控段、httpx 门控替身与 `run_script`/`main` 段留待 Part 2–4。
- 本轮缺口逐项（ADR-566 轮全量报告）：
- `_set_resource_limits`（45-75）：整段从未被测。
- `_landlock_create`（122）：负 fd 抛错行。
- `_landlock_add_rule`（127-147）：整段从未被测。
- `_landlock_restrict_self`（151-155）：整段从未被测。
- `_landlock_set_no_new_privs`（161-173）：整段从未被测。
- `landlock_available`（181-182）：探测失败返回 False 分支。
- `_apply_landlock`：非 Linux 早退（198）、ruleset 创建失败静默降级（207-208）、目录打不开跳过（223-224）、安装失败转 RuntimeError（245-248）、finally 关闭 ruleset fd 失败吞掉（252-253）。

## 决定

1. **新测试 `tests/test_adr567_src_gaps.py` +28 则**，分四组（资源限制 6 则；Landlock syscall 助手 8 则；`landlock_available` 4 则；`_apply_landlock` 10 则）：
- `_set_resource_limits` ×6：四组限制一次调全且数值与生产约定一致（AS 256/512MB、CPU 30/35s、NPROC 0/0、FSIZE 10/10MB）；无 `resource` 模块（Windows）时静默返回；四组 `setrlimit` 各自抛 ValueError/OSError 时都被吞掉、后续限制照常设置（参数化 4 则）。
- Landlock syscall 助手 ×8：`_landlock_create` 成功返回 fd 且 syscall 号 444/属性 8 字节小端/长度 8/标志 0 正确、负 fd 抛 `OSError("landlock_create_ruleset")`；`_landlock_add_rule` 成功时规则结构字段正确（syscall 号 445、规则类型 1、allowed_access/parent_fd）、返回非 0 抛错；`_landlock_restrict_self` 成功时 syscall 号 446 与参数正确、返回非 0 抛错；`_landlock_set_no_new_privs` 的 `prctl(38, 1, 0, 0, 0)` 返回 0 静默成功、返回非 0 抛错。
- `landlock_available` ×4：探测创建失败（OSError/AttributeError/TypeError 参数化 3 则）一律判为不可用；成功时关闭 ruleset fd 并返回 True。
- `_apply_landlock` ×10：非 Linux 直接返回、不建 ruleset；ruleset 创建失败（OSError/AttributeError 参数化 2 则）静默降级、不装规则；成功路径装满 7 条规则（4 目录 + 3 /etc 文件）、仅脚本目录带写权限、3 个 /etc 文件只授 READ_FILE、设 no_new_privs 与 restrict 各调一次、全部 parent fd 与 ruleset fd 关闭；某目录打不开、某 /etc 文件缺失时各跳过该条、其余照常；`add_rule` / `no_new_privs` / `restrict_self` 任一中途抛 OSError 都转 RuntimeError“Landlock 安装失败，拒绝执行 L3 脚本”且 ruleset fd 仍关闭；finally 里关闭 ruleset fd 失败时被吞掉、函数正常返回。
2. **测试夹具**：`resource` 模块用 SimpleNamespace 假模块注入 `sys.modules`（真实 `setrlimit` 会改写本进程的 RLIMIT_NPROC 等限制，绝不在测试进程内调用；`sys.modules["resource"] = None` 复现 Windows 无模块路径）；Landlock 的 ctypes 直调经 `runner._landlock_syscall` 注入假 syscall、`ctypes.CDLL` 注入假 libc 隔离（绝不在测试进程内安装 Landlock/seccomp）；`_apply_landlock` 的 `os.open`/`os.close` 用记录型假函数隔离（不碰真实 fd，fd 按路径编号）；syscall 号断言用字面值（444/445/446、规则类型 1），不跟模块常量走——首轮变异探针抓到自引用断言漏网后修正。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr567_src_gaps.py` **28 passed**（首轮即 28 全过；随后 ruff 报 3 处未用变量，删赋值后 ruff check/format 全过，复跑仍 28 全过）。
- 变异探针（`hidden_files/probe_adr567_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr567_src_gaps.log`）：
- 变异 **23 个：抓获 23，预期无操作 0，问题 0**。首轮抓获 21，漏网 2 处均为测试可观测性缺口而非生产问题：B4（`_landlock_set_no_new_privs` 的 prctl 判定取反——锚点 `libc.prctl(38, 1, 0, 0, 0) != 0` 在 `_apply_seccomp` 里还有一处，锚点出现 2 次被跳过，补上 `raise OSError(... prctl ...)` 后缀锚定唯一处）、B5（landlock_create syscall 号 444→445——B1 断言跟模块常量走、自引用比较恒成立，改断言为字面值 444 后抓获；同款自引用一并修正：`_landlock_add_rule` 的 445/规则类型 1、`_landlock_restrict_self` 的 446 均改字面值）；第二轮 23 全抓获，无漏网、无补测（D6 抓获 5 则、D10 抓获 4 则、D5 抓获 3 则、B2/B3/B4/D2/D9 各抓获 2 则，其余各抓获 1 则）。
- 全量：**9089 passed / 0 failed**（上轮 9061/0，+28 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑同为 9089 passed / 0 failed（`hidden_files/coverage_adr567_full_run.log`）；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量（非覆盖）跑三次均在 Qt 事件循环处段错误退出（exit 139；第一次约 14% 处、第二次与第三次均约 30% 处，第一次崩溃点在新测试运行之前；本机当时可用内存仅约 300MB，疑为内存压力下的 Qt 偶发崩溃，与本轮改动无关——本轮生产代码一字未动、新测试为纯 Python 且不触 Qt，且覆盖跑以同一套件同一顺序全绿）；以覆盖跑（同为全量 9089 passed / 0 failed）作为本轮全量验证口径。第三次非覆盖重跑同样 exit 139（`hidden_files/full_run_adr567_retry.txt`）。
- 覆盖率：`ott_script_runner.py` 56%→**66%**（193→143 缺失，12→10 未走完弧），Part 1 至此全部收口；`src/` 整体 87%→**88%**（19780 句、2253→2203 缺失、353→351 未走完弧）。与 ADR-566 轮相比：缺失句 2253→2203（−50）、未走完弧 353→351（−2），恰为本轮收口的 Part 1 缺口。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_landlock_syscall`（104-110）与 `_build_seccomp_filter`（443-478）在 ADR-566 轮已覆盖，不在本轮缺口内；`_apply_seccomp`（480-542）与 `seccomp_available` 缓存/平台分支（406-407、416-418）、`_seccomp_arch_key`（427-436）、`_expected_arch`（440）仍为缺失，留待 Part 2。
- `_set_resource_limits` 的真实 `resource.setrlimit` 语义（各限制是否生效）不在本轮断言内：测试只断言假模块收到的调用序列与容错行为，真实限制值由生产约定（与 `ott_script_client.SCRIPT_MAX_BYTES` 同值的 256KB 读取上限同款）与子进程沙箱验收覆盖。
- Landlock 真实安装语义（规则是否生效、内核是否拒绝）不在本轮断言内：本轮只断言 `_apply_landlock` 的调用序列、分支与容错；真实安装由 `test_ott_script_client.py` 的子进程沙箱验收覆盖。
- `os.open`/`os.close` 假函数只在 `_apply_landlock` 调用期间生效（monkeypatch 作用域内），不影响其它测试；`ctypes.CDLL` 假注入同款。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（本轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 143 缺失——Part 2 seccomp 段约 60 行、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
