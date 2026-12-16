# ADR-566: typing_adapter 完成态与载文段剩余单点盲区目标测试收口（Part 2b）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`typing_adapter.py`（打字统计 Qt 适配层，979 行）完成态与载文段 Part 2b 剩余单点盲区目标测试收口（`tests/test_adr566_src_gaps.py` 新增 24 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-565（其“下轮候选”点名 `typing_adapter.py` Part 2b 为下一处；本轮收口 Part 2 全部剩余缺口，`typing_adapter.py` 至此 100%）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-565 轮，`hidden_files/coverage_adr565_src.txt`）显示 `src/` 整体 87%（19780 句、2308 缺失、366 未走完弧），其中 `presentation/adapters/typing_adapter.py` 90%（593 句 / 55 缺失 / 13 未走完弧），剩余 55 缺失行全部落在 Part 2b 范围。
- 本轮只收完成态与载文段（`_check_typing_complete` / `shuffle_and_prepare` / `handleCommittedText` 剩余分支 / `handleLoadedText` / `handleLoadFailed` / `handleStartStatus`）；Part 2a（着色/信号/按键段）已由 ADR-565 收口。
- 本轮缺口逐项（ADR-565 轮全量报告）：
- `_check_typing_complete`：`if changed:` 假分支（225->228）、分片快照两行（237-238）、无会话上下文分支（251->257）、分片记录行（259）、未完成返回（269）。
- `shuffle_and_prepare`（298-310）：整段从未被测。
- `handleCommittedText`：只读早退（357）、暂停恢复三行（362-364）、append 路径空字符更新分支（382->381）、删除/替换着色分支（389-396）。
- `handleLoadedText`（408-428）：整段从未被测。
- `handleLoadFailed`（432-435）：整段从未被测。
- `handleStartStatus`：全新开始判定分支（453->456）、停止分支与 elif 分支（463-475）、只读变化发射行（478）。

## 决定

1. **新测试 `tests/test_adr566_src_gaps.py` +24 则**，分六组（完成态 6 则；乱序载文 2 则；提交剩余分支 5 则；载文初始化 3 则；载文失败 2 则；开始/停止状态机 6 则）：
- `_check_typing_complete` ×6：未就绪返 False / 字数未满返 False / 打满全文发 `typingEnded` + `historyRecordUpdated`、游标置空、只读锁定、会话停止（无 `slice_index`、无分片快照）；分片模式（`_slice_index = 0`）建 `_last_slice_stats` 快照（含 `slowChars`）、记录带 `slice_index: 0`；会话上下文在位时调 `complete_typing()`；只读已是 True 时 `set_read_only(True)` 返回 False、不发 `readOnlyChanged`。
- `shuffle_and_prepare` ×2：空文本返 None；非空返回（乱序文本，标题）——乱序是原文本的排列、标题原样返回，且 `prepare_for_text_load` 副作用成立（计时器停、会话停、只读锁定）。
- `handleCommittedText` ×5：只读态拒收提交（字数不动、无信号）；暂停 + 计时器停时重启计时器并清暂停；暂停 + 计时器在跑时不清暂停、照常计字；append 路径空字符更新不着色（Mock service 注入 `(0, "", False)` 单点更新）；删除路径重着色——已打两字保持灰、被删字改涂 `_no_fmt`（`_char_bg` 逐字断言）。
- `handleLoadedText` ×3：`None` 文档静默；正常载文初始化（总字数/目标文本/字数归零、会话停止、暂停清除、计时器停、只读解除并只发一次信号、上一轮着色清除、文本内容不变）；只读已是 False 时不发 `readOnlyChanged`。
- `handleLoadFailed` ×2：只读态下载文失败——游标置空、只读解除并发信号；非只读态下只置空游标、不发信号。
- `handleStartStatus` ×6：全新开始（计时器起、会话上下文 `start_typing`、退格/回改信号各发一次、`clear()` 归零键数）；暂停后恢复不清空已有成绩（字数与停表后新攒键数均保留）；停止保留暂停态、停计时器；已停止时再停走 `elif` 分支（信号再发一次）；已开始时再按开始是空操作（字数不动、无信号）；只读态下调用解除只读并发信号。
2. **测试夹具**：真实 `TypingService`（`CharStatsService` + `NoopCharStatsRepository` 隔离写盘，断言真实状态变化）；完成态的会话通知与载文文档用 MagicMock（只断言委托与守卫行为）；`QTextDocument` 用真实对象（离屏，`QGuiApplication` 由模块级 fixture 提供）；append 路径空字符更新分支用 MagicMock service 注入单点更新（真实 service 的 append 路径 `char` 恒为目标文本的真实字符，不可达，见已知局限）；`clear()` 是否执行用 `key_stroke_count` 观测（`clear()` 不重置 `char_count`，见已知局限）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr566_src_gaps.py` **24 passed**（首轮 18 过：5 处是测试代码自身的解包笔误（`_make_adapter` 返回单个 adapter 却按元组解包）+ 1 处 `toHtml()` 计数断言写错——Qt 把相邻同色字符并进同一个 span，计数是 span 数不是字符数，改逐字 `_char_bg` 断言后 23 过；再 1 处是 `_no_fmt` 写显式 `background-color:transparent` span，灰色计数改计 `#808080` 后 24 全过）。
- 变异探针（`hidden_files/probe_adr566_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr566_src_gaps.log`）：
- 变异 **32 个：抓获 32，预期无操作 0，问题 0**。首轮抓获 29，漏网 3 处均为测试可观测性缺口而非生产问题：D4（`handleLoadedText` 去掉 `clear()`——`set_total_chars` 已把 `char_count` 归零，`clear()` 是否执行须用 `key_stroke_count` 观测）、F2（`handleStartStatus` 全新开始判定取反——`clear()` 不重置 `char_count`，全新开始与暂停恢复的区分须用停表后新攒的 `key_stroke_count` 观测）、F3（停止分支去掉 `_second_timer.stop()`——该测试此前从未启动计时器，停表不可观测，改为先停后启再停）；三处补测后第二轮 32 全抓获，无漏网、无补测（A1 抓获 4 则、F5 抓获 3 则、A2/A3/A4/A5/B1/C3/D2/D3/D5/E1/E2/F2/F4 各抓获 2 则，其余各抓获 1 则）。
- 全量：**9061 passed / 0 failed**（上轮 9037/0，+24 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑同为 9061 passed / 0 failed（`hidden_files/coverage_adr566_full_run.log`）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`typing_adapter.py` 90%→**100%**（55→0 缺失，13→0 未走完弧），Part 2 至此全部收口；`src/` 整体 87%（19780 句、2308→2253 缺失、366→353 未走完弧）。与 ADR-565 轮相比：缺失行 2308→2253（−55）、未走完弧 366→353（−13），恰为本轮收口的 Part 2b 缺口。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `toHtml()` 把相邻同色字符并进同一个 span：`background-color` 出现次数是 span 数不是字符数；逐字断言须用 `_char_bg`（游标放到 `pos + 1` 读格式，ADR-565 已记）。
- `_no_fmt` 是显式透明背景的格式：`_color_char_at(pos, _no_fmt)` 会在 HTML 里留下一个 `background-color:transparent` 的 span；“被删字已清除”须断言该字不是灰色（`_char_bg != "#808080"`）与灰色计数，而不能断言 `background-color` 出现次数为 0。
- append 路径空字符更新分支（382->381）在真实 service 下不可达：append 路径的 `char` 取自 `state.plain_doc[pos]`，恒为真实字符；本轮用 MagicMock service 注入 `(pos, "", False)` 单点更新覆盖该分支，只断言适配器的守卫行为。
- `clear()` 不重置 `char_count` 与 `wrong_char_count`（`TypingService.clear` 文档字符串有言：由 `set_total_chars` 隐式归零，避免 QML 侧尚未完成的 onTextChanged 事件算出负位置）；`handleLoadedText` 与 `handleStartStatus` 里 `clear()` 是否执行，须用 `key_stroke_count`（或 `time` 等 `clear()` 专属归零量）观测，不能用 `char_count`。
- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- 按全量覆盖报告 `src/` 缺失最多的模块另行点名（本轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 193、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
