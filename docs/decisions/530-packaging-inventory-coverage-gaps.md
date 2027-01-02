# ADR-530: 分发包数据清单清查剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/packaging_inventory.py` 剩余分支盲区目标测试收口（`tests/test_adr530_packaging_inventory_coverage_gaps.py` 新增 16 则）+ 文档同步；门禁口径一字未动，生产代码一字未动，QML 一字未动
> 前置：ADR-118（分发包数据清单清查门禁）；ADR-519（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-529（上一轮同款收口，其已知局限点名“`scripts/packaging_inventory.py` 分支覆盖率 72%，26 句缺失：93-94、114、168-187、191-205、209”）。

## 背景

- 覆盖率实测缺口：`tests/test_packaging_inventory.py` 7 则合跑后，`coverage --branch` 显示 `scripts/packaging_inventory.py` 为 72%（105 句、26 句缺失、32 分支、3 处分支未走完）。缺失集中在四处：`format_report` 与 `main()` 两个函数从未被调用（既有测试只测 `parse_workflow` / `expand_includes` / `unshipped_resource_files` / `build_inventory` 的纯函数面，报告渲染与 CLI 入口全是盲区）；`expand_includes` 的目录包含项缺失分支（文件形缺失已覆盖，目录形从未缺失）；`unshipped_resource_files` 的无 `resources/` 早返分支；`__main__` 接线行从未执行。若有人把其中一处改错（如缺失目录不再上报、漂移返回码改 0、报告丢掉 MISSING 行、无 resources 时抛错），行为会静默变化——而这正是发版前最后一道门禁。
- 3 处分支未走完的归属（复核后以实测为准）：目录缺失（92->93）、无 resources（113->114），以及生成器 / 条件表达式的一侧未走完——`total_bytes` 的 `p.is_file()` 假侧（63 行）、`rglob` 生成器的 `is_file()` 假侧（95/116 行）、`build_inventory` 的 `first is None` 之 `else []` 侧（155 行）。复核证实四者均为真缺口（`parse_workflow` 的切片三元与 `unshipped` 的 `any()` 真假侧此前已由真实仓测试走完，不在缺口内）。

## 决定

1. **新测试 `tests/test_adr530_packaging_inventory_coverage_gaps.py` +16 则**，分七组：
   - `expand_includes` ×3：目录包含项缺失上报（93-94 行）、含子目录的展开跳过非文件（95 行生成器假侧）、空目录展开为空。
   - `unshipped_resource_files` ×2：无 `resources/` 返回 []（114 行）、含子目录的清查跳过非文件且已覆盖目录内文件不列入（116 行生成器假侧、119 行 `any()` 真侧）。
   - `JobInventory.total_bytes` ×1：缺失文件跳过不计体积（63 行生成器假侧）。
   - `build_inventory` ×1：零任务 workflow 返回空报告（155 行 `first is None` 的 `else []` 侧）。
   - `format_report` ×3：干净报告（一致行 + 0 未进包）、缺失 + 漂移 + 未进包全量列出（MISSING / DRIFT / UNSHIPPED 三行）、空任务只打印表头（168-187 行全函数）。
   - `main()` ×5：文本模式干净返回 0、JSON 模式返回 0 且输出可解析、缺失返回 1、漂移返回 1、不传 `--root` 时默认取脚本所在仓根（191-205 行全函数；漂移测试的漂移侧包含项本身存在，缺失为空，返回 1 只能来自 drift 判定——首轮漂移侧缺失与漂移叠加，变异丢 drift 判定仍返回 1，探针 M6 0 失败暴露后已修正）。
   - `__main__` ×1：脚本作 `__main__` 执行（runpy 就地跑真实仓根、exit 0，209 行；`sys.argv` 先 patch 成干净值，免得 pytest 自身参数被 argparse 误解析；`main()` 不传 argv，故走默认仓根）。
2. **生产代码一字不动**：展开、清查、体积汇总、报告渲染、CLI 入口均未改；只加测试锁定。ARCHITECTURE.md 未动——分发包清查节的事实（包含项一致性、Qt 翻译排除、子集字体）无变化。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 530 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr530_packaging_inventory_coverage_gaps.py`（新） | 16 则：`expand_includes`×3、`unshipped_resource_files`×2、`total_bytes`×1、`build_inventory` 零任务×1、`format_report`×3、`main()`×5、`__main__`×1 |
| `docs/decisions/530-packaging-inventory-coverage-gaps.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 530 行） |

## 验证

- 目标测试：`tests/test_adr530_packaging_inventory_coverage_gaps.py` **16 passed**（首轮 16 则一次写对；`ruff format` 重排后重过）。
- 覆盖率：`tests/test_packaging_inventory.py` + 本文件共 23 则跑完后，`scripts/packaging_inventory.py` 分支覆盖率由 72% 升至 **100%**（105 句、0 缺失、32 分支、0 未走完；复核首轮 3 处分支未走完的归属：63/95/116/155 四处候选逐一覆盖后复测达 100%）。
- 变异探针（`hidden_files/probe_adr530_packaging_inventory_gaps.py`，改后恢复、恢复后 git diff 仅剩本轮新增测试文件）：
  - 变异 M1：目录缺失不记 missing→1 则失败（目录缺失测试）。
  - 变异 M2：无 resources 返回非空→1 则失败（早返测试）。
  - 变异 M3：format_report 丢 MISSING 行→2 则失败（报告全量测试 + 经 main() 的缺失返回 1 测试）。
  - 变异 M4：format_report 有漂移也报一致→2 则失败（报告全量测试 + 经 main() 的漂移返回 1 测试）。
  - 变异 M5：main 丢 missing 判定→1 则失败（缺失返回 1 测试）。
  - 变异 M6：main 丢 drift 判定→1 则失败（漂移返回 1 测试；首轮 0 失败暴露漂移测试的漂移侧含缺失、返回 1 不依赖 drift 判定，已修正为漂移侧包含项本身存在）。
  - 变异 M7：total_bytes 丢 is_file 守卫→1 则失败（跳过缺失文件测试，抛 FileNotFoundError）。
  - 变异 M8：`__main__` 守卫改名不执行→1 则失败（`__main__` 测试，pytest.raises 未收到 SystemExit）。
  - 8 变异全 OK；恢复后 16 全过。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过（format 初版 1 处需重排，已格式化后复测通过）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（530 行）；编号 001–530 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr530.txt`）：**8026 passed / 0 failed**（上轮 8010/0，+16 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `load_rule` 的非法 JSON 仍抛 `JSONDecodeError` traceback（ADR-524 已知局限，调试工具定位用，暂不收敛）。
- `scripts/` 下已收口的脚本（`check_layering.py`、`check_dynamic_exec.py`、`layering_runtime_guard.py`、`packaging_inventory.py`）至此分支覆盖率全部 100%；后续候选：以 `coverage --branch` 实测 `scripts/` 下其余脚本的下一处缺口。
