# ADR-571: ott_script_runner run_script/main 段剩余单点盲区目标测试收口（Part 5）

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_script_runner.py`（OTT 脚本沙箱子进程入口）run_script/main 段 Part 5 剩余单点盲区目标测试收口（`tests/test_adr571_src_gaps.py` 新增 17 则）；生产代码零改动；QML 一字未动
> 前置：ADR-570（其“下轮候选”点名 `ott_script_runner.py` 剩余 41 缺失——Part 5 `run_script`/`main` 段；本轮全部收口）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-570 轮，`hidden_files/coverage_adr570_src.txt`）显示 `src/` 整体 88%（19783 句、2101 缺失、348 未走完弧），其中 `integration/ott_script_runner.py` 90%（465 句 / 41 缺失 / 7 未走完弧），剩余 41 缺失句全部落在 Part 5 范围（1033、1043、1048、1050->1046、1062-1063、1068-1069、1076、1080、1088-1130、1134）。
- 本轮只收 run_script/main 段；`ott_script_runner.py` 至此全文件收口。
- 本轮缺口逐项（ADR-570 轮全量报告）：
- `run_script` DNS pin 安装条件（1033）：`gate._entries` 为真时调 `_install_dns_pin()` 的分支从未被测（空 allowlist 的假分支已有既有测试覆盖）。
- `run_script` secrets 注入条件（1043）：`secrets` 非空时向脚本 globals 注入 `sandbox` 的分支从未被测。
- `run_script` 预导入循环 builtins 跳过（1048）：`mod_name in ("builtins",)` 的 `continue` 分支从未被测——`ALLOWED_MODULES` 现不含 `builtins`，该分支是防御性代码，只能经补丁集合触发。
- `run_script` 预导入循环导入失败分支（1050->1046）：`_import_allowed_module` 返回 None 的弧从未被测——循环只遍历 `ALLOWED_MODULES`，正常集合下导入必成功，只能经补丁集合触发。
- `run_script` 读脚本 OSError（1062-1063）/ 编译 SyntaxError（1068-1069）/ fetch_entries 缺失（1076）/ 返回非列表（1080）：四处错误转换分支从未被测。
- `main()` 全段（1088-1130）：整函数从未在进程内被调用——既有 `test_ott_script_client.py` 的子进程验收跑的是真实入口，但子进程不在父进程 coverage 统计内；`reconfigure` 成功 / AttributeError / ValueError 三路、argv 不足、脚本不存在、stdin 配置读入、try 块成功与异常全部缺失。
- `__main__` 行（1134）：`sys.exit(main(sys.argv))` 从未被测。

## 决定

1. **新测试 `tests/test_adr571_src_gaps.py` +17 则**，分三组（`run_script` 8 则；`main()` 7 则；`__main__` 2 则）：
- `run_script` ×8：secrets 非空时脚本可读一次性凭据 1 则（A1）；预导入循环遇 builtins 跳过、不注入 1 则（A2）；预导入循环遇导入失败模块跳过、不注入 None 1 则（A3）；读脚本 OSError 转 RuntimeError 1 则（A4）；脚本语法错误转 RuntimeError 1 则（A5）；未定义 fetch_entries() 报 RuntimeError 1 则（A6）；返回非列表报 RuntimeError 1 则（A7）；白名单非空时安装 DNS pin、空时不安装 1 则（A8）。
- `main()` ×7：argv 不足返回 1 1 则（B1）；脚本不存在返回 1 1 则（B2）；非 TTY stdin 读 JSON 配置、传给 run_script、成功返回 0 且 stdout 为结果 JSON 1 则（B3）；TTY stdin 不读配置、run_script 拿到空 secrets 与空白名单 1 则（B4）；流 reconfigure 抛 ValueError 时吞掉、照常返回 0 1 则（B5）；run_script 抛错时打 traceback、返回 1 1 则（B6）；流支持 reconfigure 时两路都被强制 UTF-8、结果照常输出 1 则（B7）。
- `__main__` ×2：以脚本方式无参运行，退出码 1 且 stderr 含用法 1 则（C1）；runpy 以 `__main__` 之名在进程内执行模块，抛 SystemExit(1)，补上 1134 行的进程内覆盖 1 则（C2）。
2. **测试夹具**：`run_script` 会把 `sys.modules["httpx"]` 换成门控替身，模块级 autouse fixture 在每则测试后恢复原 httpx；`_install_dns_pin` 在 A8 经记录桩隔离，不碰真实 `socket.getaddrinfo`（真实 pin 函数本身 ADR-570 已收）；`main` 的重操作（`_set_resource_limits` / `_apply_landlock` / `_apply_seccomp` / `_preload_allowed_modules` / `run_script`）在 B 组经 monkeypatch 隔离，绝不在测试进程内设 RLIMIT_NPROC=0 或真实加 Landlock/seccomp；`main` 的 stdin 经 StringIO/桩隔离；子进程方式跑 `__main__` 不计入父进程 coverage，C2 改用 runpy 以 `__main__` 之名在进程内执行模块，只走 argv 不足分支即退出，不触重操作；安全 builtins 禁了 `globals`/`dir`/`getattr`，脚本内无法自省 globals，A2/A3 的注入与否改用裸名引用观测（名字被注入进 safe_globals 时解析成功、未注入时 NameError）；字面值断言纪律（ADR-567 B5 教训）——期望值一律用字面值。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。`run_script` 的双沙箱不可用拒绝分支（1026-1030）已有既有测试覆盖，不在本轮重复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr571_src_gaps.py` **17 passed**（首轮 16 全过；随后补 C2——子进程方式不计入父进程 coverage，1134 行仍缺 1 句——加 runpy 进程内执行后 17 全过；随后 ruff check 全过，ruff format 修后复跑仍 17 全过）。
- 变异探针（`hidden_files/probe_adr571_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr571_src_gaps.log`）：
- 变异 **16 个：抓获 16，预期无操作 0，问题 0**。C1 变异一次抓获 2 则（C1 自身 + C2：子进程无参运行与 runpy 进程内执行同样走 `sys.exit(main(argv))` 行），属同一语义点的两次观测，非重复计数问题。
- 全量：**9191 passed / 0 failed**（上轮 9174/0，+17 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`ott_script_runner.py` 90%→**100%**（41→0 缺失，7→0 未走完弧），Part 5 至此全部收口、该文件收口；`src/` 整体仍 **88%**（19783 句、2101→2060 缺失、348→341 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- A2/A3 的防御分支只能经补丁 `ALLOWED_MODULES` 触发：真实集合不含 `builtins`、且循环内导入必成功；若未来有人把 `builtins` 加进白名单或某个白名单模块导入失败，这两则测试即为回归锁。
- B 组 `main()` 的 try 块成功路径经隔离桩断言：真实沙箱序列（资源限制 → Landlock → seccomp → 执行）不在本轮断言内，由 `test_ott_script_client.py` 的子进程沙箱验收覆盖。
- `__main__` 行的子进程成功路径（真实脚本跑通、退出 0）不在本轮断言内：C1 只断言无参退出 1，C2 只断言无参进程内抛 SystemExit(1)；成功路径由 `test_ott_script_client.py` 的子进程沙箱验收覆盖。
- `main()` 的 `import httpx` 行（1119）在 B 组经已导入的 httpx 命中 sys.modules，不重新执行模块体；httpx 导入失败路径不在本轮断言内（沙箱子进程内 httpx 缺失即整体不可用，属部署错误）。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-571 轮：`bridge.py` 975 缺失需分段、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
