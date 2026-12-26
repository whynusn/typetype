# ADR-531: ADR 索引生成器剩余分支盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/regen_adr_index.py` 剩余分支盲区目标测试收口（`tests/test_adr531_regen_index_coverage_gaps.py` 新增 25 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-480（索引生成器入仓 + CI 门禁）；ADR-519（脚本目标测试收口的模式：目标测试 + 变异探针）；ADR-530（上一轮同款收口，其已知局限点名“以 `coverage --branch` 实测 `scripts/` 下其余脚本的下一处缺口”）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=scripts` 显示 `scripts/regen_adr_index.py` 为 37%（82 句、51 句缺失、24 分支、2 处分支未走完）。缺失集中在五处：`collect()` / `render()` / `current_rows()` / `main()` 四个函数在进程内从未执行（ADR-480 只锁了 `parse_adr` 与子进程级 `--check` / `--apply`，子进程不在覆盖率追踪内）；模块级 `--repo` 回退（27 行）与 `__main__` 接线（158 行）亦无进程内测试。若有人把其中一处改错（如索引表尾截断、`--check` 退出码取反、`--apply` 丢掉非标题差断言、新鲜度标记不更新），行为会静默变化——而这正是 ADR 索引门禁的最后一道防线。
- 2 处分支未走完的归属（复核后以实测为准）：模块级 `if "--repo" in sys.argv:` 的真侧（27 行）与 `if __name__ == "__main__":` 的真侧（158 行）；其余 `if c1/c2/c3` 三路均已由 ADR-480 的 parse 测试走完两边。`assert` 不产生分支（实测：永不失败的 `assert` 在 coverage 下仍为 100% 分支覆盖）。
- 全量实测的其余脚本：`layering_runtime_guard.py` / `packaging_inventory.py` 仍为 100%；`check_layering.py` / `check_dynamic_exec.py` / `debug_rule.py` / `gen_version_manifest.py` / `char_stats_sync.py` 各 99%，仅剩 `__main__` 接线 1 行在进程内统计缺失（ADR-526/527 已言明属预期，子进程行为已锁定）。

## 决定

1. **新测试 `tests/test_adr531_regen_index_coverage_gaps.py` +25 则**，分七组：
   - `parse_adr` ×3：无 H1 拒绝、标题含 `|` 拒绝、未映射状态逐字保留（c1 草稿 / c3 已废弃）。
   - `collect()` ×4：三 ADR 行与文件映射、非连续拒绝、重号经连续性拒绝（去重断言不可达，见已知局限）、空目录返回空。
   - `render()` ×2：双行表精确输出（含反引号标题逐字保留）、空行只剩表头。
   - `current_rows()` ×3：夹在前后文中的表、表在文件末尾、无表抛 `StopIteration`。
   - `main()` ×10：`--check` 干净返回 0、`--check` 漂移返回 1 且报出新行、6 处漂移只打印前 5 行、无参数只打印计数返回 `None`、`--apply` 修漂移 + 刷新鲜度标记 + 复核 OK 且修后 `--check` 归零、`--apply` 仅标题差放行、`--apply` 非标题差拒绝、`--apply` 链接差拒绝、复核行数不符拒绝（桩化 `current_rows` 第二次调用）、复核链接损坏拒绝（同款桩化）。
   - 模块级 `--repo` ×2：带 `--repo` 的新鲜导入指向给定仓、不带则从自身位置推导。
   - `__main__` ×1：runpy 作 `__main__` 执行 `--repo` 临时仓 `--check` 退出 0。
2. **生产代码一字不动**：收集、渲染、表定位、主流程、模块级回退、`__main__` 接线均未改；只加测试锁定。ARCHITECTURE.md 未动——索引生成器节的事实（三种状态/日期提取口径、`--check` / `--apply` 语义）无变化。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 531 行）。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_adr531_regen_index_coverage_gaps.py`（新） | 25 则：`parse_adr`×3、`collect()`×4、`render()`×2、`current_rows()`×3、`main()`×10、`--repo`×2、`__main__`×1 |
| `docs/decisions/531-regen-index-coverage-gaps.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 531 行） |

## 验证

- 目标测试：`tests/test_adr531_regen_index_coverage_gaps.py` **25 passed**（首轮一次写对；`ruff format` 重排后重过）；与 ADR-480 文件合跑 **35 passed**。
- 覆盖率：两文件合跑后，`scripts/regen_adr_index.py` 分支覆盖率由 37% 升至 **100%**（82 句、0 缺失、24 分支、0 未走完；复核首轮 2 处分支未走完的归属：`--repo` 真侧与 `__main__` 真侧逐一覆盖后复测达 100%）。
- 变异探针（`hidden_files/probe_adr531_regen_index_gaps.py`，改后恢复、恢复后 git diff 仅剩本轮新增测试文件）：
  - 变异 M1：collect() 删连续性断言→2 则失败（非连续测试 + 重号测试）。
  - 变异 M2：render() 链接丢 `./` 前缀→9 则失败（渲染精确测试 + `--check` 干净/漂移 + `--apply` 修漂移/仅标题差/非标题差 + 两则复核桩测试 + `__main__` 测试）。
  - 变异 M3：current_rows() 表尾判定改 `||`→11 则失败（current_rows 两则 + `--check` 干净/漂移/多漂移 + `--apply` 修漂移/仅标题差/非标题差/链接差/复核链接损坏 + `__main__` 测试）。
  - 变异 M4：main() `--check` 退出码取反→5 则失败（`--check` 干净/漂移/多漂移 + `--apply` 修漂移 + `__main__` 测试）。
  - 变异 M5：`--apply` 新鲜度标记正则改名→2 则失败（两则 `--apply` 测试的标记断言）。
  - 变异 M6：`--apply` 删非标题差断言→1 则失败（非标题差测试未抛错）。
  - 变异 M7：`__main__` 守卫改名不执行→1 则失败（`__main__` 测试未收到 SystemExit）。
  - 变异 M8：删模块级 `--repo` 回退→2 则失败（新鲜导入 `--repo` 测试 + `__main__` 测试——后者跑真实仓 `--check` 仍 exit 0，但解析数断言失败）。
  - 8 变异全 OK；恢复后 25 全过。首轮三处预期偏差均已查明为预期推导失误（M2：001 行链接断言先于 002 行非标题断言触发；M3：旧表只剩表头时分隔行也成 diff，报 7 行而非 6 行；M4：仅标题差测试无跟进 `--check`，不受退出码取反影响），非探针 bug，修正预期后全 OK。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：改动文件过（format 初版 1 处需重排，已格式化后复测通过）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（531 行）；编号 001–531 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr531.txt`）：**8051 passed / 0 failed**（上轮 8026/0，+25 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- `load_rule` 的非法 JSON 仍抛 `JSONDecodeError` traceback（ADR-524 已知局限，调试工具定位用，暂不收敛）。
- `collect()` 的去重断言（83 行）是防御性死代码：连续性断言（82 行）已蕴含编号唯一——有重号必先撞上连续性断言；保留原样，不动生产代码。
- `scripts/` 下其余五脚本各剩 `__main__` 接线 1 行在进程内统计缺失（`check_layering.py` 2217、`check_dynamic_exec.py` 1432、`debug_rule.py` 108、`gen_version_manifest.py` 181、`char_stats_sync.py` 1240；ADR-526/527 已言明子进程行为已锁定）：后续候选以 runpy 进程内收口五处 `__main__` 接线；或 `load_rule` 非法 JSON traceback（ADR-524 已知局限，暂不收敛）。
