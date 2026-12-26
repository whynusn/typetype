# ADR-540: `src/` 六处 90%+ 叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：`src/` 六处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr540_src_coverage_gaps4.py` 新增 12 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-539（`typing_events.py` 收口，其已知局限点名下一处缺口即本轮六处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-539 轮，`hidden_files/coverage_adr539_src.txt`）显示 `src/` 整体 80%（19780 句、3458 缺失、5950 分支、764 未走完），其中六处 90%+ 叶模块各剩 1-2 处行缺失或未走完弧：
- `typing_totals_gateway.py` 95%（36 句 / 2 分支）：`_safe_int` 的 `except (TypeError, ValueError)` 回退分支（53-54 行）从未走过——既有测试的汇总值全是合法整数，坏值（非法字符串 / 非数值类型）回退为 0 的语义从未验证。
- `json_typing_totals_store.py` 91%（21 句 / 2 分支）：`load` 的 `except (OSError, json.JSONDecodeError)` 回退分支（18-19 行）从未走过——既有测试只走文件不存在与正常读写，损坏 JSON 与不可读路径回退默认值的语义从未验证。
- `open_library_view_state_store.py` 92%（24 句 / 2 分支，1 未走完弧）：`load_expanded` 里 `expanded` 非 dict 时的 `return {}`（27 行）从未走过——既有测试只覆盖损坏 JSON 与非 bool 值过滤，`expanded` 本身非 dict 与顶层非 dict 的语义从未验证。
- `slice_metrics_prefs_store.py` 93%（26 句 / 4 分支，1 未走完弧）：`load` 里顶层非 dict 时的 `return dict(self._DEFAULTS)`（45 行）从未走过——既有测试只覆盖文件不存在、损坏 JSON 与正常合并，顶层是列表等非 dict 形态的语义从未验证。
- `ott_segment_provider.py` 96%（37 句 / 8 分支）：服务端分段短于声明大小时的 `log_warning`（76 行）从未走过——既有测试的分段内容长度恰好等于声明大小，短读告警但继续读的语义从未验证。
- `system_identifier.py` 96%（34 句 / 20 分支，2 未走完弧）：弧 22->26（`platform.system()` 返回 Linux/Windows/Darwin 之外的系统时直落显示服务器检测）与弧 60->65（loginctl 会话类型既非 wayland 也非 x11 时保持 Unknown）从未走过——既有测试只覆盖三类系统与 wayland/x11/异常三种 loginctl 结果。
- 选取理由：六处均为 90%+ 近失叶模块，每处缺口都是防卫/回退语义盲区——坏值回退、损坏文件回退、非 dict 形态回退、短读告警、未知系统直落、未知会话类型保持，全部可在进程内无网络收口；一次收口六处，`src/` 100% 模块数 +6，符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr540_src_coverage_gaps4.py` +12 则**，分六组：
- `_safe_int` 坏值回退 ×3：
- `total_chars="abc"` → `ValueError` → `total_chars` 为 0。
- `total_chars={"bad": 1}` → `TypeError` → `total_chars` 为 0。
- `daily` 值 `"bad"` → `ValueError` → `today_chars` 为 0，`total_chars` 仍为 10（对照：回退只影响坏值本身）。
- JSON 汇总存储回退 ×2：
- 损坏 JSON 文件 → `load()` 返回 `{"total_chars": 0, "daily": {}}`。
- 路径本身是目录 → `open` 抛 `IsADirectoryError`（`OSError`）→ 同样返回默认值。
- 视图状态存储非 dict 形态 ×2：
- `{"expanded": "not-a-dict"}` → `load_expanded()` 返回 `{}`。
- 顶层 JSON 为列表 `[1, 2]` → `load_expanded()` 返回 `{}`（`data` 非 dict 时 `raw` 取 `None` 的弧）。
- 分片指标偏好顶层非 dict ×1：
- 文件内容为 `[1, 2]` → `load()` 返回 `_DEFAULTS` 全量副本。
- OTT 短分段告警 ×2：
- 内容 `"AB"`、声明大小 4 → `get_segment(0, 2)` 仍返回 `"AB"`，且 `caplog`（`src.backend.utils.logger`，WARNING 级）含“短于声明大小”。
- 内容 `"ABCD"`、声明大小 4 → 正常返回 `"ABCD"`，且无“短于声明大小”日志（对照：等长不告警）。
- 未知系统 / 未知会话类型 ×2：
- `platform.system()` 返回 `"FreeBSD"`、loginctl 报 `Type=wayland` → `("FreeBSD", "Wayland")`（直落检测弧）。
- Linux、loginctl 报 `Type=tty` → `("Linux", "Unknown")`（既非 wayland 也非 x11 时保持 Unknown）。
2. **生产代码一字不动**：六处防卫/回退语义（坏值回退 0、损坏文件回退默认值、非 dict 形态回退、短读告警继续读、未知系统直落、未知会话类型保持）均未改；只加测试锁定。ARCHITECTURE.md 未动——六模块的事实（汇总口径、存储口径、分段口径、系统识别口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 540 行）。

## 验证

- 目标测试：`tests/test_adr540_src_coverage_gaps4.py` **12 passed**（一次写对；`ruff format` 后仍 12 passed）。
- 覆盖率：全量 `coverage --branch`（`hidden_files/coverage_adr540_full_run.log`，本轮全量 8175 passed）后（`hidden_files/coverage_adr540_src.txt`），六模块**全部 100%**：typing_totals_gateway.py 36 句 / 2 分支、json_typing_totals_store.py 21 句 / 2 分支、open_library_view_state_store.py 24 句 / 2 分支、slice_metrics_prefs_store.py 26 句 / 4 分支、ott_segment_provider.py 37 句 / 8 分支、system_identifier.py 34 句 / 20 分支，0 缺失、0 未走完。`src/` 整体 80%（19780 句、3451 缺失 −7、5950 分支、759 未走完 −5）。
- 变异探针（`hidden_files/probe_adr540_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr540_src_gaps.log`）：
- 变异 M1：`_safe_int` 回退值改 `-1`→3 则失败。
- 变异 M2：JSON 汇总存储回退分支改重抛→2 则失败。
- 变异 M3：视图状态 `expanded` 非 dict 守卫改 `if False`→2 则失败（`.items()` 抛错）。
- 变异 M4：分片偏好顶层非 dict 守卫改 `if False`→1 则失败（`update` 抛错）。
- 变异 M5：短分段告警条件改 `if False`→1 则失败。
- 变异 M6：系统分支 `elif os_name == "Darwin"` 改 `elif True`→1 则失败（FreeBSD 被当作 macOS）。
- 变异 M7：loginctl 会话类型分支 `elif session_type == "x11"` 改 `elif True`→1 则失败（tty 被当作 X11）。
- 7 变异全部抓获，0 预期无操作；恢复后 12 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（540 行）；编号 001–540 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr540.txt`）：**8175 passed / 0 failed**（上轮 8163/0，+12 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8175 passed，1 warning）与无覆盖跑（8175 passed，1 warning）结果一致，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr540_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区：`file_ziti_repository.py` 94%、`wenlai_dto.py` 94%、`dsl_crypto.py` 96%、`snapshot_schedule.py` 96%、`update_worker.py` 98% 仅剩 1 条未走完弧；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
- M3/M4 的“抛错式抓获”是守卫被掏空后的自然结果：测试断言的是回退返回值，变异后生产代码在更晚的位置抛错——测试失败即证明守卫被锁定，语义等价于返回值断言失败。
