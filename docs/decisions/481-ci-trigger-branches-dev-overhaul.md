# ADR-481: CI 触发分支扩展到 dev/overhaul

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：`.github/workflows/ci.yml` 与 `.github/workflows/multi-platform-tests.yml` 的 push / pull_request 触发分支由 `[ main, develop ]` 扩到 `[ main, develop, dev/overhaul ]` + 新测试 `tests/test_adr481_ci_trigger_branches.py` + `docs/ARCHITECTURE.md` 与 `AGENTS.md` 的 CI 触发范围同步
> 前置：ADR-479（索引口径收口）；ADR-480（生成器入仓 + CI `docs-index` 门禁；遗留：CI 只在 push 到 main/develop、PR 到 main/develop 时跑，`dev/overhaul` 开发分支上的提交不触发 CI，改触发分支是另一个决策）。本轮就是那个另起的决策。

## 背景

ADR-480 把 ADR 索引的机械门禁接进 CI（`ci.yml` 的 `docs-index` job），但留了一项明确遗留：触发分支只含 main/develop，`dev/overhaul` 不触发。实地核对后，问题比遗留写得更严重：

- **全部工作都落在不触发 CI 的分支上**：`dev/overhaul` 是唯一开发分支（`git branch -a`：本地只有 `dev/overhaul` 与 `main`，远端只有 `origin/main`）；自 2026-10-24 以来全部提交都在 `dev/overhaul`，CI 对这些提交一次也没跑过。
- **`develop` 分支根本不存在**：本地、远端都没有 `develop` 分支，触发列表里的 `develop` 是死条目——也就是说，CI 今天实际上只在 `main` 上跑，而 `main` 按硬约束绝不动（除发布外无人提交）。`docs-index` 门禁在 CI 里是摆设，全靠本地 `verify-framework.sh` 与提交前的 `--check` 兜底。
- **同款覆盖不止 docs-index**：`ci.yml` 的 lint / format-check / config-python314 与 `multi-platform-tests.yml` 的 Linux/Windows 全量测试，触发范围与 `docs-index` 完全相同——同样在开发分支上从不跑。

## 实测发现：改前先证明门禁确实没跑过

- `git branch -a`：`dev/overhaul`、main、`remotes/origin/main`，无 `develop`、无 `dev/*` 其他分支。
- 改前 `ci.yml` / `multi-platform-tests.yml` 的 `on.push.branches` 与 `on.pull_request.branches` 均为 `[ main, develop ]`（YAML 解析 + 触发模拟复现：push 到 `dev/overhaul` 不触发，见 `tests/test_adr481_ci_trigger_branches.py` 改前红测 7 项）。
- 费用核查：typetype 是公开仓（`whynusn/typetype`，已有公开 fork），GitHub Actions 对公开仓免费；本轮不引入任何付费服务，零服务器铁律不受影响。

## 决定

1. **`ci.yml` 与 `multi-platform-tests.yml` 的 push / pull_request 触发分支都扩到 `[ main, develop, dev/overhaul ]`**。写死分支名，不用 `dev/**` 通配——本仓只有一个开发分支，显式列表与既有写法一致；将来新增开发分支时再另议（通配会把实验分支也拉进 CI，是另一个决策）。
2. **`develop` 原样保留**：它今天不存在，但触发列表里的死条目无害、删它是不相干的清理；将来建 `develop` 分支时无需再改触发配置。本轮只加 `dev/overhaul`，最小 diff。
3. **`build-release.yml` 不动**：它只由 `v*` tag 触发（发布流），与 CI 门禁无关；改它是不相干的范围扩张。
4. **文档同步**：`docs/ARCHITECTURE.md` 的“ADR 索引生成器”一节 CI 门禁行与“注意”段按新触发范围改写（旧文“开发分支上的提交不触发 CI”已成假话）；`AGENTS.md` §7 CI 对齐表补两行的触发分支。改触发不改文档会让文档说谎。
5. **不改 job 内容**：四个 ci job（config-python314 / lint / format-check / docs-index）与两个多平台 job（test-linux / test-windows）一个不少、一行不改；本轮只改 `on:`，不碰任何 job 的步骤与命令。

## 改动清单

| 文件 | 改动 |
|:---|---|
| `.github/workflows/ci.yml` | push / pull_request 触发分支加 `dev/overhaul` |
| `.github/workflows/multi-platform-tests.yml` | push / pull_request 触发分支加 `dev/overhaul` |
| `tests/test_adr481_ci_trigger_branches.py`（新） | 10 则静态契约测试（不启动 Qt）：两 workflow 触发分支列表、push/PR 到 dev/overhaul 触发、到 `feature/x`/`dev/other` 不触发、job 集合不变、build-release 仍 tag-only、ARCHITECTURE 已同步新范围 |
| `docs/decisions/481-ci-trigger-branches-dev-overhaul.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 481 行） |
| `docs/ARCHITECTURE.md` | “ADR 索引生成器”一节：CI 门禁行 + 注意段按新触发范围改写 |
| `AGENTS.md` §7 | CI 对齐表两行补触发分支 |

## 验证

- 目标测试：`tests/test_adr481_ci_trigger_branches.py` **10 passed**（改前红测 7 项：两 workflow 的触发列表、push 触发、PR 触发、ARCHITECTURE 同步；改后全绿）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（481 行，0 行差异；编号 001–481 连续；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12）：全仓过。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr481.txt`）：**6618 passed / 0 failed**（仓内 `.venv` pytest 9.0.3；上轮 6608/0，+10 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 截图

- 本阶段无界面变化（只改 CI 触发分支、加测试与文档，产品 QML 一字未动），无截图。

## 已知局限与遗留

- CI 实际跑起来才能证明触发生效：`dev/overhaul` 是本地开发分支、尚未推送到远端（推送仍待用户确认 GitHub App Configure 页含 whynusn/typetype），推送后第一次 push 到远端 `dev/overhaul` 时 CI 是否跑、是否全绿，需在推送后复核；若 CI 报红，按 CI 日志修，不在本轮臆测。
- `develop` 分支至今不存在，触发列表里的 `develop` 仍是死条目——保留是有意的（见“决定”第 2 条），不列为待办。
- 方向提问（2026-11-25）用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 推送导出需刷新到本提交（5 批 4 MiB，见 hidden_files/push-manifests/），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。
- ADR-480 的已知遗留至此全部收口（CI 触发分支已扩到 dev/overhaul）。

## ARCHITECTURE.md 同步

- “ADR 索引生成器”一节：CI 门禁行触发范围改为 push / PR 到 main、develop、dev/overhaul；注意段改写为开发分支触发 CI、本地门禁仍靠 verify-framework。
- 未新增/删除 `src/backend/` 文件，未改目录结构与函数归属；其余章节不动。
