# ADR-543: src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-04 | 最后验证: 2026-12-04 -->

> 日期：2026-12-04 ｜ 状态：已接受 ｜ 范围：src/ 五处 90%+ 叶模块剩余单点盲区目标测试收口（`tests/test_adr543_src_gaps.py` 新增 21 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-542（ott_sdk 四处叶模块收口，其摘要点名下一处缺口即本轮五处叶模块）；ADR-532（`scripts/` 八脚本分支覆盖率全部 100% 的收口模式：目标测试 + 变异探针）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-542 轮，`hidden_files/coverage_adr542_src.txt`）显示 `src/` 整体 80%（19780 句、3427 缺失、5950 分支、748 未走完），其中 src/ 五处 90%+ 叶模块各剩 1-7 处行缺失：
- `session_stat.py` 90%（109 句 / 36 分支）：`SessionStat.__post_init__` 里 7 处负值钳制分支体（97/99/101/103/105/107/109 行）未走过——既有测试只覆盖 `time`/`key_stroke_count` 两处钳制与 `date` 缺省补值，其余 7 个字段的负值钳制语义从未验证。
- `catalog_entry.py` 90%（50 句 / 8 分支）：`_int` 里 bool 判 0（27 行）与 float 取整（31 行）、`matches` 空串命中（109 行）未走过——既有测试只覆盖 `_str` 非字符串回空、`_int` 的 int/非法值路径与 `matches` 的非空命中，bool/float 输入的规整与空串必命中语义从未验证。
- `score_dto.py` 90%（70 句 / 20 分支）：`to_clipboard_text` 峰值追加（171 行）、`_limited_slow_chars` 上限 <= 0 返回 []（200 行）、`_render` 峰值追加（249 行）与慢字追加（254-255 行）未走过——既有测试只覆盖无峰值/无慢字与上限内的渲染，峰值段与慢字段在两条渲染路径上的开关语义从未验证。
- `char_daily_report.py` 97%（201 句 / 58 分支）：`check_day` 非字符串拒收（32 行）与长度非 10 拒收（38 行）、单日榜单 low 分桶（149 行）与区间榜单 low 分桶（327 行）未走过——既有测试只覆盖非法日期格式拒收与 zero/medium/high 三桶，基本格式日期（可解析但长度非 10）与小错误率 low 桶语义从未验证。
- `in_memory_segment_provider.py` 83%（10 句 / 2 分支）：`get_segment` 越界守卫 `return ""`（12 行）未走过——既有测试只覆盖正常切片与 `get_total_chars`，三种子情形（start < 0 / length <= 0 / start >= len）的守卫语义从未验证。
- 选取理由：五处均为 90%+ 近失叶模块，每处缺口都是钳制/回退/分桶语义盲区——负值钳制、bool/float 规整、空串必命中、峰值与慢字渲染开关、日期校验拒收、小错误率分桶、越界切片回空，全部可在进程内无网络收口；一次收口五处，`src/` 100% 模块数 +4（in_memory_segment_provider 剩 start >= len 一臂不可达防卫，见“已知局限”），符合 ADR-532 的做法。

## 决定

1. **新测试 `tests/test_adr543_src_gaps.py` +21 则**，分五组：
- 会话统计负值钳制 ×7：
- `char_count=-1` → 0（97 行）。
- `wrong_char_count=-2` → 0（99 行）。
- `backspace_count=-1` → 0（101 行）。
- `correction_count=-1` → 0（103 行）。
- `first_char_time=-0.5` → 0.0（105 行）。
- `fastest_char_time=-1.0` → 0.0（107 行）。
- `longest_correct_streak=-3` → 0（109 行）。
- 目录条目规整与空串命中 ×3：
- `_repo_max_entries: True`（bool）→ `repo.max_entries` 为 0（27 行，经 `from_dict`）。
- `_repo_max_entries: 3.7`（float）→ `repo.max_entries` 为 3（31 行，经 `from_dict`）。
- `matches("")` → True（109 行）。
- 成绩峰值/慢字渲染 ×4：
- `peak_speed=120.0` 时 `to_clipboard_text()` 含 `峰值120.00/5.00/2.00`（171 行）。
- `slow_chars` 非空且 `slow_chars_limit=0` 时 `to_clipboard_text()` 不含 `慢字`（200 行）。
- `peak_speed=120.0` 时 `to_plain_text()` 含 `峰值: 120.00/5.00/2.00`（249 行）。
- `slow_chars=[("a", 1.5), ("b", 2.0)]` 时 `to_plain_text()` 含 `慢字: b(2.0s), a(1.5s)`（按耗时降序，254-255 行）。
- 日期校验与 low 分桶 ×4：
- `check_day(20261204)`（非字符串）→ ValueError `day must be YYYY-MM-DD string`（32 行）。
- `check_day("20261204")`（基本格式：`fromisoformat` 可解析、长度 8 != 10）→ ValueError `day must be YYYY-MM-DD`（38 行）。
- 错误率 3.0% 的日行（`char_count=100`、`error_char_count=3`）→ 单日榜单 `error_rate_buckets` 为 `{"zero": 0, "low": 1, "medium": 0, "high": 0}`（149 行）。
- 同行 → 区间榜单 `error_rate_buckets` 同款（327 行）。
- 内存分段越界守卫 ×3：
- `get_segment(-1, 5)` → `""`（12 行；无守卫时 `_text[-1:4] == "c"`，输入特意选成可观测）。
- `get_segment(0, 0)` / `(0, -3)` / `(0, -1)` → `""`（12 行；`(0, -1)` 无守卫时 `_text[0:-1] == "ab"`，可观测）。
- `get_segment(3, 1)` / `(9, 1)` → `""`（12 行；start >= len 一臂，见“已知局限”）。
2. **生产代码一字不动**：五处钳制/回退/分桶语义（负值钳制、bool 判 0、float 取整、空串必命中、峰值/慢字渲染开关、日期拒收、low 分桶、越界回空）均未改；只加测试锁定。ARCHITECTURE.md 未动——五模块的事实（会话统计钳制口径、目录条目规整口径、成绩渲染口径、日榜分桶口径、内存分段口径）无变化；新增的只是测试文件归属，不涉及目录树与函数归属。
3. **其余文档同步**：本文件 + `docs/decisions/README.md` 索引行（`--apply` 新增 543 行）。

## 验证

- 目标测试：`tests/test_adr543_src_gaps.py` **21 passed**（一次写对；`ruff format` 修了一处格式后复核 21 passed）。
- 覆盖率：定向覆盖跑（66 则：新测试 21 则 + 五模块既有测试文件 45 则）后五模块的目标行全部命中——定向缺失清单里不再出现本轮 20 处目标行（其余缺失分属他处口径，由全量其他测试文件覆盖）；全量 `coverage --branch`（`hidden_files/coverage_adr543_full_run.log`，8220 passed / 0 failed）后五模块**全部 100%**：session_stat.py 109 句 / 36 分支、catalog_entry.py 50 句 / 8 分支、score_dto.py 70 句 / 20 分支、char_daily_report.py 201 句 / 58 分支、in_memory_segment_provider.py 10 句 / 2 分支，0 缺失、0 未走完；`src/` 整体 80%（19780 句、3407 缺失 −20、5950 分支、729 未走完 −19，见 `hidden_files/coverage_adr543_src.txt`）。行缺失 −20 与未走完弧 −19 与五模块缺口清单逐项相符（7+3+5+4+1=20；7+3+4+4+1=19）。
- 变异探针（`hidden_files/probe_adr543_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr543_src_gaps.log`）：
- 变异 M1：`char_count` 钳制改 `-1`→1 则失败。
- 变异 M2：`wrong_char_count` 钳制改 `-1`→1 则失败。
- 变异 M3：`backspace_count` 钳制改 `-1`→1 则失败。
- 变异 M4：`correction_count` 钳制改 `-1`→1 则失败。
- 变异 M5：`first_char_time` 钳制改 `-1.0`→1 则失败。
- 变异 M6：`fastest_char_time` 钳制改 `-1.0`→1 则失败。
- 变异 M7：`longest_correct_streak` 钳制改 `-1`→1 则失败。
- 变异 M8：`_int` 的 bool 分支改 `return 1`→1 则失败。
- 变异 M9：`_int` 的 float 分支改 `int(value) + 1`→1 则失败。
- 变异 M10：`matches` 的空串分支改 `return False`→1 则失败。
- 变异 M11：`to_clipboard_text` 的峰值条件改 `> 9999`→1 则失败。
- 变异 M12：`_limited_slow_chars` 的 `limit <= 0` 分支改返回原慢字列表→1 则失败。
- 变异 M13：`_render` 的峰值条件改 `> 9999`→1 则失败。
- 变异 M14：`_render` 的慢字分支改 `if False`→1 则失败。
- 变异 M15：`check_day` 的非字符串拒收改 `return ""`→1 则失败（DID NOT RAISE）。
- 变异 M16：`check_day` 的长度判改 `!= 8`→3 则失败（本则 + 两榜单测试：长度 10 的合法日期也被拒收）。
- 变异 M17：单日榜单 low 桶改计 medium→1 则失败。
- 变异 M18：区间榜单 low 桶改计 medium→1 则失败。
- 变异 M19：`get_segment` 守卫去掉 `start < 0`→1 则失败（`_text[-1:4] == "c"`）。
- 变异 M20：`get_segment` 守卫去掉 `length <= 0`→1 则失败（`_text[0:-1] == "ab"`）。
- 变异 M21：`get_segment` 守卫去掉 `start >= len(self._text)`→**预期无操作**（21 全过）：切片本身对越界 start 恒为 `""`，守卫是纵深防御（与 ADR-542 M5 同款）。
- 21 变异 20 抓获、1 预期无操作（M21）；恢复后 21 全过，生产代码零改动（恢复后 git status 仅剩本轮新增测试文件）。
- `ruff check` / `ruff format --check`（项目 pin 的 ruff 0.15.12）：新测试文件过（`ruff format` 修了一处格式后复核 21 passed）。
- 生成器：`python3 scripts/regen_adr_index.py --check` exit 0（543 行）；编号 001–543 连续；全部链接可达。
- docs 校验：`scripts/verify-framework.sh` 14/14/0。
- 全量测试：（本轮全量结果见下“基线比对”）。

## 基线比对

- 全量（本轮，`hidden_files/full_run_adr543.txt`）：**8220 passed / 0 failed**（上轮 8199/0，+21 恰为本轮新增测试）。基线 `fail_after.txt` 为空（仅注释行，无失败节点）；`compare_full_run.py`：基线节点 0、本轮失败节点 0、新增失败 0，可提交。覆盖跑（8220 passed，1 warning）与无覆盖跑（8220 passed，1 warning）结果一致，唯一 warning 为既有 tarfile DeprecationWarning，无覆盖引入的时序抖动。
- 结论：新增失败 0，可提交。

## 已知局限

- `get_segment` 的 `start >= len(self._text)` 一臂不可达（可观测意义上）：Python 切片对越界 start 恒为 `""`，无论守卫在不在结果都一样；变异探针 M21 已证实掏空后行为不变。守卫是纵深防御（防后人把切片改成索引访问后越界抛错），本轮不删该守卫、不改生产代码。另：本轮写测试时发现，若用 `(-1, 2)` / `(0, -3)` 这类输入，start < 0 与 length <= 0 两臂同样不可观测（切片结果恰好也是 `""`）；已把输入改成 `(-1, 5)`（无守卫得 `"c"`）与 `(0, -1)`（无守卫得 `"ab"`），使守卫可观测，探针 M19/M20 各抓 1 则。
- `src/` 整体仍约 80%（缺失与未走完数见 `hidden_files/coverage_adr543_src.txt`）：下一处缺口须以该表再选（如 90%+ 近失模块的下一处单点盲区；或 `load_rule` 非法 JSON traceback——ADR-524 已知局限，暂不收敛）。
- M16 一变抓 3 则：`check_day` 长度判改 `!= 8` 后，基本格式测试与两榜单测试同走该判据（合法日期也被拒收），属同一校验点的三重锁定，不是误报。
