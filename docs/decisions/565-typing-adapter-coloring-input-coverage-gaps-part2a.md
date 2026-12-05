# ADR-565: typing_adapter Qt 着色与输入处理段剩余单点盲区目标测试收口（Part 2a）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`typing_adapter.py`（打字统计 Qt 适配层，979 行）Qt 着色与输入处理段 Part 2a 剩余单点盲区目标测试收口（`tests/test_adr565_src_gaps.py` 新增 42 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-564（其“下轮候选”点名 `typing_adapter.py` Part 2 为下一处；本轮是 Part 2 的第一部分）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-564 轮，`hidden_files/coverage_adr564_src.txt`）显示 `src/` 整体 87%（19780 句、2347 缺失、380 未走完弧），其中 `presentation/adapters/typing_adapter.py` 82%（593 句 / 94 缺失 / 27 未走完弧），是除 `bridge.py`（975 缺失，Qt 桥接巨文件、需分段）与 `ott_script_runner.py`（193 缺失）之外缺失最集中的模块。
- 本轮只收其中**着色核心 + 信号发射变化分支 + 按键处理段**（`_color_text` / `_codepoint_delta_from_utf16_delta` / `_color_char_at` / `_clear_formatting` / `sync_penalized_speed` / `_emit_typing_signals` 变化分支 / `handlePressed` / `handleBackspace` / `handleCorrection` / `recordPunctKey`，约 39 缺失行 + 14 条未走完弧）；**完成态与载文段**（`_check_typing_complete` / `shuffle_and_prepare` / `handleCommittedText` / `handleLoadedText` / `handleLoadFailed` / `handleStartStatus`，约 55 缺失行）留待 Part 2b——该段需完成态状态机与载文流程搭建，单轮做不完，按任务规则拆为连贯子部分、下轮继续同一里程碑。
- 本轮缺口逐项（ADR-564 轮全量报告）：
- `_color_text` 守卫（94/96/101/103-104/108）：无游标 / 无文档 / 负起始位 / `cursor.document()` 为 None / `RuntimeError` / 越界五路早退从未被测。
- `_codepoint_delta_from_utf16_delta`（119/124->129/131-141）：零增长、`grow_length` 超出字符串总长度（正向循环跑完不 break）、负向分支整段从未被测。
- `_color_char_at`（146）：越界早退从未被测。
- `_clear_formatting`（153-157）：整段从未被测。
- `sync_penalized_speed`（169-172）：整段从未被测。
- `_emit_typing_signals` 变化分支（195-196/199-200）：退格 / 回改计数变化时发信号的两路从未被测。
- `handlePressed`（315->exit/318-319）：未开始早退、暂停态重启计时器两路从未被测。
- `handleBackspace`（331->exit）：未开始早退从未被测。
- `handleCorrection`（342-346）：整段从未被测。
- `recordPunctKey`（349->exit）：未开始早退从未被测。

## 决定

1. **新测试 `tests/test_adr565_src_gaps.py` +42 则**，分十组（`_color_text` 9 则；`_codepoint_delta_from_utf16_delta` 9 则；`_color_char_at` 4 则；`_clear_formatting` 2 则；`sync_penalized_speed` 2 则；`_emit_typing_signals` 4 则；`handlePressed` 5 则；`handleBackspace` 3 则；`handleCorrection` 2 则；`recordPunctKey` 2 则）：
- `_color_text` ×9：无游标 / 无文档 / 负起始位 / `document()` 为 None / `document()` 抛 `RuntimeError` / 范围越界 / 起始位等于文档长六路早退均不断言游标移动与着色；成功路径断言游标移到 `begin_pos + n`、区间内字符背景为灰（`#808080`）、区间外不变；`begin_pos + n == doc_len` 守卫边界用 mock 游标断言三调用（`setPosition(3)` / `setPosition(4, KeepAnchor)` / `setCharFormat`）。
- `_codepoint_delta_from_utf16_delta` ×9：零增长返 0；正向 BMP 到界停住、星号字符按 2 个 UTF-16 单位计 1 个码点、超出总长度时循环跑完返回全部码点数；负向 BMP、负向星号（按 UTF-16 单位倒序走）、倒序与正序在 `"😀a"` 上结果不同（退 2 单位是 2 个码点，正向是 1 个）、超出光标前文本时返回全部码点数、光标前为空时返 0。
- `_color_char_at` ×4：负位置 / 越过末尾静默；星号字符着 2 个 UTF-16 单位（游标终点 `qt_pos + qt_len`）；星号后字符按 Qt 位置着色（`qt_pos` 为 3 不是码点位置 2）。
- `_clear_formatting` ×2：无文档静默；有文档时着色清除、文本不变（`toHtml()` 无 `background-color`）。
- `sync_penalized_speed` ×2：真实 service 时同步方法被调且信号发出；无该方法的 service 替身时跳过同步、只发信号。
- `_emit_typing_signals` ×4：退格 / 回改变化各发一次、第二次静默；无变化时两信号均不发；两路同变时两信号同发。
- `handlePressed` ×5：未开始静默；已开始计键并发信号；暂停 + 计时器停时重启计时器并清暂停；暂停 + 计时器在跑时不清暂停、照常计键；和弦模式不计物理键。
- `handleBackspace` ×3：未开始静默；已开始只计退格不计键；和弦模式补计一次逻辑键。
- `handleCorrection` ×2：未开始静默；已开始计回改并发信号。
- `recordPunctKey` ×2：未开始静默；已开始委托 service（`last_punct_key_code` 落值）。
2. **测试夹具**：真实 `TypingService`（`CharStatsService` + `NoopCharStatsRepository` 隔离写盘，断言真实状态变化）；`_codepoint_delta` 负向分支与 `_color_text` 的 `document()` 异常分支用 MagicMock service / cursor（只断言委托与守卫行为）；`QTextDocument` 用真实对象（离屏，`QGuiApplication` 由模块级 fixture 提供）；`_char_bg` 读格式时游标放到 `pos + 1`（`QTextCursor.charFormat()` 取游标前一字符的格式，见已知局限）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr565_src_gaps.py` **42 passed**（首轮 38 过，4 则因 `_char_bg` 读格式位置取错——游标在 `pos` 时 `charFormat()` 取不到该字符，改放 `pos + 1` 后全过；另 1 则边界断言先写错了 Qt 有效位置，改 mock 游标断言调用后全过）。
- 覆盖率：`typing_adapter.py` 82%→**90%**（94→55 缺失，27→13 未走完弧），缺失 −39、未走完弧 −14；`src/` 整体 87%（19780 句、2347→2308 缺失、380→366 未走完弧）。剩余 55 缺失行全部落在 Part 2b 范围（完成态与载文段），本轮着色/信号/按键段缺口已清零（全量报告里不再出现 94/96/101/103-104/108/119/124->129/131-141/146/153-157/169-172/195-196/199-200/315->exit/318-319/331->exit/342-346/349->exit）。
- 变异探针（`hidden_files/probe_adr565_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr565_src_gaps.log`）：
- 变异 **28 个：抓获 28，预期无操作 0，问题 0**。首轮即全抓获，无漏网、无补测（A5 抓获 6 则、A1/B4/B5 各抓获 4 则，其余各抓获 1–3 则；D2 变异使解释器崩溃而非干净失败——`QTextCursor(None)` 段错误，仍计抓获，见已知局限）。
- 全量：**9037 passed / 0 failed**（上轮 8995/0，+42 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑同为 9037 passed / 0 failed（`hidden_files/coverage_adr565_full_run.log`）；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 87%（19780 句、2308 缺失、366 未走完弧）。与 ADR-564 轮相比：缺失行 2347→2308（−39）、未走完弧 380→366（−14）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `QTextCursor.setPosition` 有效范围是 `[0, characterCount() - 1]`，不是 `_color_text` 注释写的 `[0, characterCount]`：实测文档 `"abc"`（`characterCount()` 4）上 `setPosition(4)` 报 `QTextCursor::setPosition: Position '4' out of range` 并原地不动。`begin_pos + n == doc_len` 的边界情形在生产路径不可达（`_color_char_at` 的 `qt_pos + qt_len` 永不超过 UTF-16 文本长），故行为无影响；注释不准确，记为后续清理候选，本轮测试专轮不碰生产代码。
- `QTextCursor(None)` 使解释器崩溃（段错误）而非抛 Python 异常：D2 变异（`_clear_formatting` 守卫取反）下 pytest 进程直接崩溃，探针仍以 rc != 0 计抓获。生产路径有守卫，`None` 永远到不了构造处。
- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `typing_adapter.py` Part 2b：完成态与载文段（`_check_typing_complete` 225->228/237-238/251->257/259/269、`shuffle_and_prepare` 298-310、`handleCommittedText` 357/362-364/382->381/389-396、`handleLoadedText` 408-428、`handleLoadFailed` 432-435、`handleStartStatus` 453->456/463-475/478），需完成态状态机与载文流程搭建。
- 其后：按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-564 轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 193、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`runtime_config.py` 只剩 fcntl 盲区 10–11 行）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
