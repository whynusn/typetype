# ADR-610: char_stat.py 与 char_daily_stat.py 剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-07 | 最后验证: 2026-12-07 -->

> 日期：2026-12-07 ｜ 状态：已接受 ｜ 范围：`char_stat.py` 与 `char_daily_stat.py` 剩余单点盲区目标测试收口（`tests/test_adr610_src_gaps.py` 新增 51 则）；生产代码零改动；QML 一字未动
> 前置：ADR-609（其全量报告点名两实体各 7 行缺失并列最多）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-609 轮）显示 `src/backend/models/entity/char_stat.py` 82%（55 句 / 7 缺失 / 7 未走完弧）与 `src/backend/models/entity/char_daily_stat.py` 82%（54 句 / 7 缺失 / 7 未走完弧），并列全仓 src/ 缺失最多。
- 分类结论（本轮实测）：**全部可测，无平台/网络残留**。两实体均为纯 dataclass：无 I/O、无平台分支；`accumulate` 的 `last_seen` 只断言格式（`strptime` 可解析），不锁具体时间值；`merge`/`add` 的 `last_seen` 取 max 是字符串比较，无时间依赖；`to_dict` 的 1 位取整是纯算术。定向覆盖跑（本文件单文件子集）实测两文件 0 缺失、0 未走完弧，与全量报告逐行一致。
- 本轮缺口逐项（ADR-609 轮全量报告），按方法分组：
- `CharStat.__post_init__`：24（空 char 校验）、26（多字 char 校验）、28（char_count 负值钳制）、30（error_char_count 负值钳制）、32（total_ms 负值钳制）。
- `CharStat.error_rate`：65（零计数 `return 0.0`）。
- `CharStat.merge`：74（异字校验）。
- `DailyCharStat.__post_init__`：31（空 char 校验）、33（多字 char 校验）、35（char_count 负值钳制）、37（error_char_count 负值钳制）、39（total_ms 负值钳制）。
- `DailyCharStat.avg_ms`：62（零计数 `return 0.0`）。
- `DailyCharStat.error_rate`：68（零计数 `return 0.0`）。
- 附带（非报告缺口，子集自闭合所需直接锁）：`CharStat.accumulate` 的 min/max 更新四路与 +500 罚时、`avg_ms` 非零、`error_rate` 非零、`merge` 的 max 取值/min 忽略 0 取小四路/`last_seen` 取最新、`to_dict` 1 位取整；`DailyCharStat.accumulate` 同款四路 + 罚时、`avg_ms`/`error_rate` 非零、`add` 的相加语义/min 忽略 0 取小四路/day 格式校验、`to_dict` 1 位取整。

## 决定

1. **新测试 `tests/test_adr610_src_gaps.py` +51 则**，分 4 组：
- A CharStat 缺口直锁 ×7：A1 空 char → `ValueError("char cannot be empty")`（24）；A2 多字 char → `ValueError("char must be exactly one character")`（26）；A3 `char_count=-5` → 钳制 0（28）；A4 `error_char_count=-2` → 钳制 0（30）；A5 `total_ms=-3.5` → 钳制 0.0（32）；A6 零计数 `error_rate` → 0.0（65）；A7 异字 `merge` → `ValueError("Cannot merge different chars")`（74）。
- B DailyCharStat 缺口直锁 ×7：B1 空 char → ValueError（31）；B2 多字 char → ValueError（33）；B3 `char_count=-5` → 0（35）；B4 `error_char_count=-2` → 0（37）；B5 `total_ms=-3.5` → 0.0（39）；B6 零计数 `avg_ms` → 0.0（62）；B7 零计数 `error_rate` → 0.0（68）。
- C CharStat 其余表面直锁 ×15：C1 首次正确击键（count/total/min/max 齐更新，`last_seen` 可解析）；C2 更小正确值更新 min；C3 更大正确值更新 max 不动 min；C4 错误击键 +500 罚时且不更新 min；C5 错误大耗时更新 max；C6 零计数 `avg_ms` → 0.0；C7 非零 `avg_ms`（4 次 / 850ms → 212.5）；C8 非零 `error_rate`（4 次 / 1 错 → 25.0）；C9 `merge` 取 max（count/error/total/max 四值）；C10 `merge` min 四路参数化（self 0 采纳对方 / 对方 0 保留 self / 对方更小采纳 / 对方更大保留）；C11 `merge` 的 `last_seen` 取最新且不回退；C12 `to_dict` 全字典等值锁 1 位取整（errorRate/avgMs 33.3、minMs 12.3、maxMs 56.8）。
- D DailyCharStat 其余表面直锁 ×21：D1–D5 `accumulate` 同 C1–C5（无 `last_seen`）；D6 非零 `avg_ms`（212.5）；D7 非零 `error_rate`（25.0）；D8 `add` 相加语义（count/error/total 相加、min 取小、max 取大）；D9 `add` min 四路参数化；D10 异 day `add` → ValueError；D11 异 char `add` → ValueError；D12 day 格式校验 6 值参数化（`""` / `"2026-12-0"` / `"2026-12-07x"` / `"2026/12-07"` / `"2026-12/07"` / `"20261207"`）；D13 合法 day 正常构造；D14 `to_dict` 全字典等值锁 1 位取整（avgMs 41.2、totalMs 123.5）。
2. **测试夹具**：`_accumulated` / `_daily_accumulated` 两个小助手，按 `(ms, is_error)` 序列驱动 `accumulate`；`last_seen` 只断言 `strptime` 可解析；`to_dict` 用全字典等值锁死 1 位取整；`merge`/`add` 的 min 四路用 `pytest.mark.parametrize` 各 4 项。
3. **覆盖率**：`char_stat.py` 82%→100%（55 句 / 0 缺失 / 0 未走完弧）；`char_daily_stat.py` 82%→100%（54 句 / 0 缺失 / 0 未走完弧）。

## 验证

- 目标测试 51 passed；定向覆盖跑实测两文件 0 缺失、0 未走完弧；`--source` 用 `src`（ADR-608 教训：模块级 `--source` 不计量，须先删 `.coverage`）。
- ruff check 全仓通过；ruff format --check 通过（初版 1 文件待格式化，已按 `ruff format` 修后复查通过）。
- 变异探针 `hidden_files/probe_adr610_src_gaps.py`：28 个，抓获 28，预期无操作 0，问题 0（日志 `hidden_files/probe_adr610_src_gaps.log`）；探针全程恢复校验哈希一致；探针脚本无反斜杠（`py_compile` + 反斜杠计数 0 校验）。
- 全量初轮曾 17 failed（10665 passed / 17 failed）：根因是探针 P13 等长变异（`/` 改 `*`）在同一秒内恢复，CPython 的秒级 mtime + 文件大小校验把变异版字节码当作有效缓存（stale .pyc），全量跑导入的 `avg_ms` 仍是变异版（`total*count`），与本轮改动本身无关。已删 `src/backend/models/entity/__pycache__`、探针脚本加固为每轮恢复后删目标模块 `.pyc`，并补 D12 长度单犯用例（见决策记录）；加固后探针重跑仍 28/28、探针后导入验证 `avg_ms` 正确，随后重跑全量（见下）。
- 全量（覆盖跑，重跑）：10683 passed / 0 failed / 1 warning（上轮 10632 passed / 0 failed；总数 10683 = 10632 + 51 新增，吻合）。compare_full_run.py 新增失败 0；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：char_stat.py 82%→100%（7→0 缺失、7→0 未走完弧）；char_daily_stat.py 82%→100%（7→0 缺失、7→0 未走完弧）；src/ 整体 99%（49→35 缺失、22→8 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（与 ADR-609 轮相同）。

## 已知局限

- 各测试只锁两实体自身的校验、钳制、累积、合并与序列化语义，不覆盖仓库层落库往返（SQLite 往返由既有 `test_char_stats_repository.py` 覆盖）与 QML 展示（既有 ui_probe 场景覆盖）。
- `accumulate` 的 `last_seen` 只断言格式可解析，不锁具体时间值（时间依赖，不可断言）；`merge` 的 `last_seen` 取 max 断言用固定字符串，不依赖真实时间。
- `CharStat.__post_init__` 的 `not self.char` 空值分支与长度分支在行为上部分重叠（空串同时触犯两条校验）：A1 用 `pytest.raises(match="char cannot be empty")` 锁死先触发的空值分支；变异 P01（空值分支关掉）下长度分支会报另一条消息，测试仍能抓获。
- `DailyCharStat` 的 `not self.day` 空值分支与长度分支同款重叠：`""` 同时触犯两条，D12 的 `""` 用例锁的是整条复合条件；探针未对 `not self.day` 单独变异（长度分支已兜底 `""`，单独关掉空值分支不改变任何可观测行为）。
- 下轮候选：按全量覆盖报告 src/ 缺失最多者点名（本轮全量报告：qt_async_executor.py 6 行、noop_char_stats_repository.py 6 行、load_trainer_segment_usecase.py 6 行，三者并列；均需先分类可测与平台/网络残留；以本轮全量报告重排为准）。

## 决策记录

- 本轮只加测试、不改生产代码与 QML：两实体的缺失全部是“从未被驱动的分支与方法”，不是“行为错误”，按 ADR-532 模式以目标测试收口，不动实现。
- 两文件并列缺失最多（各 7 行 + 7 弧）且为同构姊妹实体（累计口径 vs 日口径），本轮合并为一个 ADR 收口；下轮仍按全量报告缺失最多者点名。
- D12 参数化里 `"2026/12-07"` 只触犯 day[4] 校验（[7] 位合法），与 `"2026-12/07"` 只触犯 day[7] 校验配对，使探针 P14/P27 各自可被单独抓获；若用 `"2026/12/07"`（两处同犯）则 P14 无法单独验证。同理，`"2026-12-0"` / `"2026-12-07x"` 只触犯长度校验（[4]/[7] 位合法），使 P28 可被单独抓获——初版 D12 的 `"2026-1-07"` 同时触犯长度与 day[7]，P28 在第一轮探针里是被 stale .pyc 误报为抓获的，加固探针重跑才暴露此缺口，已补正。
- 变异探针必须每轮恢复后删目标模块 `.pyc`：CPython 的 `.pyc` 校验只看秒级 mtime 与源文件大小，等长单字符变异在同一秒内恢复后，缓存的变异版字节码仍被当作有效——文件哈希校验查不出来，只有导入行为能暴露。探针脚本已加 `_drop_pyc`（每轮恢复后 + 循环结束后再扫一遍）；该教训亦记入 `AGENTS.md` §8（单字符等长变异 + 同秒恢复 = stale .pyc）。
- C/D 组把两实体其余公开表面一并直锁，是为让定向覆盖子集自闭合（单文件子集即 100%），后轮定向覆盖不再依赖全量带到——与 ADR-609 的 H 组同款做法。
