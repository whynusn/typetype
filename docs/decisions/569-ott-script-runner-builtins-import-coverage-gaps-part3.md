# ADR-569: ott_script_runner 受限 builtins 与白名单导入段剩余单点盲区目标测试收口（Part 3）

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_script_runner.py`（OTT 脚本沙箱子进程入口，1122 行）受限 builtins 与白名单导入段 Part 3 剩余单点盲区目标测试收口（`tests/test_adr569_src_gaps.py` 新增 23 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-568（其“下轮候选”点名 `ott_script_runner.py`（101 缺失）Part 3 受限 builtins 与白名单导入段；本轮收口其中该段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-568 轮，`hidden_files/coverage_adr568_src.txt`）显示 `src/` 整体 88%（19780 句、2161 缺失、350 未走完弧），其中 `integration/ott_script_runner.py` 77%（462 句 / 101 缺失 / 9 未走完弧），剩余 101 缺失句中 17 句落在受限 builtins 与白名单导入段 Part 3 范围（缺失行 20 行，含多行语句与注释/空行）。
- 本轮只收受限 builtins 与白名单导入段（`_make_safe_import._safe_import` / `_safe_print` / `_import_allowed_module` / `_preload_allowed_modules`）；凭据/配置解析与网络门控段、httpx 门控替身与 `run_script`/`main` 段留待 Part 4–5。
- 本轮缺口逐项（ADR-568 轮全量报告）：
- `_make_safe_import._safe_import`（603-608）：闭包体从未被调用（`_build_safe_builtins` 只构造闭包、不执行它）。
- `_safe_print`（615-620）：整段从未被测。
- `_import_allowed_module`（659、664-665）：白名单外返回 None 分支与 ImportError 返回 None 分支从未被测。
- `_preload_allowed_modules`（675-679）：循环体从未被测。

## 决定

1. **新测试 `tests/test_adr569_src_gaps.py` +23 则**，分四组（`_safe_import` 7 则；`_safe_print` 7 则；`_import_allowed_module` 6 则；`_preload_allowed_modules` 3 则）：
- `_safe_import` ×7：白名单内精确模块导入成功、返回与 `sys.modules` 同一对象 1 则；白名单前缀 + "." 子模块放行（默认 fromlist 返回顶层包、带 fromlist 返回子模块本身，与真实 `__import__` 语义一致）1 则；白名单外模块抛 ImportError、消息含模块名与白名单提示 1 则；以白名单名为前缀但无 "." 分隔的名字（`jsonx`）同样被拒 1 则；fromlist 透传（`urllib.parse` 带 fromlist 返回子模块、不带返回顶层包）1 则；level/globals 透传（level=1 且无包上下文时真实导入抛 ImportError；level 被丢掉则成功返回、globals 被丢掉则抛 TypeError）1 则；白名单外点分路径（`os.path`）同样被拒 1 则。
- `_safe_print` ×7：多参数空格拼接、写 stderr 带 `[ott-script]` 前缀与换行 1 则；无参数只写前缀与换行 1 则；非字符串参数经 `str()` 转换 1 则；sep/end 等关键字参数被接受但不影响输出 1 则；stderr 写/刷失败（参数化 2 则）静默吞掉、不向脚本抛错；正常路径写一次精确文本、随后刷一次（记录桩断言调用序列）1 则。
- `_import_allowed_module` ×6：白名单内模块返回与 `sys.modules` 同一对象 1 则；白名单前缀 + "." 子模块返回子模块本身（fromlist 透传）1 则；白名单外模块返回 None 且不触发真实导入（`this` 不在 `sys.modules` 内）1 则；白名单内但真实导入抛 ImportError 时返回 None（`builtins.__import__` 注入只对 `"json"` 抛错的假导入）1 则；以白名单名为前缀但无 "." 分隔的名字返回 None 且不触发真实导入（导入调用记录断言）1 则；白名单外点分路径返回 None 1 则。
- `_preload_allowed_modules` ×3：预热遍历全部白名单模块、顺序为排序后顺序、每模块恰一次（排序首尾锚点用 `"Crypto"` / `"urllib.parse"` 字面值）1 则；单个模块预热抛错时不中断其余模块、不向外抛错 1 则；预热返回 None 1 则。
2. **测试夹具**：`_safe_import` 直接调用返回的闭包（绝不经 `run_script` 启动真实脚本子进程）；`_import_allowed_module` 的“白名单内但不可导入”分支经 `builtins.__import__` 注入假导入隔离（只对 `"json"` 抛 ImportError，其余名字委托真实导入，作用域仅限本则测试）；`_preload_allowed_modules` 经 monkeypatch 的记录桩观测调用序列（绝不真实预热全部模块）；字面值断言纪律（ADR-567 B5 教训：自引用恒成立）——排序首尾锚点用字面值。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr569_src_gaps.py` **23 passed**（首轮 22 通过，A2 失败 1 则：`_safe_import("json.decoder")` 默认 fromlist 返回顶层包 `json` 而非子模块——与真实 `__import__` 语义一致，是测试预期写错而非生产问题；修正预期后 23 全过；随后 ruff check/format 全过，复跑仍 23 全过）。
- 变异探针（`hidden_files/probe_adr569_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr569_src_gaps.log`）：
- 变异 **20 个：抓获 20，预期无操作 0，问题 0**。首轮抓获 17，漏网/跳过 3 处均为测试可观测性缺口或锚点不唯一（C2：白名单判定丢掉 "." 时 `__import__("jsonx")` 抛 ImportError 同样返回 None，掩盖了放行——补导入调用记录断言后抓获，同款可观测性缺口一并确认：C3/C6 的 None 断言本身已抓获对应变异；D1/D2：`for mod_name in sorted(ALLOWED_MODULES):` 在 `run_script` 内另有一处同款循环（1034 行），锚点出现 2 次被跳过——锚点加后续行（预热循环后跟 `try:`，run_script 循环后跟 `if mod_name in ("builtins",)`）唯一化后抓获），第二轮 20 全抓获。
- 全量：**9147 passed / 0 failed**（上轮 9124/0，+23 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`ott_script_runner.py` 77%→**80%**（101→84 缺失，9→8 未走完弧），Part 3 至此全部收口；`src/` 整体仍 **88%**（19780 句、2161→2144 缺失、350→349 未走完弧）。与 ADR-568 轮相比：缺失句 2161→2144（−17），恰为本轮收口的受限 builtins 与白名单导入段缺口。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_safe_import` / `_import_allowed_module` 的真实导入语义（白名单模块在真实沙箱子进程内是否可用、C 扩展 `.so` 是否加载）不在本轮断言内：本轮只断言白名单判定、参数透传与容错，真实导入由 `test_ott_script_client.py` 的子进程沙箱验收覆盖。
- `_safe_print` 的真实输出路径（沙箱子进程 stderr 是否与父进程 stdout JSON 分离）不在本轮断言内：本轮只断言写出内容与容错，真实路径由子进程沙箱验收覆盖。
- `builtins.__import__` 假注入只在 monkeypatch 作用域内生效；`sys.stderr` 假注入同款。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-568 轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 剩余 84 缺失——Part 4 凭据/配置解析与网络门控段（`_SandboxSecrets.get_secret` 712-713、`_parse_runner_config` 723-745、`_NetworkGate` 816、`_install_dns_pin` 873-875、`_make_gated_client_cls` 909-915 等）、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
