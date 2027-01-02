# ADR-542: ott_sdk 四处 90%+ 叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：ott_sdk 四处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr542_ott_sdk_gaps.py` 新增 13 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-541（五处叶模块收口，其已知局限点名下一处缺口即本轮四处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-541 轮，`hidden_files/coverage_adr541_src.txt`）显示 `src/` 整体 80%（19780 句、3446 缺失、5950 分支、751 未走完），其中 ott_sdk 四处 90%+ 叶模块各剩 1-4 处行缺失：
- `dsl_value.py` 98%（80 句 / 32 分支）：`value_bytes` 里 `json.dumps` 抛错的 `return 0`（54-55 行）未走过——既有测试只覆盖 str/bytes/int/list/dict 的可序列化估算，序列化失败计 0 的语义从未验证。
- `script_download.py` 97%（52 句 / 18 分支）：`validate_script_url` 里 `urlparse` 抛错的 `return False`（56-57 行）未走过——既有测试只覆盖非字符串/空白、非法 scheme、无 host、localhost、域名放行与各类 IP 拦截，解析本身抛错的拒绝语义从未验证。
- `pinning.py` 93%（60 句 / 30 分支）：`_raw_parts` 非字符串/空串的 `return None`（68 行）、`urlparse` 抛错的 `return None`（71-72 行）、`pinned_manifest_url` 里第二次 `urlparse` 抛错的 `return None`（106-107 行）未走过——既有测试只覆盖合法 raw URL 的 ref 提取/替换与各类非法 ref，空串/非字符串输入与解析抛错的口径从未验证。
- `url.py` 92%（134 句 / 44 分支）：`classify_url` 里 `urlparse` 抛错（81-82 行）与 host 为空（96 行）、`prepare_pin` 里 `urlparse` 抛错（220-221 行）、`build_pinned_url` 里非字符串/空白（251 行）、`urlparse` 抛错（254-255 行）、端口越界（271-272 行）、`dns_failure_host` 里 `urlparse` 抛错（323-324 行）未走过——既有测试只覆盖 scheme/端口/host 形态、localhost 与字面量 IP 拦截、pin 构造的正常路径，解析抛错与 host/端口防卫分支从未验证。
- 选取理由：四处均为 90%+ 近失叶模块，每处缺口都是解析防卫/回退语义盲区——序列化失败计 0、非法 URL 解析即拒绝、空串/非字符串输入返回空、host 为空拒绝、越界端口拒绝，全部可在进程内无网络收口；一次收口四处，`src/` 100% 模块数 +3（pinning 剩 106-107 两行不可达防卫，见“已知局限”），符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr542_ott_sdk_gaps.py` +13 则**，分四组：
- DSL 值字节估算 ×2：
- 不可序列化 list（`[object()]`，`json.dumps` 抛 TypeError）→ `value_bytes` 为 0（54-55 行）。
- 自引用 list（`json.dumps` 抛 ValueError，循环引用）→ `value_bytes` 为 0（54-55 行，另一异常类型）。
- 脚本下载 URL 校验 ×1：
- 非法 IPv6 URL（`"http://[::1"`，`urlparse` 抛 ValueError）→ `validate_script_url` 为 False（56-57 行）。
- 钉扎 URL 解析 ×3：
- 空串与非字符串输入 → `extract_repo_ref` 为 `""`（68 行）。
- 非法 IPv6 URL → `extract_repo_ref` 为 `""`（71-72 行）。
- 空串 URL → `pinned_manifest_url` 为 None（68 行经 `_raw_parts` 返回 None 再走 103 行）。
- 规则请求 URL 纯段 ×7：
- 非法 IPv6 URL → `classify_url` 为 rejected（81-82 行）。
- host 为空（`"http:///path"`）→ `classify_url` 为 rejected（96 行）。
- 非法 IPv6 URL → `prepare_pin` 为 rejected（220-221 行）。
- 非字符串/空白输入 → `build_pinned_url` 为 rejected（251 行）。
- 非法 IPv6 URL → `build_pinned_url` 为 rejected（254-255 行）。
- 越界端口（`"http://example.com:99999/"`，`parsed.port` 抛 ValueError）→ `build_pinned_url` 为 rejected（271-272 行；解析结果用公网 IP `93.184.216.34`，先过 `dns_results_allowed` 才走到端口读取）。
- 非法 IPv6 URL → `dns_failure_host` 为 None（323-324 行）。
2. **生产代码一字不动**：四处防卫/回退语义（序列化失败计 0、解析抛错即拒绝、空串/非字符串返回空、host 为空拒绝、越界端口拒绝）均未改；只加测试锁定。ARCHITECTURE.md 未动——四模块的事实（DSL 值估算口径、脚本 URL 校验口径、钉扎 URL 口径、规则请求 URL 口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 542 行）。

## 验证

- 目标测试：`tests/test_adr542_ott_sdk_gaps.py` **13 passed**（一次写对；`ruff format` 修了一处格式后复核 13 passed）。
- 覆盖率：定向覆盖跑（92 则：新测试 + 四模块既有测试文件）后三模块**全部 100%**：dsl_value.py 80 句 / 32 分支、script_download.py 52 句 / 18 分支、url.py 134 句 / 44 分支，0 缺失、0 未走完；pinning.py 98%（60 句 / 30 分支，仅剩 106-107 两行——见“已知局限”）；全量 `coverage --branch`（`hidden_files/coverage_adr542_full_run.log`，8197 passed / 2 failed）后四模块同样结果，`src/` 整体 80%（19780 句、3427 缺失 −19、5950 分支、748 未走完 −3，见 `hidden_files/coverage_adr542_src.txt`）。
- 环境插曲：全量覆盖跑的 2 failed 均为 `tests/test_adr480_adr_index_generator.py` 的索引现势性测试（`test_generator_derives_repo_from_own_location`、`test_real_repo_index_is_current`）——本轮 ADR-542 文档文件已落盘、索引尚未 `--apply`（541 行对 542 文件），与 ADR-521 同款中间态；`regen --apply` 后单跑该文件 10 passed，无覆盖全量随即干净（8199/0）。
- 变异探针（`hidden_files/probe_adr542_ott_sdk_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr542_ott_sdk_gaps.log`）：
- 变异 M1：`value_bytes` 的 `except (TypeError, ValueError): return 0` 改 `return -1`→2 则失败。
- 变异 M2：`validate_script_url` 的 `except (ValueError, OSError): return False` 改 `return True`→1 则失败。
- 变异 M3：`_raw_parts` 的非字符串/空串守卫改 `return []`→2 则失败（空串输入的两个测试均走 `parts[2]` 抛 IndexError）。
- 变异 M4：`_raw_parts` 的 `except (ValueError, OSError): return None` 改 `return []`→1 则失败（同款 IndexError）。
- 变异 M5：`pinned_manifest_url` 的第二次 `urlparse` 守卫改 `return "MUTATED"`→**预期无操作**（13 全过）：同一 URL 已在 `_raw_parts` 解析成功，确定性解析不可能二次抛错，守卫是纵深防御（与 ADR-536 M3、ADR-541 M2 同款）。
- 变异 M6：`classify_url` 的 `except (ValueError, OSError): return _REJECTED` 改返回 domain→1 则失败。
- 变异 M7：`classify_url` 的 `if not hostname` 改 `if False`→1 则失败（None 上 `%` 检查抛 TypeError）。
- 变异 M8：`prepare_pin` 的 `except (ValueError, OSError): return PinPlan(kind="rejected")` 改 resolve→1 则失败。
- 变异 M9：`build_pinned_url` 的非字符串/空白守卫改 unchanged→1 则失败。
- 变异 M10：`build_pinned_url` 的 `except (ValueError, OSError): return PinOutcome(kind="rejected")` 改 unchanged→1 则失败。
- 变异 M11：`build_pinned_url` 的端口 `except ValueError: return PinOutcome(kind="rejected")` 改 `port = 80`→1 则失败（走 pin 分支）。
- 变异 M12：`dns_failure_host` 的 `except (ValueError, OSError): return None` 改 `return "MUTATED"`→1 则失败。
- 12 变异 11 抓获、1 预期无操作（M5）；恢复后 13 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过（`ruff format` 修了一处格式后复核 13 passed）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（542 行）；编号 001–542 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr542.txt`）：**8199 passed / 0 failed**（上轮 8186/0，+13 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8197 passed + 2 索引中间态失败，见上“环境插曲”，已修复）与无覆盖跑（8199 passed，1 warning）结果一致，唯一 warning 为既有 tarfile DeprecationWarning，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `pinned_manifest_url` 106-107 行不可达：该函数先调 `_raw_parts(url)`（内含一次 `urlparse(url)`），只有解析成功才走到第二次 `urlparse(url)`；同一输入、同一函数、确定性解析，第二次不可能抛错。守卫是纵深防御（防后人重构时调换顺序或改 `_raw_parts` 口径后静默漏判），变异探针 M5 已证实掏空后行为不变；本轮不删该守卫、不改生产代码。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr542_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
- M3 一变抓 2 则：空串输入的两个测试（`extract_repo_ref` 与 `pinned_manifest_url`）同走 `_raw_parts` 68 行守卫，属同一防卫点的双重锁定，不是误报。
