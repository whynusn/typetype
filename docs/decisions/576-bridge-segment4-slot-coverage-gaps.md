# ADR-576: bridge.py 分段四 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段四 Slot 段（行 1295–1497：打字输入 Slot、setTextTitle/setTextId、载文 Slot、上传 Slot、起始/光标 Slot、成绩 Slot）剩余单点盲区目标测试收口（`tests/test_adr576_src_gaps.py` 新增 55 则）；生产代码零改动；QML 一字未动
> 前置：ADR-575（其“下轮候选”点名分段四 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-575 轮）显示 `src/backend/presentation/bridge.py` 62%（2423 句 / 803 缺失 / 61 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段四的 Slot 段（行 1295–1497），即打字输入、载文、上传、起始/光标、成绩共 24 个 Slot/属性；其余段（行 1499 起：薄弱字 Slot 段、载文协调段及之后）留待后续分段。
- 本轮缺口逐项（ADR-575 轮全量报告），按 Slot 分组：
- 打字输入 Slot：`handlePinyin`（1297）、`handlePressed`（1301）、`toggleTypingPause`（1305）、`accumulateCorrection`（1313）、`accumulateBackspace`（1317）、`handleCommittedText`（1325）、`handleLoadedText`（1330）、`handleTextLoadFailed`（1335）从未直接驱动。
- `setTextTitle`（1340-1342）从未直接驱动。
- 载文 Slot：`loadFullText`（1362-1388）、`requestLoadText` 分片早退（1393）、`loadTextFromClipboard` 分片退出（1407）从未直接驱动（`test_backend.py` 曾调 `requestLoadText`/`loadTextFromClipboard`，但走的是真实适配器路径且未落到这些行；本轮以 MagicMock 适配器逐分支锁定）。
- 上传 Slot：`uploadText`（1423-1426）、`uploadTextFromFile`（1433-1436）从未直接驱动。
- 起始/光标 Slot：`handleStartStatus`（1442）、`isStart`（1446）、`isReadOnly`（1450）、`getCursorPos`（1454）、`setCursorPos`（1458-1459）从未直接驱动。
- 成绩 Slot：`getScoreMessage`（1463）、`getScorePlainText`（1467）、`getScoreTextOptions`（1471）、`isScoreTextItemEnabled`（1475）、`setScoreTextItemEnabled`（1479-1480）、`scoreTextSlowCharsLimit`（1484）、`setScoreTextSlowCharsLimit`（1488-1489）从未直接驱动。
- 已由既有测试覆盖、本轮另补测试锁定契约：`pauseTypingFromWindowDeactivate`（1309，`test_backend.py` 575/580 行）、`setLowerPaneFocused`（1321，同仓多处）、`setTextId`（1347-1349，`test_backend.py` 调 `setTextId(88)`）、`copyScoreMessage`（1493，`test_backend.py` 729 行）。

## 决定

1. **新测试 `tests/test_adr576_src_gaps.py` +55 则**，分 8 组：
- A 简单委托 Slot ×16：`handlePinyin` 为 no-op（调后 `handlePressed` 未被调用）、`handlePressed`/`accumulateCorrection`/`accumulateBackspace`/`handleTextLoadFailed` 各一则委托断言、`toggleTypingPause` 与 `pauseTypingFromWindowDeactivate` 各 True/False 两则、`setLowerPaneFocused` True/False 两则、`handleCommittedText("你好", 2)` 传参一则、`handleLoadedText` 带文本与缺省 `""` 两则、`handleStartStatus` True/False 两则。
- B `setTextTitle`/`setTextId` ×4：`setTextTitle` 一则（适配器调用 + `windowTitleChanged`/`textTitleChanged` 各发一次）；`setTextId` 三则——正数 5（`_text_id` 5、`setTextId(5)`、`textIdChanged` 发一次）、0 与 -3（`_text_id` 原值、`setTextId(None)`）。
- C `loadFullText` ×6：空文本早退（协调器与 `prepare_for_text_load` 均未调用、`textLoaded` 未发）；有标题 + 有 id（`setup_custom_session("local")`、`setTextTitle("文章")`、`_text_id` 7、`setTextId(7)`、剪贴板得 `"文章 [段 7/1 4字]\n你好世界\n-----第7段-TypeType"`、`textLoaded` 得 `("你好世界", 7, "文章")`）；缺省（`setup_custom_session("custom")`、标题 `"自定义文本"`、`textLoaded` id -1、剪贴板 `"自定义文本 [段 1/1 3字]\nabc\n-----第1段-TypeType"`）；分片模式先退出（`exit_slice_mode` 被调、`_progress_key_text` 清空、随后继续载文）；`_build_local_sender_content` 返回空时不写剪贴板但仍发 `textLoaded`（monkeypatch 静态方法）；本地长文/练单器适配器在位时 `clear_active` 各调一次。
- D `requestLoadText` ×3：标准（`invalidate_request`、`prepare_for_text_load`、`reset_session_for_standard_load`、`pending_standard_source_key == "local"`、`text_adapter.requestLoadText("local")`）；分片模式早退（协调器与文本适配器均未调用）；晴发文/本地长文/练单器适配器在位时 `clear_active` 各调一次。
- E `loadTextFromClipboard` ×3：标准（`pending_standard_source_key == ""`、`loadTextFromClipboard` 与 `setup_clipboard_session` 各调一次）；分片模式先退出再继续；三适配器在位时 `clear_active` 各调一次。
- F 上传 Slot ×4：`uploadText`/`uploadTextFromFile` 无适配器时各一则（`uploadResult` 发 `(False, "上传功能未初始化", 0)`）；有适配器时各一则（`upload`/`upload_from_file` 按原参透传，`uploadResult` 未发）。
- G 起始/光标 Slot ×6：`isStart` True/False、`isReadOnly` True/False 各两则；`getCursorPos` 返回 42 一则；`setCursorPos(7)` 一则（`setCursorPosition(7)` + `cursorPosChanged` 发 `(7,)`）。
- H 成绩 Slot ×13：`getScoreMessage` 一则；`getScorePlainText` 五则（空成绩返回 `""`、无前缀时补 `"第1段 "`、已有前缀原样返回、`_text_id` 3 时前缀 `"第3段"`、`segment_no` 5 时前缀 `"第5段"`）；`getScoreTextOptions` 一则；`isScoreTextItemEnabled` True/False 两则；`setScoreTextItemEnabled` 与 `setScoreTextSlowCharsLimit` 各一则（适配器调用 + `scoreTextConfigChanged` 发一次）；`scoreTextSlowCharsLimit` 返回 8 一则；`copyScoreMessage` 一则（剪贴板得 `"第1段 速度100"`）。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`is_slice_mode` 缺省 False、`segment_no` 缺省 `""`、`_text_id` 缺省 0；MagicMock 默认返回值 truthy，不可依赖）；`_coordinator` 为 MagicMock（`exitSliceMode`/`_clear_text_id`/`_reset_session_for_standard_load` 均经其验证）；`_copy_text_to_clipboard` 换成列表 `append` 记录（同 test_backend.py 做法）；信号用 spy 列表接（多参信号用 `lambda *args` 收集元组）；`_build_local_sender_content` 返回空的分支用 monkeypatch 静态方法置空覆盖（该分支经 `loadFullText` 正常入参不可达：标题缺省 `"自定义文本"`、内容非空时 sender 恒非空）；字面值断言纪律（ADR-567 B5 教训）——期望值一律用字面值。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr576_src_gaps.py` **55 passed**（首轮即全过；ruff check 全过，ruff format 后复跑仍 55 全过）。
- 变异探针（`hidden_files/probe_adr576_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr576_src_gaps.log`）：
- 变异 **43 个：抓获 43，预期无操作 0，问题 0**。首轮 43 个抓获 42：C6 锚点在另一分片退出处（行 2591 联邦段加载）也出现，出现 2 次被跳过；已把锚点扩为含 `invalidate_request` 与注释行的五行情境，复跑 43/43 全抓获。
- 全量：覆盖跑 **9465 passed / 0 failed**（上轮 9410 passed / 0 failed；总数 9465 = 9410 + 55 新增）；compare_full_run.py 新增失败 0（基线为空）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段四 Slot 段缺失 1297、1301、1305、1313、1317、1325、1330、1335、1340-1342、1362-1388、1393、1407、1423-1426、1433-1436、1442、1446、1450、1454、1458-1459、1463、1467、1471、1475、1479-1480、1484、1488-1489 全部落袋；`bridge.py` 62%→**64%**（803→746 缺失、61→59 未走完弧）；`src/` 整体仍 90%（19783 句、1801→1744 缺失、281→279 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- A 组委托 Slot 测试只锁“转发到适配器”这一委托契约；适配器内部的取值逻辑由适配器自身测试覆盖。
- C 组 `loadFullText` 的 sender 为空分支经 monkeypatch 置空静态方法覆盖；真实 `_build_local_sender_content` 在标题与内容均非空时恒返回非空串，该分支属防御分支。
- H 组 `getScorePlainText` 只覆盖 `_current_score_segment_prefix` 的普通路径（`_wenlai_adapter` 为 None、`is_slice_mode` False、`segment_no` 与 `_text_id` 兜底）；晴发文段前缀分支由晴发文自身测试覆盖。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段五薄弱字 Slot 段（行 1499 起：`loadWeakChars` / `getWeakPracticeParams` / `setWeakPracticeParams` / `generateWeakPractice` / `exportCharStatsSnapshot` / `exportCharStatsSnapshotTo`，缺失 1500、1515-1525、1551-1563、1588-1589、1637-1648、1654、1666-1677……；其中 `exportCharStatsSnapshot` 含 QFileDialog 真实对话框，需隔离策略）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
