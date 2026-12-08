# ADR-537: `update_checker.py` 剩余单点盲区目标测试收口（97% → 100%）

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/backend/integration/update_checker.py` 一处剩余单点盲区目标测试收口（`tests/test_adr537_update_checker_gaps.py` 新增 9 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-536（`src/` 四处 90%+ 模块收口，其已知局限点名下一处缺口即本轮 `update_checker.py`）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-536 轮，`hidden_files/coverage_adr536_src.txt`）显示 `src/backend/integration/update_checker.py` 97%（318 句 / 120 分支），仅剩 6 处行/弧：
- `_parse_version` 短段补零（110 行）：`while len(nums) < 3` 的 `nums.append(0)` 从未走过——既有测试只喂三段完整版本号（`"1.0.0"`、`"0.9.9"`），`"1"`、`"1.2"` 这样的短段从未解析。
- `_compare_prerelease` 相等数值标识符 continue（125 行）：数值标识符相等时 `continue` 进入下一对从未走过——既有 `test_version_gt` 的 prerelease 用例（`rc.2` vs `rc.1`、`alpha` vs `alpha.1`）首对即决出大小或长度不等，从未出现“首对相等、次对决胜”的情形。
- `_compare_prerelease` 数值/字母数字分流（127 行）：`x_num != y_num` 时 `return -1 if x_num else 1` 从未走过——既有 prerelease 用例全是同类标识符比较（数值对数值、字母对字母），数值与字母数字混比从未出现。
- `_compare_prerelease` 全等返回 0（132 行）：标识符列表全等时 `return 0` 从未走过——既有测试没有两个 prerelease 完全相同的比较。
- manifest 补 hash 循环回边（268->267）：`check_for_update` 里 API 资产缺 sha256 时经 manifest 补 hash 的 `for` 循环回边从未走过——既有单资产测试（`test_api_without_sha256_completed_from_same_version_manifest`）循环只迭代一次；回边本身在字节码上分两条弧：269->267（if 体执行完回循环）与 268->267（if 条件为假回循环），后者还须一个“已有有效 sha256”的资产才走得到。
- `_remove_file` 的 OSError 吞没（492-493 行）：`except OSError: pass` 从未走过——既有下载清理测试只删普通临时文件，`unlink` 从未抛过 OSError（`missing_ok=True` 已吞掉不存在路径的 FileNotFoundError）。
- 选取理由：`update_checker.py` 是 ADR-536 已知局限点名的下一处缺口，97% 近失模块，6 处盲区全部可在进程内无网络收口（注入 fetch_json + 临时目录）；一次收口一处，`src/` 100% 模块数 +1，符合 ADR-532“多处同类缺口一轮收口”的做法。

## 决定

1. **新测试 `tests/test_adr537_update_checker_gaps.py` +9 则**，分四组：
- `_parse_version` 短段补零 ×2：
- `"1"` → `((1, 0, 0), None)`、`"1.2"` → `((1, 2, 0), None)`、`"v2"` → `((2, 0, 0), None)`（v 前缀 + 短段同样补零）；对照 `"1.2.3"` 三段完整不补零；
- 经 `_version_gt` 的同一路径：`"1" > "0.9.9"`、`"1.2" > "1.1.9"`、`"1.2"` 不大于 `"1.2.0"`。
- `_compare_prerelease` ×3：
- 相等数值标识符 continue：`["1", "2"]` vs `["1", "1"]` → `1`、反向 → `-1`；经 `_version_gt`：`"1.0.0-rc.1.2" > "1.0.0-rc.1.1"`、反向不成立；
- 数值/字母数字分流：`["1"]` vs `["alpha"]` → `-1`、反向 → `1`；经 `_version_gt`：`"1.0.0-alpha" > "1.0.0-1"`、反向不成立；
- 全等返回 0：`["rc", "1"]` vs `["rc", "1"]` → `0`、`["alpha"]` vs `["alpha"]` → `0`；`"1.0.0-rc.1"` 不大于自身。
- manifest 补 hash 循环回边 ×2：
- 两资产都缺 sha256：循环迭代两次（269->267 回边），两 hash 都从同版本 manifest 补上（`"cc"*32` / `"dd"*32`）；
- 一资产已有有效 sha256、一资产缺失：循环里 if 为假仍回到下一轮（268->267 回边），已有 hash 原样保留、缺失的补上——该则是在定向覆盖跑 99% 仍剩 268->267 后补的，第二轮定向覆盖跑即 100%。
- `_remove_file` OSError 吞没 ×2：
- 对目录调用 `_remove_file`：`unlink(missing_ok=True)` 抛 IsADirectoryError（OSError 子类），静默吞没、不抛异常、目录仍在；
- 对照：不存在的路径（`missing_ok=True`）同样静默通过。
2. **生产代码一字不动**：版本解析、prerelease 比较、hash 补齐、文件删除语义均未改；只加测试锁定。ARCHITECTURE.md 未动——`update_checker.py` 各节的事实（OTA 检查口径、版本比较口径、下载校验口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 537 行）。

## 验证

- 目标测试：`tests/test_adr537_update_checker_gaps.py` **9 passed**（首轮 8 则一次写对；定向覆盖跑发现 268->267 仍缺后补第 9 则，第二轮即 100%）。
- 覆盖率：定向覆盖跑（相关既有测试 + 本文件共 185 则）后 `update_checker.py` **100%**：318 句 / 120 分支，0 缺失、0 未走完。全量 `coverage --branch`（`hidden_files/coverage_adr537_full_run.log`，本轮全量 8141 passed）后（`hidden_files/coverage_adr537_src.txt`），该模块同样**100%**。`src/` 整体 80%（19780 句、3476 缺失 −6、5950 分支、778 未走完 −5）。
- 变异探针（`hidden_files/probe_adr537_update_checker_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr537_update_checker_gaps.log`）：
- 变异 M1：`_parse_version` 短段补零掏空→2 则失败（`nums[2]` 越界，`_parse_version` 与 `_version_gt` 各 1 则）。
- 变异 M2：`_compare_prerelease` 相等数值标识符 `continue` 改 `return 0`→1 则失败（`rc.1.2` vs `rc.1.1` 判为相等）。
- 变异 M3：数值/字母数字分流取反→1 则失败。
- 变异 M4：全等 prerelease 返回 0 改 1→1 则失败。
- 变异 M5：manifest 补 hash 改写 `""`→2 则失败（两资产补 hash 与混合 sha256 各 1 则）。
- 变异 M6：`_remove_file` 的 OSError 吞没改重抛→1 则失败（目录 unlink 抛错）。
- 6 变异全部抓获，0 预期无操作；恢复后 9 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（537 行）；编号 001–537 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr537.txt`）：**8141 passed / 0 failed**（上轮 8132/0，+9 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8141 passed，1 warning）与无覆盖跑（8141 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `268->267` 回边分两条弧的教训：单资产测试只覆盖“循环迭代一次”的情形；回边须“迭代两次”才走得到，而 if-为假回边还须一个已有有效 sha256 的资产——覆盖率的弧缺失不能只凭“多资产”一次补齐，须按弧逐条核对。本轮第 9 则即为此教训的产物。
- `_remove_file` 的 OSError 吞没只以“对目录 unlink”锁定：真实磁盘错误（如权限不足的父目录）未直接模拟；该分支的语义是“删不掉也不阻断流程”，目录形态已覆盖该语义的触发条件。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr537_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`script_safety.py` 96% 余 8 处、`typing_events.py` 94%），或收口 `load_rule` 非法 JSON traceback（ADR-524 已知局限，暂不收敛）。
