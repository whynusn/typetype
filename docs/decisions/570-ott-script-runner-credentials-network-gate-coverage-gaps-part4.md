# ADR-570: ott_script_runner 凭据/配置解析与网络门控段剩余单点盲区目标测试收口（Part 4）

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_script_runner.py`（OTT 脚本沙箱子进程入口）凭据/配置解析与网络门控段 Part 4 剩余单点盲区目标测试收口（`tests/test_adr570_src_gaps.py` 新增 27 则）+ 附带生产修复一处（重定向 hop 白名单绕过）；QML 一字未动
> 前置：ADR-569（其“下轮候选”点名 `ott_script_runner.py`（84 缺失）Part 4 凭据/配置解析与网络门控段；本轮收口其中该段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-569 轮，`hidden_files/coverage_adr569_src.txt`）显示 `src/` 整体 88%（19780 句、2144 缺失、349 未走完弧），其中 `integration/ott_script_runner.py` 80%（462 句 / 84 缺失 / 8 未走完弧），剩余 84 缺失句中 43 句落在凭据/配置解析与网络门控段 Part 4 范围（含 `try:`/`except:` 行按句计数）。
- 本轮只收凭据/配置解析与网络门控段（`_SandboxSecrets.get_secret` 关闭失败分支 / `_parse_runner_config` 整段 / `_NetworkGate.__init__` 非字符串条目分支 / `_install_dns_pin` / `_GatedClient.__init__` + `send` + `_send_single_request` / `_make_module_fn` / `_make_request_fn` / `_make_stream_fn`）；`run_script`/`main` 段（1021–1122）留待 Part 5。
- 本轮缺口逐项（ADR-569 轮全量报告）：
- `_SandboxSecrets.get_secret`（712-713）：`finally` 内 `os.close(fd)` 抛 `OSError` 的吞错分支从未被测。
- `_parse_runner_config`（723-745）：整段从未被测（空输入早退、非法 JSON、非 dict、secrets 映射逐项校验、allowlist 过滤）。
- `_NetworkGate.__init__`（816）：非字符串条目 `continue` 分支从未被测。
- `_install_dns_pin`（873-875）：整段从未被测。
- `_GatedClient.__init__`（909-915）：proxy/mounts 拒绝、`trust_env` 强制 False、`super().__init__` 与 `_sandbox_gate` 挂载从未被测。
- `_GatedClient.send`（920-923）：整段从未被测。
- `_make_module_fn._fn`（932-934）/ `_make_request_fn._request`（942-944）/ `_make_stream_fn._stream`（955-961）：三段闭包体从未被测。

## 决定

1. **新测试 `tests/test_adr570_src_gaps.py` +27 则**，分八组（`get_secret` 1 则；`_parse_runner_config` 9 则；`_NetworkGate.__init__` 1 则；`_install_dns_pin` 2 则；`_GatedClient` 8 则；`_make_module_fn` 2 则；`_make_request_fn` 2 则；`_make_stream_fn` 2 则）：
- `get_secret` ×1：fd 关闭抛 OSError 时仍返回凭据值、不向外抛错（A1）。
- `_parse_runner_config` ×9：空串/纯空白 → 双空 1 则；非法 JSON → 双空 1 则；非 dict JSON（数组/数字/字符串）→ 双空 1 则；合法 secrets 映射逐项落袋 1 则；fd 非 int / spec 非 dict / 缺 fd 的条目丢弃、合法条目保留 1 则；secrets 非 dict 整段忽略 1 则；allowlist 只保留非空字符串条目、原样保留 1 则；allowlist 非 list 忽略 1 则；两段同解析 + 两键缺失双空 1 则。
- `_NetworkGate.__init__` ×1：非字符串条目跳过、其余条目照常生效（C1）。
- `_install_dns_pin` ×2：记录桩 getaddrinfo 隔离——安装后被包装、私网结果被剔除、原函数被委托 1 则；对真实 socket.getaddrinfo 安装即替换、事后恢复 1 则。
- `_GatedClient` ×8：proxy 构造参数被拒 1 则；mounts 构造参数被拒 1 则；trust_env=True 也被强制 False 且 `_sandbox_gate` 挂上 gate 1 则；默认 trust_env 即 False 1 则；白名单内 URL 经 send 放行、返回 MockTransport 响应 1 则；白名单外 URL 经 send 拒绝、transport 一次也不被调用 1 则；重定向 hop 到白名单外域名同样被拒（回归 E7）1 则；重定向 hop 到白名单内域名照常跟随 1 则。
- `_make_module_fn` ×2：verify 等构造参数进 Client、请求参数留给 get 1 则；四个构造参数全进 Client 1 则。
- `_make_request_fn` ×2：方法与 URL 透传、构造参数剥离 1 则；无构造参数时 Client 空参构造、请求参数全透传 1 则。
- `_make_stream_fn` ×2：yield 流响应、退出时关 Client 1 则；with 体内抛错时 finally 仍关 Client 1 则。
2. **附带生产修复（本轮测试暴露，非测试预期写错）**：`_GatedClient.send` 注释声称“重定向递归（_send_handling_redirects → self.send）每个跳转 hop 都重新校验 Location URL”，实测 httpx 0.28.1（锁定版，`pyproject.toml: httpx>=0.28.1`）的 `_send_handling_redirects` 直接调 `_send_single_request`，不经过 `self.send`——`follow_redirects=True` 时白名单外 Location 会被跟随，白名单可被重定向绕过（被允许的源站 302 到任意域名即可）。修复：在 `_GatedClient` 上覆盖 `_send_single_request`（每一次真实发包的必经点，含重定向/auth 重试的每一跳），先 `gate.check` 再发包；`send` 的卡保留作快失败，两道检查幂等；`send` 的过时注释同步修正。E7 为该绕过的回归测试，E8 锁定同域跳转不断链。
3. **测试夹具**：`get_secret` 关闭失败经 `os.close` 假注入隔离（作用域仅限本则测试，事后用保存的真 close 关 fd）；`_parse_runner_config` 是纯函数直接调用；`_install_dns_pin` 经记录桩 getaddrinfo 隔离，事后恢复原函数；`_GatedClient.send` 经 httpx.MockTransport 隔离，绝不真实联网；三段模块级函数包装经自造假 Client 类隔离，绝不真实建 httpx.Client；字面值断言纪律（ADR-567 B5 教训：自引用恒成立）——期望值一律用字面值。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr570_src_gaps.py` **27 passed**（首轮即 27 全过；随后 ruff check 全过，ruff format 修后复跑仍 27 全过）。
- 变异探针（`hidden_files/probe_adr570_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr570_src_gaps.log`）：
- 变异 **25 个：抓获 24，预期无操作 1，问题 0**。唯一预期无操作是 E4：`send` 的 `gate.check` 是 `_send_single_request` choke 点检查的快失败副本——删掉它不改变任何可观测行为（白名单外请求仍在 `_send_single_request` 被拒，同一异常、同一审计行；只差在 `Client._state` 已置 OPENED 与 `_set_timeout` 已跑），两道检查刻意保留（快失败 + 纵深防御）。E6 直接证明只靠 `send` 挡不住跳转：删掉 `_send_single_request` 的检查后 E7 不再抛错、拿到 200。
- 全量：**9174 passed / 0 failed**（上轮 9147/0，+27 恰为新增测试），compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`ott_script_runner.py` 80%→**90%**（84→41 缺失，8→7 未走完弧；语句 462→465，新增 `_send_single_request` 3 句全覆盖），Part 4 至此全部收口；`src/` 整体仍 **88%**（19783 句、2144→2101 缺失、349→348 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_send_single_request` 覆盖依赖 httpx 私有方法名：锁定版 0.28.1 实测为每一次真实发包的必经点；若未来 httpx 改名/改道该内部方法，E7（重定向 hop 被拒）会在升级时直接失败报警，不会静默放行——但须以测试失败为信号重新核对 choke 点，不可只改测试放行。
- `send` 的 `gate.check` 与 `_send_single_request` 的 `gate.check` 是重复检查：首跳被查两次（幂等、无副作用，审计行只在拒绝时写一次——放行不写审计）。
- `_install_dns_pin` 的真实解析路径（白名单域名解析出私网地址时是否真被剔除）不在本轮断言内：本轮只断言包装安装与委托过滤，真实路径由 `_make_pinned_getaddrinfo` 的既有测试与子进程沙箱验收覆盖。
- `get_secret` 的真实 fd 读取路径（父进程一次性 fd → 子进程取值）不在本轮断言内：本轮只断言关闭失败吞错，真实路径由 `test_ott_script_client.py` 的子进程沙箱验收覆盖。
- `os.close` / `socket.getaddrinfo` 假注入只在 monkeypatch 作用域内生效；事后均恢复原函数。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-570 轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 剩余 41 缺失——Part 5 `run_script`/`main` 段（1033–1134，含双沙箱不可用拒绝、DNS pin 安装条件、secrets 注入条件、预导入循环、httpx 替身替换、读脚本/编译失败、fetch_entries 缺失/非列表、main 全段与 `__main__` 行）、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
