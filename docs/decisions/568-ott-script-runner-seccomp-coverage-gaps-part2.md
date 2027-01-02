# ADR-568: ott_script_runner seccomp 段剩余单点盲区目标测试收口（Part 2）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`ott_script_runner.py`（OTT 脚本沙箱子进程入口，1122 行）seccomp 段 Part 2 剩余单点盲区目标测试收口（`tests/test_adr568_src_gaps.py` 新增 35 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-567（其“下轮候选”点名 `ott_script_runner.py`（143 缺失）Part 2 seccomp 段约 60 行；本轮收口其中 seccomp 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-567 轮，`hidden_files/coverage_adr567_src.txt`）显示 `src/` 整体 88%（19780 句、2203 缺失、351 未走完弧），其中 `integration/ott_script_runner.py` 66%（462 句 / 143 缺失 / 10 未走完弧），剩余 143 缺失句中约 60 行落在 seccomp 段 Part 2 范围（缺失行号跨度约 73 行，含多行语句与注释/空行）。
- 本轮只收 seccomp 段（`seccomp_available` / `_seccomp_arch_key` / `_expected_arch` / `_apply_seccomp`）；受限 builtins 与白名单导入段、凭据/配置解析与网络门控段、httpx 门控替身与 `run_script`/`main` 段留待 Part 3–4。
- 本轮缺口逐项（ADR-567 轮全量报告）：
- `seccomp_available`（406-407）：缓存命中分支；416-418：探测子进程超时/启动失败分支。
- `_seccomp_arch_key`（427-436）：整段从未被测。
- `_expected_arch`（440）：整段从未被测。
- `_apply_seccomp`（480-542）：整段从未被测。

## 决定

1. **新测试 `tests/test_adr568_src_gaps.py` +35 则**，分四组（`seccomp_available` 11 则；`_seccomp_arch_key` 11 则；`_expected_arch` 4 则；`_apply_seccomp` 9 则）：
- `seccomp_available` ×11：缓存命中 True/False 各 1 则（均不断言启动探测）；非 Linux 直接判不可用并缓存 1 则；探测超时/启动失败（TimeoutExpired/OSError 参数化 2 则）一律判不可用并缓存；探测调用参数精确（解释器 + `-c` + 探测源码、2 秒超时、捕获输出、UTF-8）1 则；探测成功（退出 0 + 哨兵）1 则；否定判定三变体（退出码非 0 / 哨兵缺失 / stdout 为空，参数化 3 则）缺一不可；探测结果写入缓存、第二次调用不再启动子进程 1 则。
- `_seccomp_arch_key` ×11：x86_64/amd64 → x86_64（参数化 2 则）；i386/i486/i586/i686 → i386（参数化 4 则）；aarch64/arm64 → aarch64（参数化 2 则）；riscv64/ppc64le/空串 → ""（参数化 3 则）。
- `_expected_arch` ×4：x86_64 → 0xC000003E 字面值 1 则；i386 → 0x40000003、aarch64 → 0xC00000B7（参数化 2 则）；未知架构 → 0（1 则）。
- `_apply_seccomp` ×9：非 Linux 直接返回、不探测 1 则；seccomp 不可用时写 stderr 提示并静默降级、不调 prctl 1 则；未知架构（无 deny 表）直接返回、不安装空过滤器 1 则；成功路径 prctl 调用序列精确（38 设 no_new_privs、22 装过滤器、mode 2）、过滤器构造参数精确（期望 arch 0xC000003E 字面值、deny 表为 x86_64 全表、kill_ret 0x80000000 字面值）1 则；no_new_privs 失败直接返回、不安装 1 则；KILL_PROCESS 失败且 errno 为 EINVAL 时回退 KILL_THREAD（两次构造 kill_ret 分别为 0x80000000/0x00000000 字面值）1 则；errno 非 EINVAL 时不回退 1 则；回退也失败时静默返回、不抛错 1 则；安装成功时不查 errno 1 则。
2. **测试夹具**：探测子进程经 `subprocess.run` 注入假 CompletedProcess 隔离（绝不在测试进程内启动真实探测子进程）；`platform.machine` 经 monkeypatch 控制架构；`_apply_seccomp` 的 `ctypes.CDLL` 注入假 libc（prctl 按既定序列返回值）、`ctypes.get_errno` 注入既定 errno、`_build_seccomp_filter` 包一层记录包装（记录 expected_arch/deny/kill_ret 后调真实构造，绝不在测试进程内安装 seccomp 过滤器）；探测缓存每则测试前后复位；syscall 号 / AUDIT_ARCH 常量 / KILL 返回值断言一律用字面值，不跟模块常量走（ADR-567 B5 教训：自引用恒成立）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr568_src_gaps.py` **35 passed**（首轮即 35 全过；随后 ruff format 改 1 处格式，复跑仍 35 全过）。
- 变异探针（`hidden_files/probe_adr568_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr568_src_gaps.log`）：
- 变异 **22 个：抓获 22，预期无操作 0，问题 0**。首轮即 22 全抓获，无漏网、无补测（D4 抓获 6 则、B2 抓获 5 则、B4 抓获 4 则、A1/B3/C2/D6 各抓获 3 则、A6/D5/D7/D8/D9 各抓获 2 则，其余各抓获 1 则）。
- 全量：**9124 passed / 0 failed**（上轮 9089/0，+35 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`ott_script_runner.py` 66%→**77%**（143→101 缺失，10→9 未走完弧），Part 2 至此全部收口；`src/` 整体仍 **88%**（19780 句、2203→2161 缺失、351→350 未走完弧）。与 ADR-567 轮相比：缺失句 2203→2161（−42），恰为本轮收口的 seccomp 段缺口。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_build_seccomp_filter`（443-478）在 ADR-566 轮已覆盖，不在本轮缺口内；`_apply_seccomp` 的真实安装语义（过滤器是否生效、内核是否拒绝、老内核回退是否真实发生）不在本轮断言内：本轮只断言调用序列、分支与容错，真实安装由 `test_ott_script_client.py` 的子进程沙箱验收覆盖。
- `seccomp_available` 的真实探测语义（探测子进程在真实内核上的行为）不在本轮断言内：测试只断言假 subprocess 收到调用后的判定逻辑；真实探测由子进程沙箱验收覆盖。
- `ctypes.CDLL` / `ctypes.get_errno` 假注入只在 monkeypatch 作用域内生效；`subprocess.run` 假注入同款。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-567 轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 剩余约 83 缺失——Part 3 受限 builtins 与白名单导入段、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
