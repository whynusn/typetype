# ADR-480: ADR 索引生成器入仓——`scripts/regen_adr_index.py` + CI `docs-index` 门禁

<!-- 状态: accepted | 决策日期: 2026-12-02 | 最后验证: 2026-12-02 -->

> 日期：2026-12-02 ｜ 状态：已接受 ｜ 范围：生成器 `hidden_files/regen_adr_index.py` → 仓内 `scripts/regen_adr_index.py` + `.github/workflows/ci.yml` 新增 `docs-index` job + `scripts/verify-framework.sh` 阶段 6 + 新测试 `tests/test_adr480_adr_index_generator.py`
> 前置：ADR-424（索引补全，生成器落地）；ADR-479（索引口径收口：索引行逐字取文件 H1，`--check` 归零；遗留：生成器仍在目标工作区，不在 CI 里跑）。

## 背景

ADR-479 把 `docs/decisions/README.md` 的索引口径收口为“索引行 = 文件 H1 逐字”，`--check` 归零，但留了一项明确遗留：生成器仍在目标工作区 `hidden_files/`，不在 typetype 仓内——索引的机械门禁依赖本机工作区脚本，不在 CI 里跑；“如需进 CI，另起任务把脚本移入仓内 `scripts/`（需改 `REPO` 路径推导）”。本轮就是那个另起的任务：生成器入仓，`--check` 进 CI。

## 实测发现：入仓前先证明“搬家不改行为”

改前 HEAD c839076，旧脚本（工作区）`--check` → 479 行、0 行差异、exit 0。

- **等价性复现**：合成三 ADR 临时仓（c1/c2/c3 三种状态口径各一，其中 002 标题含反引号、README 故意去掉反引号造成漂移），新旧脚本各跑 `--check` → `--apply` → `--check`：退出码三轮全同（1 / 0 / 0），stdout 除 `--apply` 输出里嵌的仓路径本身外逐字相同，`--apply` 后的 README 逐字节相同（反引号恢复、新鲜度标记写当天 UTC+8）。真实仓上新旧脚本 `--check` 输出亦逐字相同（479 行、0 差异）。
- **入仓暴露的两处既有问题**（旧脚本在工作区从没过仓内门禁）：
  1. `ruff format --check` 不通过——原文件从未按仓内格式归一；
  2. `ruff check` 报 EXE001（有 shebang 但文件不可执行）与 FURB167（`re.M` 应写 `re.MULTILINE`）。仓内 `scripts/` 其余 4 个脚本一律无 shebang、不可执行，一律 `python3 scripts/xxx.py` 调用。

## 决定

1. **生成器移入仓内 `scripts/regen_adr_index.py`**，`REPO` 路径推导由 `parents[3] / "projects" / "typetype"`（工作区布局）改为 `parents[1]`（脚本自身位置 → 仓根）；保留 `--repo` 显式覆盖（供测试合成仓用）；docstring 用法路径同步改成 `scripts/regen_adr_index.py`。其余逻辑（三种口径提取、逐字标题、连续性断言、`--apply` 的非标题格断言、新鲜度标记 UTC+8 当天）一字不动。
2. **按仓内惯例修两处既有问题**：删 shebang（与 `scripts/` 其余脚本一致，调用方式本就是 `python3 scripts/...`）；`re.M` → `re.MULTILINE`（语义相同）；全文件跑 `ruff format` 归一。等价性复现（见上）在格式化之后重跑通过，证明这三处只改形式不改行为。
3. **CI 门禁**：`.github/workflows/ci.yml` 新增 `docs-index` job（Python 3.12，纯标准库、无依赖安装）：`python3 scripts/regen_adr_index.py --check`。触发条件与既有 job 一致（push 到 main/develop、PR 到 main/develop）。索引再漂移时 CI 直接红，不再靠人记着跑。
4. **本地门禁**：`scripts/verify-framework.sh` 新增阶段 6“ADR 索引一致性”，跑同一条 `--check`；通过记 1 通过，失败记 1 错误（附 `--apply` 重生成提示），脚本缺失时记 1 警告。本地 docs 校验基线由 13 通过 / 14 警告 / 0 错误变为 **14 通过 / 14 警告 / 0 错误**（只多这一项，警告数不变）。
5. **工作区旧副本删除**：`hidden_files/regen_adr_index.py` 删除，不留双份——双份必再漂移。以后跑生成器只用仓内路径；既往轮次日志里提到的工作区路径是历史记录，不改。
6. **不改口径、不改索引内容**：ADR-479 定的“索引行逐字取文件 H1”口径不动；本轮 `--apply` 只新增 ADR-480 一行（+新鲜度标记仍为 2026-12-02，不变）。

## 改动清单

| 文件 | 改动 |
|:---|---|
| `scripts/regen_adr_index.py`（新） | 由工作区脚本移入：`REPO` 推导改 `parents[1]`、删 shebang、`re.M` → `re.MULTILINE`、`ruff format` 归一；逻辑不动 |
| `.github/workflows/ci.yml` | 新增 `docs-index` job：`python3 scripts/regen_adr_index.py --check` |
| `scripts/verify-framework.sh` | 新增阶段 6：ADR 索引一致性（`--check`，失败记错误） |
| `tests/test_adr480_adr_index_generator.py`（新） | 10 则静态契约测试（不启动 Qt）：三种口径解析、缺状态拒绝、一致时 `--check` 0、漂移时 1、`--apply` 修漂移 + 写当天标记、编号不连续拒绝、从自身位置推导仓根、真实仓索引当前一致、CI 与 verify-framework 挂着门禁 |
| `docs/decisions/480-adr-index-generator-in-repo.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 480 行） |
| `docs/ARCHITECTURE.md` | 新增“ADR 索引生成器”一节（位置、口径、两道门禁） |
| `AGENTS.md` §7 | CI 对齐表补 `docs-index` job |
| `hidden_files/regen_adr_index.py`（目标工作区，删） | 旧副本删除，不留双份 |

## 验证

- 等价性：合成仓新旧脚本 `--check`/`--apply`/`--check` 退出码与产出一致（见“实测发现”）。
- 目标测试：`tests/test_adr480_adr_index_generator.py` **10 passed**（0.85s；合成仓子进程 + 真实仓 `--check`）。
- 生成器：仓内 `python3 scripts/regen_adr_index.py --check` **exit 0**（480 行，0 行差异；编号 001–480 连续无缺；全部链接可达）。
- `ruff check` / `ruff format --check`（仓内 `.venv` ruff 0.15.12，即 `uv run` 用的版本）：**全仓过（737 文件已格式化）**。过程修正：本轮中途误用目标工作区 `venv-typetype` 的 ruff 0.17.2 跑过一次全仓，报 455 项 / 16 文件——那是新版规则集对旧代码的既有看法，与 clean HEAD（c839076，同版本复测亦为 455/16）逐项一致，本轮改动新增 0；但这不是仓内口径，仓内口径是 `.venv` 0.15.12。按仓内口径，移入的脚本初版有 2 项真新增（E741：`current_rows`/`main` 里单字母变量 `l` 各一处，工作区原脚本从未过仓内门禁），已改名 `line` 修掉；修后全仓过。
- docs 校验：`scripts/verify-framework.sh` **14 通过 / 14 警告 / 0 错误**（基线 13/14/0，只多阶段 6 这一项通过）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr480.txt`）：**6608 passed / 0 failed**（358.08s，仓内 `.venv` pytest 9.0.3；上轮 6598/0，+10 恰为本轮新增测试）。基线 `fail_after.txt` 为空；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 过程修正：本轮第一遍全量误用目标工作区 `venv-typetype` 的 python（缺 PyYAML）跑，得 6601 passed / 4 failed / 3 errors——全是 `tests/ui_probe/` 子进程 `ModuleNotFoundError: No module named 'yaml'`，与改动无关；改用仓内 `.venv`（`uv run pytest` 的环境，pytest 9.0.3、含 yaml）重跑后全绿。结论：以后全量一律用仓内 `.venv`，不用工作区旧 venv。
- 结论：新增失败 0，可提交。

## 截图

- 本阶段无界面变化（只移生成器脚本、接 CI 与本地门禁、加测试与文档，产品 QML 一字未动），无截图。

## 已知局限与遗留

- CI 的 `docs-index` job 只在 push 到 main/develop 与 PR 到 main/develop 时跑；`dev/overhaul` 开发分支上的提交不触发 CI，门禁在开发分支上仍靠本地 `verify-framework.sh` 与全量前的 `--check`——与既有 lint/format job 同款覆盖范围，不另扩触发分支（改触发分支是另一个决策）。
- 方向提问（2026-11-25）用户截至本轮未回复，未重问；下一轮方向仍待用户定。
- 新认领仍走 hub 仓 PR，客户端不接受认领写入；带签名注册表正式发布仍需维护者私钥；52dazi 仍为 backlog（需用户 4 个决定）。
- 推送导出需刷新到本提交（5 批 4 MiB，见 hidden_files/push-manifests/），状态 prepared_not_pushed；推送本身需用户在场批卡；hub 仍 403。
- ADR-479 的已知遗留至此全部收口（生成器已入仓、CI 门禁已接）。

## ARCHITECTURE.md 同步

- 新增“ADR 索引生成器”一节（在“分发打包”之后、“后续方向”之前）：脚本位置、H1 逐字口径、CI `docs-index` job 与 `verify-framework.sh` 阶段 6 两道门禁。
- 未新增/删除 `src/backend/` 文件，未改目录结构与函数归属；其余章节不动。
