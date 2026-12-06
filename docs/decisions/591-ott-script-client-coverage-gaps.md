# ADR-591: ott_script_client.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`ott_script_client.py` 剩余单点盲区目标测试收口（`tests/test_adr591_src_gaps.py` 新增 33 则）；生产代码零改动；QML 一字未动
> 前置：ADR-590（其“下轮候选”点名 ott_script_client.py 与 hub_client.py 各 60 行缺失最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-590 轮）显示 `src/backend/integration/ott_script_client.py` 79%（282 句 / 60 缺失 / 12 未走完弧），与 hub_client.py 并列全仓缺失最多。既有测试（`tests/test_ott_script_client.py`）只覆盖了沙箱执行主干、缓存下载与回退、凭据注入主干，`get_script` 的缓存命中、`_fetch_and_cache` 的防御性 URL 校验、智能路由的成功/超限/全失败/零候选四路、缓存读写的磁盘异常、`_is_expired` 与 `_is_owner` 的磁盘/平台分支、临时目录与脚本写失败、凭据解析的三路拒绝、子进程管道/Popen/通信/stdout 解析的全部失败态从未被驱动。
- 分类结论（本轮实测）：**60 句全部可测，无平台残留**。其中三处须注意：`_fetch_and_cache` 的 URL 校验在生产流程上是防御性死代码（`get_script` 已先校验），本轮经直接调用接缝锁定（见“已知局限”）；`_is_owner` 的 Windows 分支（无 `getuid`）在 Linux 上只能用 `delattr(os, "getuid")` 模拟；`_resolve_secrets` 的超限守卫是管道死锁的唯一防线——变异探针 P17 实测：判定取反后 65,537 字节凭据写满 64 KiB 管道缓冲、无读者接应（子进程尚未启动），`os.write` 永久阻塞（见“验证”与“已知局限”）。
- 本轮缺口逐项（ADR-590 轮全量报告），按函数分组：
- `get_script`：153（缓存命中直接返回）。
- `_fetch_and_cache`：160-161（非法 URL 拒绝）。
- `_download_limited`：207（路由超限重抛）、213（全部候选失败抛 last_error / 零候选抛 ConnectError 兜底）。
- `_read_cache`：251-252（读缓存抛 OSError 返空）。
- `_write_cache`：260-261（写缓存抛 OSError 吞掉）。
- `_is_expired`：267（缓存文件缺失判过期）、269-270（stat 抛 OSError 判过期）。
- `_is_owner`：281（无 `getuid` 判属主）、284-285（stat 抛 OSError 判非属主）。
- `execute_strict`：375-377（mkdtemp 失败）、385-389（属主校验失败 / 写临时脚本失败）。
- `_resolve_secrets`：411-412（Windows 拒绝）、420-421（非法凭据名拒绝）、427-428（超限凭据拒绝）。
- `_execute_in_subprocess`：475-482（建管道失败）、495-502（Popen 启动失败）、507-508（Popen 成功后关闭读端）、514-521（communicate 超时 / OSError）、536-537（stdout 超限）、542-543（bad_json）、545（not_list）。
- 未走完弧另有 2 处：467 写循环零迭代（空串凭据）、479-480 建管道失败清理时 `os.close` 抛错。

## 决定

1. **新测试 `tests/test_adr591_src_gaps.py` +33 则**，分 22 组：
- A `get_script` 缓存命中 ×1：预写缓存后直接返回内容，`stream` 一次未调。
- B `_fetch_and_cache` 非法 URL ×1：直接调用，`file://` URL 返 None。
- C 智能路由 ×3：首候选成功记 `ok=True` 后直接返回（202-205，第二候选不尝试）；超限重抛、第二候选不尝试且不记 `ok=True`（207）；全部候选失败逐个记 `ok=False`、最终抛 `last_error`（213）；零候选抛 `ConnectError("所有候选路径均失败")`（`or` 右侧兜底）。
- D `_read_cache` 磁盘异常 ×1：缓存路径本身是目录，`read_text` 抛 `IsADirectoryError` 返 None。
- E `_write_cache` 磁盘异常 ×1：`Path.write_text` 钉成抛 `OSError`，静默吞掉、不建文件。
- F `_is_expired` ×2：文件缺失判过期；`Path.stat` 替身第一次放行（`exists()` 为真）、第二次抛错，判过期。
- G `_is_owner` ×2：`delattr(os, "getuid")` 后判属主（281）；`Path.stat` 钉成抛错判非属主（284-285）。
- H `execute_strict` 临时目录失败 ×1：`tempfile.mkdtemp` 钉成抛 `OSError` 返 None。
- I `execute_strict` 属主与写失败 ×2：`_is_owner` 钉成 False 返 None；`Path.write_text` 钉成抛错返 None；两者均用定向到 pytest `tmp_path` 的 fake `mkdtemp`，测试自行清理（生产代码此分支泄漏临时目录，见“已知局限”）。
- J `_resolve_secrets` Windows ×1：`sys.platform` 钉成 `"win32"`，声明凭据即整体失败返 None。
- K `_resolve_secrets` 非法凭据名 ×1：空串与数字键各一；store 里真实存有这两个键——守卫一旦失效就会解析成功、继续走真实子进程，测试据此抓获守卫变异。
- L `_resolve_secrets` 超限凭据 ×1：`PIPE_SECRET_MAX_BYTES + 1` 字节凭据返 None。
- M `_resolve_secrets` 无 token store ×1：未注入 store、声明凭据即整体失败（415-416）。
- N `_execute_in_subprocess` 管道失败 ×3：`os.pipe` 直接抛错返 None；第二条凭据建管道失败、清理循环关掉已建读端（477-480）；清理时 `os.close` 抛错也被吞掉（479-480）。
- O Popen 启动失败 ×3：`Popen` 抛 `OSError`、清理循环关掉读端（`fstat` 断言已关闭）；`Popen` 抛 `ValueError` 同款返 None；清理时 `os.close` 抛错也被吞掉（499-500）。
- P Popen 成功后关闭读端 ×2：`_FakePopen` 返单条 entry，断言 `pass_fds` 非空、stdin 配置含凭据 fd 映射、父进程读端已关闭；关闭时 `os.close` 抛错也被吞掉、仍正常返回条目（507-508）。
- Q communicate 超时 ×1：`TimeoutExpired` 后 `kill()` 被调、`communicate` 共两次、返 None。
- R communicate OSError ×1：返 None。
- S stdout 超限 ×1：`STDOUT_MAX_BYTES + 1` 字符返 None。
- T bad_json ×1：非法 JSON 返 None。
- U not_list ×1：合法 JSON 但非列表返 None。
- V 空串凭据 ×1：写循环零次迭代即退出（467 未走弧），仍正常返回条目。
2. **测试夹具**：`_FakeTokenStore`（内存 token store）、`_FakeRouter`（固定候选顺序 + 记录选路结果）、`_FakePopen`（不启动真子进程，按预设剧本应答 `communicate` / `kill` / `returncode`）、`_write_cached_script`（复用 `test_ott_script_client.py` 同款预写缓存）、`_fake_mkdtemp_under`（mkdtemp 定向到 pytest `tmp_path`）；`os.pipe` / `os.close` / `Path.stat` / `Path.write_text` / `tempfile.mkdtemp` / `sys.platform` / 模块级 `_is_owner` 均经 `monkeypatch` 接缝注入，测试后自动恢复。
3. **覆盖率**：`ott_script_client.py` 79%→100%（282 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 33 passed（0.48s；`test_ott_script_client.py` 既有 68 则同跑 101 passed）。
- ruff check 与 format --check 全过（首版 unused import `SCRIPT_MAX_BYTES` 已删）。
- 变异探针 `hidden_files/probe_adr591_src_gaps.py`：28 个，抓获 28，预期无操作 0，问题 0（日志 `hidden_files/probe_adr591_src_gaps.log`）。其中 P17（超限判定 `>` 改 `<`）无法在 60s 内跑完：测试进程在 `os.write` 上永久阻塞——65,537 字节凭据写满 64 KiB 管道缓冲、无读者接应，探针以超时记为抓获；探针已改为单变异上限 60s、超时即抓获、日志落盘不依赖正常收尾。
- 全量（覆盖跑，645.83s）：10226 passed / 0 failed / 1 warning（上轮 10193，+33 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：ott_script_client.py 79%→100%（282→0 缺失、12→0 未走完弧）；src/ 整体 97%（558→498 缺失、136→124 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-590 轮相同；中途两次运行曾各报 1 个“AGENTS 缺少权威矩阵”为既有脚本竞态——`cat | grep -q` 在 `pipefail` 下 SIGPIPE 导致时有时无，AGENTS.md 本轮未动，与本次改动无关）。

## 已知局限

- `execute_strict` 的两个提前 return 在清理 `try/finally` 之外，临时目录泄漏：属主校验失败（385-386）与写临时脚本失败（387-389）直接 `return None`，`shutil.rmtree(tmp_dir)` 走不到。变异探针 P14 轮实测泄漏 14 个 `/tmp/ott-sandbox-*` 目录（已手工清理）。测试侧用 fake `mkdtemp` 定向到 pytest `tmp_path` 并自行清理，不把泄漏带出测试。生产修复（把建目录/写文件包进 `try/finally` 或改用 `TemporaryDirectory`）留给后续轮次，本轮不动生产代码。
- P17 变异揭示的管道死锁是真实 hazard，不是测试伪影：`_resolve_secrets` 的超限守卫（`PIPE_SECRET_MAX_BYTES` = 64 KiB）是唯一防线——一旦放行超限凭据，`os.write` 在子进程启动前写满管道缓冲即永久阻塞，整个 `execute_strict` 挂死、无超时兜底（`SCRIPT_EXEC_TIMEOUT_S` 只管 `communicate`）。本轮只以测试锁死守卫语义，不改实现；若将来要放宽上限，必须先改写循环为“先建子进程再写”或改走临时文件。
- `_fetch_and_cache` 的 URL 校验（160-161）是防御性死代码：生产流程上 `get_script` 已先校验，`_fetch_and_cache` 的同款校验只在直接调用时到达；本轮经直接调用接缝锁定“一旦走到就拒绝”，不是真实调用路径的覆盖。
- `_is_owner` 的 Windows 分支（281）用 `delattr(os, "getuid")` 模拟：锁定的是“无 `getuid` 即放行”的契约，不是真实 Windows 行为；`Path.stat` / `Path.write_text` / `os.pipe` / `os.close` / `tempfile.mkdtemp` / `sys.platform` 的故障注入同款——锁定接缝语义，不覆盖真实磁盘/平台故障时序。
- 各测试只锁 `ott_script_client.py` 的分支逻辑，不覆盖真实子进程调度时序、真实网络延迟、QML 侧脚本源的实际渲染；`ScriptCache` 与 `ScriptSandbox` 的并发竞态（多线程同写缓存）不在本文件口径内。
- 下轮候选：按全量覆盖报告 src/ 缺失最多的模块另行点名（ADR-591 轮：hub_client.py 60 行缺失最多）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：`ott_script_client.py` 的 60 行缺失全部是“从未被驱动的分支”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 探针 28 个全部抓获、无预期无操作：每一处变异都改变了可观测行为（返回值、选路记录、fd 关闭状态、kill 调用、错误文案、是否挂死），测试逐一锁定；P17 的超时抓获是探针纪律的一次升级（超时即抓获、单变异 60s 上限、日志落盘不依赖正常收尾），已写入探针文件头。
- 临时目录泄漏（属主/写失败两分支）本轮只记录、不修：修法要动 `execute_strict` 的控制流（生产代码改动），按本轮“只加测试”的收口口径留给后续轮次；测试侧已用 fake `mkdtemp` 隔离，不把泄漏带进套件。
