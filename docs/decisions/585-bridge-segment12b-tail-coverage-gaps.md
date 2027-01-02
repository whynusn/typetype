# ADR-585: bridge.py 分段十二下（文件末尾）剩余单点盲区目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段十二下（行 3891–4370，文件末尾：`loginWenlai` / `logoutWenlai` / `loadNextWenlaiSegment` 早退 / `loadPrevWenlaiSegment` / 晴发文刷新与配置 / `requestAiText` / AI 属性与更新 Slot / 字体管理与两个文件对话框 / 键盘设备选择 / 打字历史属性组与 `setTypingHistoryMaxRecords` / `_save_reader_font_path`）剩余单点盲区目标测试收口（`tests/test_adr585_src_gaps.py` 新增 96 则）；生产代码零改动；QML 一字未动
> 前置：ADR-584（其“下轮候选”点名分段十二下）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-584 轮）显示 `src/backend/presentation/bridge.py` 91%（2423 句 / 170 缺失 / 3 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮收分段十二下（行 3891–4370，即文件末尾），收完后 `bridge.py` 全文件 100% 覆盖缺口清零（除平台相关残留外，见已知局限）。
- 本轮缺口逐项（ADR-584 轮全量报告），按 Slot 分组：
- `loginWenlai`（3892）：3893–3894 从未直接驱动。`logoutWenlai`（3897）：3898–3899 从未直接驱动。
- `loadNextWenlaiSegment`（3909）：只缺 3911 早退分支（适配器为空 / 正在加载一路全无；3910 守卫与 3912–3913 已有覆盖）。
- `loadPrevWenlaiSegment`（3926）：3927–3930 从未直接驱动（整个 Slot 从未被调用）。
- `refreshWenlaiDifficulties`（3936）：3937–3938 从未直接驱动。`refreshWenlaiCategories`（3941）：3942–3943 从未直接驱动。
- `updateWenlaiConfig`（3946）：3955–3956 从未直接驱动（调用起始行；3957–3963 为同一语句的续行）。
- `requestAiText`（3970）：3972–3974 从未直接驱动（整个 Slot 从未被调用）。
- AI 属性组：`aiTextLoading`（3978）、`aiBaseUrl`（3982）、`aiModel`（3986）、`aiApiFormat`（3990）、`aiMaxChars`（3996）、`hasAiApiKey`（4000）六个 Property 从未被读取。
- `updateAiApiKey`（4003）：4004–4006 从未直接驱动。`updateAiBaseUrl`（4009）：4010–4011、`updateAiModel`（4014）：4015–4016、`updateAiApiFormat`（4019）：4020–4021、`updateAiMaxChars`（4024）：4025–4026 各从未直接驱动。
- `readerFontPath`（4033）：4035 从未被读取。`setReaderFontPath`（4038）：4039–4047 从未直接驱动。
- `loadFonts`（4050）：4051–4052、`addFont`（4055）：4056–4057 各从未直接驱动。`removeFont`（4060）：4061–4074 从未直接驱动。
- `openFontFileDialog`（4077）：4079–4088 从未直接驱动。`openTextFileDialog`（4091）：4093–4131 从未直接驱动（含 20 行 / 4096 字节双截断与 OSError 兜底）。
- `_apply_device_markers`（4187）：只缺 4190（无监听器原样返回）与 4197（手动模式 `selected` 分支）；其余行已有覆盖。
- `hasManualKeyboardDevices`（4204）：4206–4208 从未被读取。`setKeyboardDevices`（4211）：4213–4217、`resetKeyboardAutoDetect`（4220）：4222–4225 各从未直接驱动。
- `loadTypingHistory`（4234）：4236–4237 从未直接驱动。`setTrendRange`（4240）：4242–4245 从未直接驱动。
- 打字历史属性组：`typingHistoryCount`（4249–4251）、`typingHistoryAverageSpeed`（4255–4257）、`typingHistoryMaxSpeed`（4261–4263）、`typingHistoryAverageKeyAccuracy`（4267–4269）、`typingHistoryTotalChars`（4273–4275）、`typingHistoryTotalTimeSeconds`（4280–4282）、`typingHistoryTotalErrorChars`（4287–4289）、`typingHistoryTotalCorrectChars`（4294–4296）、`typingHistoryMaxPeakSpeed`（4301–4303）、`typingHistoryAverageAccuracy`（4308–4310）、`typingHistoryAveragePeakSpeed`（4315–4317）、`typingHistoryRecords`（4321–4323）、`typingHistoryDailyTrend`（4327–4329）、`typingHistoryMaxRecords`（4333–4335）十四个 Property 从未被读取。
- `setTypingHistoryMaxRecords`（4338）：4340–4355 从未直接驱动（含超限截断与落盘）。
- `_save_reader_font_path`（4368）：4370 从未直接驱动（`_load_reader_font_path` 已有覆盖）。

## 决定

1. **新测试 `tests/test_adr585_src_gaps.py` +96 则**，分 26 组：
- A `loginWenlai` ×2：适配器为空静默无操作、在时 `login(username, password)` 被调且参数正确。
- B `logoutWenlai` ×2：适配器为空静默无操作、在时 `logout()` 被调。
- C `loadNextWenlaiSegment` ×2：只补 3911 早退——适配器为空、`text_loading` 为真时各一则，均不断言 `prepare_for_wenlai_load` / `loadNextSegment` 被调。
- D `loadPrevWenlaiSegment` ×3：适配器为空早退、加载中早退、成功时 `prepare_for_wenlai_load(bridge)` 与 `loadPrevSegment()` 各调一次。
- E `refreshWenlaiDifficulties` ×2：适配器为空静默无操作、在时 `refreshDifficulties()` 被调。
- F `refreshWenlaiCategories` ×2：同 E，`refreshCategories()`。
- G `updateWenlaiConfig` ×2：适配器为空静默无操作、在时 `updateConfig` 以 6 个参数被调。
- H `requestAiText` ×2：适配器为空时 `prepare_for_text_load` 不被调、在时先 `prepare_for_text_load()` 再 `requestAiText()`。
- I AI 属性组 ×12：6 个 Property 各两则——缺省值（`aiTextLoading` False / `aiBaseUrl` "" / `aiModel` "" / `aiApiFormat` "openai_chat" / `aiMaxChars` 300 / `hasAiApiKey` False）与在值透传。
- J `updateAiApiKey` ×3：适配器为空返 False、在时返回值透传（True / False 各一则）且 `updateApiKey(api_key)` 被调。
- K `updateAiBaseUrl` / `updateAiModel` / `updateAiApiFormat` / `updateAiMaxChars` ×8：各两则——适配器为空静默无操作、在时对应方法以参数被调。
- L `readerFontPath` ×1：返回 `_reader_font_path` 状态值。
- M `setReaderFontPath` ×4：同值早退（不持久化、不发信号；非空与空路径各一则）、新值时状态更新 + `_save_reader_font_path` 持久化 + `readerFontPathChanged` 与 `readerFontUrlChanged` 各发一次（非空路径 URL 为 `file:///a/b.ttf`、空路径 URL 为 ""）。
- N `loadFonts` / `addFont` ×4：各两则——适配器为空静默无操作、在时对应方法被调。
- O `removeFont` ×4：适配器为空静默无操作、目标不存在时只调 `removeFont(name)`、删当前字体且有备用字体时先 `setReaderFontPath(备用路径)` 再删、删当前字体且无备用字体时只删。
- P `openFontFileDialog` ×3：对话框取消（`exec()` False）不添加、确认但无文件不添加、选中文件时 `addFont(files[0])`（只取首个）。
- Q `openTextFileDialog` ×7：取消不发信号、无文件不发信号、3 行小文件预览（CRLF 行尾被 `rstrip("\n\r")` 去掉）与路径信号、25 行文件只取前 20 行 + `... [仅显示前 20 行预览]`、单行超 4096 字节时 `... [预览截断，上传时传输完整文件]`、选中后文件被删时 `from_path` 报 `FileNotFoundError`（`OSError` 子类）走兜底、两信号均发 ""、21 行边界（20 行 + 标记）。
- R `_apply_device_markers` ×3：只补 4190 与 4197——无监听器时原样返回同一对象且不改内容、自动模式 `selected = active`、手动模式 `selected` 取自已选路径（与 `active` 独立）。
- S `hasManualKeyboardDevices` ×2：无监听器返 False、在时透传 `has_selected_devices()`。
- T `setKeyboardDevices` ×2：无监听器静默无操作、在时 `restart_with_selection` 以 `str()` 转换后的路径被调并发 `keyboardDevicesChanged`。
- U `resetKeyboardAutoDetect` ×2：无监听器静默无操作、在时 `restart_auto_detect()` 被调并发 `keyboardDevicesChanged`。
- V `loadTypingHistory` ×1：`typingHistoryChanged` 与 `typingHistorySummaryChanged` 各发一次。
- W `setTrendRange` ×3：合法值（`week` / `hour`）写入 `_trend_period` 并发信号、非法值回退 `"day"`。
- X 打字历史属性组 ×14：每属性一则、两路同则断言——网关为空返缺省（0 / 0.0 / [] / 2000）、在时透传（`get_count` / `get_summary` 各键 / `get_records(50)` / `get_trend(_trend_period)`；`typingHistoryMaxRecords` 另补 `runtime_config` 为空一路）。
- Y `setTypingHistoryMaxRecords` ×5：`_text_adapter` 为空早退、`runtime_config` 为空早退、无网关时只更新并发出信号、网关在且记录数未超限时只更新 `_max_records` 不落盘、超限时截断到上限并 `_store.save(data)`。
- Z `_save_reader_font_path` ×1：直调，`update_ui_config(reader_font_path=...)` 被调。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573–584）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_wenlai_adapter.text_loading` 缺省 False；`_typing_history_gateway` 缺省 None）；信号用 `connect` 抓取，只断言状态 / 信号 / 行为，不断言文案；`QFileDialog` 用手写假类（`FileMode.ExistingFile` 类属性 + `exec` / `selectedFiles` 可控）经 `monkeypatch.setattr("PySide6.QtWidgets.QFileDialog", ...)` 替换，不实例化真实对话框；`openTextFileDialog` 的真实文件读经 `tmp_path`，`from_path` 走真实 `charset_normalizer`（缺失文件报 `FileNotFoundError`，由 `except OSError` 兜底）；`removeFont` 的 `setReaderFontPath` 用实例属性 `MagicMock` 遮蔽以断言切换调用。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr585_src_gaps.py` **96 passed**（0.77s；ruff check 全过，ruff format --check 全过）。
- 变异探针（`hidden_files/probe_adr585_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr585_src_gaps.log`）：
- 变异 **57 个：抓获 57，预期无操作 0，问题 0**。登录/登出调用丢掉、守卫取反、早退分支反转、配置更新整段调用丢掉、AI 属性缺省值改掉、API Key 兜底取反、字体切换丢掉、对话框守卫取反、20 行 / 4096 字节上限改掉、OSError 兜底改掉、设备标记取反、趋势回退改掉、历史汇总取错键、截断切片改掉各有专属探针。
- 全量：覆盖跑 **9962 passed / 0 failed**（上轮 9866，+96 恰为新增；10 分 56 秒）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段十二下缺失全部落袋；`bridge.py` 91%→**100%**（170→0 缺失、3→0 未走完弧）；`src/` 整体 93%→**94%**（1168→998 缺失、223→220 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `loginWenlai` / `logoutWenlai` / 晴发文刷新与配置只锁 Bridge 槽的空适配器守卫与方法委托契约，不覆盖 `WenlaiAdapter` 真实的登录 / 载文 / 配置行为。
- `loadNextWenlaiSegmentWithScore` 的计分文本构建与剪贴板复制已由既有测试覆盖，本轮只补 `loadNextWenlaiSegment` 的早退与 `loadPrevWenlaiSegment` 的全路径。
- `requestAiText` 与 AI 属性 / 更新 Slot 只锁 Bridge 槽的委托与缺省值，不覆盖 `AiTextAdapter` 真实的请求 / 配置落盘与 QML 侧回显。
- `setReaderFontPath` / `_save_reader_font_path` 只锁 Bridge 槽的状态更新、持久化调用与信号契约，不覆盖 `RuntimeConfig` 真实落盘与 QML `FontLoader` 回显。
- `removeFont` 的“删当前字体先切换”只锁 `setReaderFontPath` 被调与否，不覆盖 `FontAdapter` 真实的字体删除与回退选择。
- `openFontFileDialog` / `openTextFileDialog` 用假对话框，只锁 `exec()` / `selectedFiles()` 后的分支与预览截断逻辑，不覆盖真实系统文件对话框的交互；`openTextFileDialog` 的编码探测走真实 `charset_normalizer`，但只锁预览文本拼接，不锁各编码的探测准确性。
- 键盘设备 Slot 只锁 Bridge 槽的委托与标记逻辑，不覆盖 `KeyListener` 真实的 evdev 扫描与重启。
- 打字历史属性组与 `setTypingHistoryMaxRecords` 只锁 Bridge 槽的透传、缺省值与截断落盘调用，不覆盖 `TypingHistoryGateway` 真实的汇总 / 趋势 / 存储语义。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 收完后，全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-584 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）——`global_key_listener.py` 的 151 行多为平台相关（evdev / Windows / macOS 分支），需先区分可测与平台残留再定段。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
