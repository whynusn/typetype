# ADR-525: 字符统计同步 CLI 剩余盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`scripts/char_stats_sync.py` 目标测试收口（`tests/test_char_stats_sync_cli_gaps.py` 新增 38 则）+ 空库单端非法日期静默接受修复（`_resolve_daily_range` 与 `_cmd_daily` 各加一处单端校验）+ 文档同步；OTA 链（ADR-519–524）、门禁链（ADR-478–518）、QML 一字未动
> 前置：ADR-131/132/133/136/139/153/155/162/165/180/182/188/190/193/198/201/204（各子命令的落地 ADR）；ADR-519（脚本目标测试收口的模式：importlib 按路径导入脚本模块 + 目标测试 + 变异探针 + 端到端/子进程接线锁定）；ADR-524（上一轮同款收口，本轮接其已知局限的第一条）。

## 背景

- 覆盖率实测缺口：46 个已加载 `scripts/char_stats_sync.py` 的测试文件跑完后，`coverage --branch` 仍为 88%，缺 62 行——各子命令的 happy path 大多已有断言（Phase 6–29 落地时），缺的是错误分支与边界语义：全量/增量导出 stdout、导入/恢复/按日导入/按日恢复的读文件失败、空快照与空按日载体、report 与 daily-ranking 的参数非法与写盘失败、daily 双端/单端区间语义与写盘失败、`_resolve_daily_range` 空库单端语义、daily-export stdout、零计数行合并后 `changed_rows` 为空、daily-restore 的 `replace_daily_range` 守卫、`__main__` 接线。若有人把 `daily --start/--end` 的缺省极值改错、把空载体报告的 `imported` 改错、把写盘失败的返回码改成 0，这些行为会静默变化。
- 空库单端非法日期是真 bug：`_resolve_daily_range` 与 `_cmd_daily` 的单端分支在无记录时直接返回空结果、不校验给定的那一端——`daily-export --start 2026-13-01` 在空库上返回 0 并出空载体，调用方会把失败当成成功继续跑。这与双端分支已有的注释立场（“空库也不得绕过 start > end 的拒绝”）直接矛盾：同一条“空库也不得绕过校验”的原则，单端分支漏了。

## 决定

1. **新测试 `tests/test_char_stats_sync_cli_gaps.py` +38 则**，分十一组：
   - 全量导出 stdout ×1：`export`（无 `--out`）打印 `kind="full"` 快照，条目按字排序。
   - 增量导出 stdout ×1：`export --delta`（无 `--out`）打印 `kind="delta"`、只含脏行，缺省推进水位后第二次为空。
   - 导入读失败 ×3：文件不存在返回 2 且库不变、非法 JSON 返回 2 且库不变、空快照返回 0 且报告全 0、不调 `save_batch`。
   - 恢复读失败 ×2：文件不存在 / 非法 JSON 均返回 2 且库不变。
   - report 参数与写盘 ×3：`--top-n 0` / `--min-count 0` 返回 2 且库不变、`--out` 指向不存在的目录返回 2 且不产生文件。
   - daily 区间语义 ×10：双端窗口只取窗口内天、双端 `start > end` 在有库/空库均返回 2、双端非法日期返回 2、只给 `--start` 时 `--end` 取最晚记录日、只给 `--end` 时 `--start` 取最早记录日、只给 `--start` 的空库出空汇总、只给非法 `--start` 的有库返回 2、只给非法 `--start` 的空库返回 2（先红后修）、`--out` 写盘内容与 stdout 同款、写盘失败返回 2。
   - daily-ranking 参数与写盘 ×4：非法 `--day` / `--top-n 0` / `--min-count 0` 均返回 2、写盘失败返回 2。
   - `_resolve_daily_range` ×4：空库 `daily-summary` 以今天为两端出零汇总（`days_in_range` 1、`total_keystrokes` 0）、有库单端非法日期返回 2、空库单端非法日期返回 2（先红后修）、有库 `daily-export` 单端非法日期返回 2。
   - daily-export stdout ×1：无 `--out` 时打印 `kind="daily-detail"` 载体。
   - 按日导入 ×4：文件不存在 / 非法 JSON 均返回 2 且库不变、空载体返回 0 且报告全 0（`applied_rows` 0、`changed_rows` []）、零计数行干跑与真实导入的 `changed_rows` 均为空且库值不变（覆盖 `776->761` 的循环回边：合并后与现行完全相同即不记入 `changed_rows`）。
   - 按日恢复 ×2：文件不存在返回 2 且库不变、`replace_daily_range` 抛 `ValueError` 时返回 2 且库不变（`from_dict` 已拦住区间外行，此处用替身触发守卫分支，锁定第二道防线）。
   - 子进程冒烟 ×2：`--help` 退出 0 且含 `daily-export`、`--help` 无参退出 2（收口 `__main__` 接线；该行在覆盖率统计里仍显示缺失——子进程不在 pytest 进程内，探针以行为断言为准）。
2. **生产代码修 2 处（各 +9 行）**：`_resolve_daily_range` 与 `_cmd_daily` 的空库分支在返回空结果前，先对给定的单端日期做 `check_day_range(given, given)` 校验，非法即拒绝（前者返回 `None`、调用方返回码 2；后者直接返回码 2），不再静默出空载体/空汇总。校验复用既有 `check_day_range`，不新增导入、不改缺省语义（合法单端日期在空库上仍出今天两端的空结果）。先红后修：2 则空库单端非法日期测试先按“返回码 2”写、直接跑红定位（两处分支均静默返回 0），再加守卫变绿。
3. **其余生产代码一字不动**：各子命令的打印格式、返回码、合并语义、水位、账本、回执均未改；只加测试锁定与两处单端校验。

## 改动清单

| 文件 | 改动 |
|:---|---:|
| `tests/test_char_stats_sync_cli_gaps.py`（新） | 38 则：全量导出 stdout×1、增量导出 stdout×1、导入读失败×3、恢复读失败×2、report×3、daily×10、daily-ranking×4、`_resolve_daily_range`×4、daily-export stdout×1、按日导入×4、按日恢复×2、子进程冒烟×2（含 `_stat` / `_row` / `_seed_daily` / `_seed_stats` / `_read_all` / `_read_daily` / `_write_json` / `_stdout_json` 八个 helper） |
| `scripts/char_stats_sync.py` | +18 行：`_cmd_daily` 空库分支与 `_resolve_daily_range` 空库分支各加单端日期校验（非法即拒绝，不静默出空结果） |
| `docs/decisions/525-char-stats-sync-cli-gaps-target-tests.md`（本文件）+ `docs/decisions/README.md` 索引行 | ADR 与索引（`--apply` 新增 525 行） |

## 验证

- 目标测试：`tests/test_char_stats_sync_cli_gaps.py` **38 passed**（先红：2 则空库单端非法日期测试在修前失败——两处分支均静默返回 0；修后 38 全过）。
- 覆盖率：46 个已加载脚本的测试文件 + 本文件共 629 则跑完后，`scripts/char_stats_sync.py` 分支覆盖率由 88% 升至 **99%**（580 行，仅剩 1240 行 `__main__` 接线——子进程冒烟已锁行为，不在 pytest 进程内故统计缺失，属预期）。
- 变异探针（`hidden_files/probe_adr525_char_stats_sync_cli_gaps.py`，改后恢复、恢复后 38 全过）：
  - 变异 M1：report 参数非法 `return 2` 改 `return 0`→2 则失败。
  - 变异 M2：daily 双端 `check_day_range` 旁路→3 则失败（有库/空库 `start > end` + 非法日期）。
  - 变异 M3：`_resolve_daily_range` 空库单端守卫去掉（复现本轮修掉的 bug）→1 则失败。
  - 变异 M4：`_cmd_daily` 空库单端守卫去掉（复现本轮修掉的 bug）→1 则失败。
  - 变异 M5：daily-export stdout 打印改空串→1 则失败。
  - 变异 M6：daily-import 空载体 `imported` 0 改 1→1 则失败。
  - 变异 M7：daily-import 合并后 `char_count +1`→1 则失败（零行合并测试）。
  - 变异 M8：`__main__` 接线去掉→2 则失败（子进程冒烟）。
  - 变异 M9：import 读文件失败 `return 2` 改 `return 0`→2 则失败。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12，`.venv`）：改动文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（525 行）；编号 001–525 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh`（基线见下“基线比对”）。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr525.txt`）：**7851 passed / 0 failed**（上轮 7813/0，+38 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。
- 结论：新增失败 0，可提交。

## 已知局限

- 无路由器时 API 镜像候选不启用（ADR-522 已知局限，待后续决策）。
- `_check_github_api` 的非字符串 `body` → `release_notes` 为 `""` 的分支未单独立项（ADR-522 已知局限）。
- `scripts/check_dynamic_exec.py`（1425 行）与 `scripts/check_layering.py`（2217 行）等剩余脚本的目标测试收口——后续自洽收口点候选（门禁脚本本身已有大量调用方测试，但脚本入口形态的分支覆盖未单独立项）。
