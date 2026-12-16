# ADR-564: typing_adapter 代理/属性段剩余单点盲区目标测试收口（Part 1）

<!-- 状态: accepted | 决策日期: 2026-12-05 | 最后验证: 2026-12-05 -->

> 日期：2026-12-05 ｜ 状态：已接受 ｜ 范围：`typing_adapter.py`（打字统计 Qt 适配层，979 行）代理/属性段剩余单点盲区目标测试收口（`tests/test_adr564_src_gaps.py` 新增 60 则）+ 文档同步；生产代码一字未动，QML 一字未动
> 前置：ADR-563（其“下轮候选”点名 `typing_adapter.py` 为下一处最顺手的纯逻辑模块）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-563 轮，`hidden_files/coverage_adr563_src.txt`）显示 `src/` 整体 86%（19780 句、2422 缺失、395 未走完弧），其中 `presentation/adapters/typing_adapter.py` 67%（593 句 / 169 缺失 / 42 未走完弧），是除 `bridge.py`（975 缺失，Qt 桥接巨文件、需分段）与 `ott_script_runner.py`（193 缺失）之外缺失最集中的模块。
- 本轮只收其中**代理/属性段**（纯委托层，约 73 缺失行 + 6 条 `->exit` 未走弧），Qt 着色与输入处理段（`_color_text` / `_codepoint_delta_from_utf16_delta` / `_clear_formatting` / `handleCommittedText` 着色环 / `handleLoadedText` / `handleLoadFailed` / `handleStartStatus` / `_check_typing_complete` 剩余分支等，约 96 缺失行）留待 Part 2——该段需 QTextDocument 夹具与完成态状态机搭建，单轮做不完，按任务规则拆为连贯子部分、下轮继续同一里程碑。
- 本轮缺口逐项（ADR-563 轮全量报告）：
- TypingService 只读属性（490/502/506/510/514/518/522/526/530/538/546）：`cursor_position` / `total_time` / `type_speed` / `key_stroke` / `code_length` / `wrong_num` / `backspace_count` / `correction_count` / `key_accuracy` / `typing_progress` / `plain_doc`——既有测试从未读过这些属性。
- 成绩网关代理（596/604/607/610/613/616/619）：`get_score_message` / `copy_score_message` / `get_score_text_options` / `is_score_text_item_enabled` / `set_score_text_item_enabled` / `get_score_text_slow_chars_limit` / `set_score_text_slow_chars_limit`——既有测试只以 `MagicMock(spec=ScoreGateway)` 注入网关，从未走适配器转发。
- 暂停控制（555/561/575/579-580/588-590/593）：`pauseTyping` 已暂停 / 无总字数 / 已打完三路早退与成功路径、`resumeTyping` 未暂停 / 已打完 / 成功路径、`toggleTypingPause` 双向、`setCursorPosition` 委托。
- 分片/会话代理（634-635/644-646/709/720/724/732-733/742-743/748/752-753/777-778/782-783/881/887/906-908/912-914/918-920/937-939/943-945/949-951/954-955/961/965-967/971-973）：`save_current_slice_metrics` / `get_slice_metrics` / `get_slice_criteria_text`（无 ctx 默认）/ `build_aggregate_score` / `copy_aggregate_score` / `setup_network_session` / `setup_custom_session` / `setup_clipboard_session` / `setup_shuffle_session` / `advance_slice` / `back_slice` / `get_current_slice_text`（无 ctx 默认）/ `get_shuffled_slice_text`（无 ctx 默认）/ `is_last_slice` / `should_retype` / `check_slice_result` / `key_stroke_decrease` / `speed_decrease` / `accuracy_decrease` / `decrease_metrics_on_fail` / `get_slice_status`（无 ctx 默认）/ `get_slice_pass_count` / `get_aggregate_data`。
- `->exit` 未走弧（629/639/737/896/901/978）：`reset_slice_pass_count` / `restore_slice_metrics` / `setup_local_session` / `set_session_slice_size` / `collect_slice_result` / `exit_slice_mode`——此前只在有 ctx 时被调用，从未走无 ctx 返回弧。

## 决定

1. **新测试 `tests/test_adr564_src_gaps.py` +60 则**，分五组（TypingService 只读属性 11 则；成绩网关代理 7 则；暂停控制 11 则；分片/会话代理 29 则；无 ctx 的 `->exit` 弧收口 2 则）：
- 只读属性 ×11：每则断言适配器属性值即 service 侧同一对象（`is` 断言，错指即抓获）。
- 成绩网关代理 ×7：`get_score_message` / `copy_score_message` 断言委托调用参数为 `service.score_data`；`get_score_text_options` / `is_score_text_item_enabled` 断言返回值即网关返回值、调用参数精确；`set_score_text_item_enabled` / `set_score_text_slow_chars_limit` 断言委托调用参数；`get_score_text_slow_chars_limit` 断言读网关属性。
- 暂停控制 ×11：`pauseTyping` 已暂停 / 未开始 / 总字数 0 / 已打完四路早退均返回 False 且不调 `service.stop()`，成功路径返回 True 且调 `stop()`、置 `_is_paused`、计时器未激活；`resumeTyping` 未暂停 / 已打完（清暂停标记后返回 False）/ 成功路径（调 `start()`、清暂停标记）；`toggleTypingPause` 运行态→暂停、暂停态→恢复双向；`setCursorPosition` 断言委托参数。
- 分片/会话代理 ×29：`save_current_slice_metrics` 有 ctx 写回 per-slice 指标、无 ctx 静默；`get_slice_metrics` 有 ctx 返回第 1 片字典、越界 None、无 ctx None；`get_slice_criteria_text` / `get_current_slice_text` / `get_shuffled_slice_text` / `get_slice_status` 无 ctx 返回 `""`；`build_aggregate_score` / `copy_aggregate_score` 断言网关委托与返回值；`setup_network_session` / `setup_custom_session` / `setup_clipboard_session` / `setup_shuffle_session` 以真实 ctx 断言 `_source_mode` / `_text_id` / `phase`；`advance_slice` / `back_slice` 推进/回退到边界停住、无 ctx 静默；`is_last_slice` / `should_retype` / `check_slice_result` / 三个 decrease 属性 / `get_slice_pass_count` / `get_aggregate_data` 各断言有 ctx 与无 ctx 两路；`decrease_metrics_on_fail` 有 ctx 时三指标按降击值下降并写回 per-slice 指标、无 ctx 静默。
- `->exit` 弧收口 ×2：`test_setup_session_proxies_without_context_are_noop`（四个 setup_* 无 ctx 静默，补 732/742/747/752 的 `->exit` 弧——此前全量报告里这些方法从未被调用，首轮有 ctx 调用后才显出该弧）；`test_no_context_session_proxies_are_noop`（reset / restore / setup_local / slice_size / collect / exit 六处无 ctx 静默，补 629/639/737/896/901/978 的 `->exit` 弧）。
2. **测试夹具**：`_make_adapter(service, gateway, ctx)`（service / gateway 缺省 MagicMock）；`_make_started_service(total_chars, char_count)`（已开始未打完的 service mock，供暂停/恢复路径）；分片会话沿用既有 `_make_ctx`（9 字符 / slice_size 3 → 3 片）；真实 `TypingSessionContext` 断言状态变化，MagicMock 只断言委托关系。QTimer 无 QApplication 也可构造与启停（定向跑已验证，`resumeTyping` 成功路径调 `_second_timer.start()` 不抛异常）。
3. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr564_src_gaps.py` **60 passed**（首轮即全过）。
- 覆盖率：定向覆盖跑（ADR-564 60 则 + 既有 `tests/test_typing_adapter.py` 15 则，共 75 则）后 `typing_adapter.py` 49%——定向跑只含本文件相关测试，其余覆盖来自桥接/和弦等测试文件，全量覆盖为准——`typing_adapter.py` 67%→**82%**（169→94 缺失，42→27 未走完弧），缺失 −75、未走完弧 −15；`src/` 整体 86%→**87%**（19780 句、2422→2347 缺失、395→380 未走完弧）。剩余 94 缺失行全部落在 Part 2 范围（Qt 着色与输入处理段），本轮代理/属性段缺口已清零（全量报告里不再出现 490/502/506/510/514/518/522/526/530/538/546/555/561/575/579-580/588-590/593/596/604/607/610/613/616/619/634-635/644-646/709/720/724/732-733/742-743/748/752-753/777-778/782-783/881/887/906-908/912-914/918-920/937-939/943-945/949-951/954-955/961/965-967/971-973 及 629/639/737/896/901/978 六条 `->exit` 弧）。
- 变异探针（`hidden_files/probe_adr564_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr564_src_gaps.log`）：
- 变异 **26 个：抓获 26，预期无操作 0，问题 0**。首轮即全抓获，无漏网、无补测（M12 边界收窄抓获 2 则、M14 双向对调抓获 2 则，其余各抓获 1 则）。
- 全量：**8995 passed / 0 failed**（上轮 8935/0，+60 恰为新增测试），compare_full_run.py 新增失败 0；覆盖跑首轮 8993 passed / 2 failed，2 失败均为 ADR 索引未同步（本轮新增 ADR-564 后、生成索引前跑的覆盖跑），索引生成后针对性重跑 `tests/test_adr480_adr_index_generator.py` 10 passed；索引同步后覆盖重跑与无覆盖跑一致（8995 passed / 0 failed，见 `hidden_files/coverage_adr564_full_run2.log`）；唯一 warning 为既有 tarfile DeprecationWarning。
- 全量覆盖：`src/` 整体 87%（19780 句、2347 缺失、380 未走完弧）。与 ADR-563 轮相比：缺失行 2422→2347（−75）、未走完弧 395→380（−15）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批：497/342/408/183/153/216 文件，added 2，removed 0），状态 prepared_not_pushed；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页。本轮未实际推送、未烧审批卡。
- hub：HEAD c525c27 未变，工作树干净（本轮未动）；texts：HEAD 52f9bb3 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `fcntl` 导入回退（10–11 行）仍是 coverage 盲区（ADR-558 已记）：子进程测试验证了语义，但 coverage.py 看不到子进程执行，全量覆盖报告里这两行仍列为缺失；不是真实缺口，生产代码未改。
- 本机以 root 运行：写盘断言一律用“目标文件存在与否 + 重载验证”，不用 mtime / 权限；桩只用于既有测试，不用于本轮新测试。
- 定向覆盖跑只反映本文件相关测试文件的覆盖（49%），不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `typing_adapter.py` Part 2：Qt 着色与输入处理段（`_color_text` 94/96/101/103-104/108/119、`_codepoint_delta_from_utf16_delta` 负向分支 131-141、`_color_char_at` 146、`_clear_formatting` 153-157、`sync_penalized_speed` 169-172、`_emit_typing_signals` 195-196/199-200、`_check_typing_complete` 237-238/259/269、`shuffle_and_prepare` 298-310、`handlePressed` 318-319、`handleCorrection` 342-346、`handleCommittedText` 357/362-364/389-396、`handleLoadedText` 408-428、`handleLoadFailed` 432-435、`handleStartStatus` 463-475/478），需 QTextDocument 夹具与完成态状态机搭建。
- 其后：按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-563 轮：`bridge.py` 975 缺失需分段、`ott_script_runner.py` 193、`global_key_listener.py` 151 平台相关、`registry_adapter.py` 87；`runtime_config.py` 只剩 fcntl 盲区 10–11 行）。
- 或 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
