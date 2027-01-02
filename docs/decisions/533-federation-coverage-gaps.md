# ADR-533: OTT 联邦纯核心剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/ott_sdk/federation.py` 剩余分支盲区目标测试收口（`tests/test_adr533_federation_coverage_gaps.py` 新增 11 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-532（`scripts/` 八脚本分支覆盖率全部 100%，其已知局限点名“下一处缺口须以 `coverage --branch` 实测 `src/` 下其余模块”）；ADR-519（脚本目标测试收口的模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-532 后的首测，`hidden_files/coverage_adr533_src.txt`）显示 `src/` 整体 80%（19780 句、3499 句缺失、5950 分支、800 处分支未走完）；`src/backend/ott_sdk/federation.py`（282 句、138 分支）仅剩最后 2 处未走完，99%：
- 部分分支 263->265：`normalize_bridge_response` 里 `if len(encoded) > max_content_bytes:` 的 False 分支（内容在上限内、无需截断）从未走过——既有调用要么不限（`max_content_bytes=0`，跳过整个 `if max_content_bytes:` 块），要么内容必超限（`test_ott_sdk_federation.py` 的 `"a中b"` 5 字节 / 上限 4；`test_ott_bridge_federation.py` 的 `"甲乙丙丁"` 12 字节 / 上限 8）。上限恰好等于内容字节数、内容短于上限这两种边界从未被锁定。
- 缺失行 530：`manifest_source_authorities` 里 `if not isinstance(source, dict): continue` 的 `continue` 从未执行——既有 manifest 测试的 `sources` 全是 dict，畸形元素（字符串 / None / 数字 / 列表）与 `sources` 本身不是 list 时的防御口径无人锁定。`coverage json` 核对：`missing_lines: [530]`、`num_partial_branches: 2`（第二处即 529->530，目标行 530 本身缺失故报告只列行号）。
- 选取理由：联邦纯核心是 OTT 去中心化文本源的决策中枢（版本协商、桥接归一化、authority 收集均在此），282 句 / 138 分支是 90%+ 近失模块中体量最大的一处；两处盲区均为纯函数边界、可在进程内无网络无 Qt 收口，符合“生产代码一字未动、只加测试锁定”的收口模式。

## 决定

1. **新测试 `tests/test_adr533_federation_coverage_gaps.py` +11 则**，分两组：
- 桥接截断边界 ×7（`normalize_bridge_response`）：
- 上限恰好等于内容字节数（`"a中"` 4 字节 / 上限 4）：不截断，hash 与 char_count 按原文算；
- 内容短于上限（`"a中b"` 5 字节 / 上限 6）：同样走 False 分支，原文保留；
- 超限 1 字节纯 ASCII（`"abcde"` / 上限 4 → `"abcd"`）：截到上限整字节，hash 按截断后内容算；
- 多字节字符跨边界（`"a中b"` / 上限 2 切到 `"中"` 首字节）：`errors="ignore"` 丢弃半个字符，结果 `"a"`，不产出乱码；
- 上限小于首字符字节数（`"中"` / 上限 1）：截断后 content 为空串——函数不对截断结果再做空内容检查，条目仍产出（只锁定现状，不“修正”为丢弃，见“已知局限”）；
- entries 列表形态：超限项截断、未超限项原样，顺序不变；preview 缺省回退取截断后 content；
- 长内容截断后 preview：preview 缺省仍为截断后 content 的前 80 字符（不是原文前 80 字符）；显式 preview 与显式 entry_id 不受截断影响。
- manifest 非 dict 源 ×4（`manifest_source_authorities`）：
- sources 混入字符串 / None / 数字 / 列表：逐一跳过，其余四类源按顺序收集（空 url script 回退 `"script"`、空 endpoint bridge 回退 `"bridge"`）；
- sources 全是非 dict：全部跳过，返回 `[]`（不是抛错）；
- sources 本身不是 list（如误传字符串 `"abc"`）：逐字符迭代、逐一跳过，返回 `[]`；
- manifest 缺 sources 键：`get` 默认 `[]`，循环不执行，返回 `[]`。
2. **生产代码一字不动**：`federation.py` 的归一化、截断、authority 收集均未改；只加测试锁定。ARCHITECTURE.md 未动——联邦纯核心各节的事实（桥接归一化口径、manifest authority 收集口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 533 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr533_federation_coverage_gaps.py`（新） | 11 则：桥接截断边界×7、manifest 非 dict 源×4 |
| `docs/decisions/533-federation-coverage-gaps.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 533 行） |

## 验证

- 目标测试：`tests/test_adr533_federation_coverage_gaps.py` **11 passed**（`ruff format` 重排后重过）。
- 覆盖率：联邦相关测试文件合跑（21 文件、161 则）+ `coverage --branch --source=src/backend/ott_sdk` 后（`hidden_files/coverage_adr533_federation.txt`），`federation.py` **100%**（282 句、0 缺失、138 分支、0 未走完）。全量 `coverage --branch --source=src`（`hidden_files/coverage_adr533_src.txt`，8070 passed）是收口前的实测基线，供下轮继续找缺口。
- 变异探针（`hidden_files/probe_adr533_federation_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr533_federation_gaps.log`）：
- 变异 M1：截断切片 `[:max_content_bytes]`→`[:max_content_bytes - 1]`→3 则失败（超限 ASCII、列表形态、长内容 preview）。
- 变异 M2：解码 `errors="ignore"`→`errors="strict"`→2 则失败（跨边界字符、上限小于首字符：抛 `UnicodeDecodeError`）。
- 变异 M3：截断切片 `[:max_content_bytes]`→`[:max_content_bytes + 1]`→2 则失败（超限 ASCII、列表形态）。
- 变异 M4：删 `if not isinstance(source, dict): continue` 守卫→3 则失败（混合源、全非 dict、sources 非 list）。
- 4 变异全 OK；恢复后 11 全过。探针局限（已核实、非探针 bug）：`>`→`>=` 是无操作变异——上限等于内容字节数时切片 `[:max]` 本身就是恒等，任何测试都抓不到；恰好等于 / 短于上限两则因此是覆盖率驱动的测试（分支弧 263->265 靠它们走通），其回归价值是锁定“上限内原文保留”的文档化边界语义，见“已知局限”。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过（format 初版 1 处需重排，已格式化后复测通过）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（533 行）；编号 001–533 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr533.txt`）：**8081 passed / 0 failed**（上轮 8070/0，+11 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 截断后 content 为空串的条目仍产出（`"中"` / 上限 1）：`normalize_bridge_response` 只在截断前检查空内容，截断结果不再复查。这是现状口径（调用方 `_BridgeClient` 侧 `max_content_bytes` 恒为配置值、真实桥接内容远大于 1 字节，实际上到不了该分支），本轮只锁定、不“修正”——改动会改变条目产出语义，超出覆盖率收口范围。
- 上限内两则（恰好等于 / 短于上限）是覆盖率驱动的测试：`>`→`>=` 变异在输出上恒等（见“验证”探针局限），其分支弧靠覆盖率实测走通、非变异抓取。
- `src/` 其余模块仍有缺口（整体 80%，`hidden_files/coverage_adr533_src.txt`）：下一处缺口须以该实测表再选（如 `ott_sdk/pipeline.py` 99% 缺 152-153 行、`domain/services/char_stats_sync.py` 99% 缺 164 行、`workers/base_worker.py` 99% 仅剩 112->exit 一处分支），或收口 `load_rule` 非法 JSON traceback（ADR-524 已知局限，暂不收敛）。
