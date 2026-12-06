# ADR-581: bridge.py 分段九本地长文 / 练单器 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段九本地长文 / 练单器 Slot 段（行 2602–2969：`_make_ott_segment_provider` / `loadOttCurrentSessionSegment` / `_on_ott_current_session_segment_loaded` / `loadLocalArticles` / `loadLocalArticlePreview` / `deleteLocalArticle` / `renameLocalArticle` / `loadLocalArticleSegment` / `_on_local_file_session_built` / `_on_local_file_session_failed` / `loadTrainers` / `loadTrainerPreview` / `loadTrainerSegment` / `loadCurrentTrainerSegment` / `loadNextTrainerSegment` / `loadPreviousTrainerSegment` / `shuffleCurrentTrainerGroup` / `_prepare_for_trainer_load`）剩余单点盲区目标测试收口（`tests/test_adr581_src_gaps.py` 新增 62 则）；生产代码零改动；QML 一字未动
> 前置：ADR-580（其“下轮候选”点名分段九本地长文 / 练单器 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-580 轮）显示 `src/backend/presentation/bridge.py` 77%（2423 句 / 438 缺失 / 52 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段九的本地长文 / 练单器 Slot 段（行 2602–2969），其余段（行 2970 起：`loadZitiSchemes` / `loadZitiScheme` / `importZitiScheme` / `openZitiFileDialog` / `setZitiEnabled` / `getZitiHint` / `requestShuffle`……）留待分段十。
- 本轮缺口逐项（ADR-580 轮全量报告），按 Slot 分组：
- `_make_ott_segment_provider`（2616）：体 2643 从未直接驱动（factory 为 None 早退与 create 透传全无）。
- `loadOttCurrentSessionSegment`（2641）：体 2643 从未直接驱动（`_submit_to_thread_pool` 提交契约全无）；`_on_ott_current_session_segment_loaded`（2649）：体 2650–2670 从未直接驱动（None 早退、标题标签两路、会话挂接与信号全无）。
- `loadLocalArticles`（2673）/ `loadLocalArticlePreview`（2679）/ `deleteLocalArticle`（2685）/ `renameLocalArticle`（2691）：体 2675→exit、2681–2682、2687–2688、2693–2694 从未直接驱动（适配器有无两路全无）。
- `loadLocalArticleSegment`（2697）：体 2705、2709–2712、2719、2724–2730、2754、2757–2758、2760–2761 从未直接驱动（无适配器早退、待恢复分片覆盖、请求登记失败早退、全文乱序 seed 管理、`build_session` 的 legacy/file/failed 三路与 OSError 透传全无）。
- `_on_local_file_session_built`（2771）：体 2795–2797、2801–2804、2811→2817 从未直接驱动（非当前请求早退、legacy/file/failed 三路、乱序 seed 记录、标题标签两路、`setup_sourced_slice_mode` 全参数挂接全无）。
- `_on_local_file_session_failed`（2846）：体 2849–2853 从未直接驱动（非当前请求早退与失败挂接全无）。
- `loadTrainers`（2856）/ `loadTrainerPreview`（2862）：体 2858→exit、2864–2865 从未直接驱动（适配器有无两路全无）。
- `loadTrainerSegment`（2868）：体 2876、2880–2883、2895–2904 从未直接驱动（无适配器早退、待恢复分片覆盖、全文乱序 seed 管理、适配器调用全无）。
- `loadCurrentTrainerSegment`（2915）/ `loadNextTrainerSegment`（2929）/ `loadPreviousTrainerSegment`（2946）：体 2917、2918→2920、2931、2932→2934、2948、2949→2951 从未直接驱动（无适配器 / 加载中早退、来源准备判断、索引进退与回绕 / 下限全无）。
- `shuffleCurrentTrainerGroup`（2960）：体 2962、2963→2965 从未直接驱动（无适配器 / 加载中早退、来源准备判断、透传全无）。

## 决定

1. **新测试 `tests/test_adr581_src_gaps.py` +62 则**，分 12 组：
- A `_make_ott_segment_provider` ×3：factory 为 None 返回 None；factory.create 透传全部 5 参并返回 provider；create 返回 None 原样透传。
- B `loadOttCurrentSessionSegment` ×3：提交一次、fn/on_result/on_error 三件齐全且 on_result 即 `_on_ott_current_session_segment_loaded` 本体；提交的 fn 调 `get_text_session_segment(index)` 并原样返回；提交的 on_error 发 `textLoadFailed` 一次。
- C `_on_ott_current_session_segment_loaded` ×3：result 为 None 发失败一次且零标题零分片信号；全路径（标题 "标题 2/5"、`setTextTitle`、内容缓存、来源 `source_slice_segment_size` 500、`reset_slice_pass_count` / `set_slice_index` / `restore_slice_metrics` / `set_session_slice_size`、`windowTitleChanged` 与 `sliceModeChanged` 各一次、`textLoaded("OTT 正文", -1, "标题 2/5")`、零失败）；空标题回落 "OTT" 得标签 "OTT 3/4"（`or "OTT"` 恒真，见已知局限）。
- D 本地长文简单 Slot 透传 ×8：`loadLocalArticles` / `loadLocalArticlePreview` / `deleteLocalArticle` / `renameLocalArticle` 各两则（适配器为 None 静默返回；有适配器精确透传参数，delete 走 `deleteArticle`、rename 走 `renameArticle`）。
- E `loadLocalArticleSegment` 分发 ×6：无适配器早退且零 coordinator 调用；待恢复分片有效（2/5）覆盖请求索引为 2；越界（9/5）与 0 片保持请求索引；`active_request` 为 None 时登记后返回、零线程池提交；正常路径 `prepare_for_local_article_load` + `begin_request("local", "a1", 1, 100)` + 提交一次且三件可调用。
- F `build_session` 闭包 ×6：`resolve_article_path` 为空回 legacy 元组；真实临时文件 + `buildFileTextSession` 全参（`TextKind.LOCAL_ARTICLE`、version 含 `:`、slice_size/start_slice）回 file 元组；`buildFileTextSession` 返回 None 回 failed 元组；不存在的文件 `stat()` 抛 `FileNotFoundError`（OSError 透传）；全文乱序有保存 seed 用保存值 77（`shuffle_all_virtual(77)` + `get_segment(1, 100)`）；无保存 seed 用 `random.randint`  patched 值 999。
- G `_on_local_file_session_built` ×7：非当前请求静默返回零挂接；legacy 模式（`setup_local_article_session`、backend 置 None、适配器 `loadLocalArticleSegment("a1", 2, 100)`）；failed 模式（`fail_request` 一次、失败信号一次、零挂接）；file 多片模式（标题 "标题 2/5"、`attachTextSession(usecase, 100)`、`setup_sourced_slice_mode(2, 5, slice_size=100, on_fail_action="retry", key_stroke_min=100.0, speed_min=60, accuracy_min=95, pass_count_min=2, reset_counts=True, auto_decrease 全套缺省/显式值）`、`textLoaded("正文", -1, "标题 2/5")`、`complete_request` 一次）；file 单片模式标题保持原样；file 乱序模式（`_current_shuffle_seed`=777、保存进度写回 `shuffle_seed`、progress key override 为 `_compute_progress_key("local_article", "a1")`、`restore_slice_progress` 被调一次）；file 乱序无保存进度模式（seed 照记、progress key 照设、`restore_slice_progress` 零调用，覆盖 `if saved_progress:` 假分支）。
- H `_on_local_file_session_failed` ×2：非当前请求静默返回（零 fail、零信号）；当前请求（`fail_request` 一次、待恢复进度清 None、`localArticleSegmentLoadFailed` 发一次）。
- I `loadTrainers` / `loadTrainerPreview` ×4：各两则（适配器为 None 静默返回；有适配器精确透传）。
- J `loadTrainerSegment` ×5：无适配器早退且零 coordinator 调用；待恢复分片有效（3/4）覆盖分组索引且适配器收到 `(t1, 3, 100, full_shuffle=False, seed=None)`；无乱序 seed 为 None 且 `_current_shuffle_seed` 保持 None；全文乱序有保存 seed 用 42；无保存 seed 用 patched `random.randint` 值 12345。
- K 当前 / 下一 / 上一练单器分片 ×11：current 适配器为 None / 加载中各静默返回；current 来源已是 trainer 时跳过准备、`begin_request("trainer", "t1", 2, 100)` + 适配器透传；current 来源为他源时先 `prepare_for_trainer_load`；next 2→3；next 末片 5→1 回绕；next total 0 回落 1；previous 3→2；previous 首片 1→1 下限；next 适配器为 None 静默返回；previous 加载中静默返回。
- L `shuffleCurrentTrainerGroup` ×4：适配器为 None / 加载中各静默返回；来源已是 trainer 时直接透传、零准备；来源为他源时先 `prepare_for_trainer_load` 再透传。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576/577/578/579/580）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_typing_adapter.is_slice_mode` 缺省 False、`_coordinator._source_slice_title` 缺省 "标题"、`source_slice_segment_size` 缺省 500、`source_slice_backend` 缺省 "trainer"；MagicMock 默认返回值 truthy，不可依赖）；信号用 `connect` 抓取，只断言状态 / 信号 / 行为，不断言文案（失败信号只数条数，不比对消息文本；标题标签是计算值，按结构断言）；`_submit_to_thread_pool` 用实例属性 MagicMock 替换，只锁提交契约，不执行真实线程池，捕获的 fn/on_result/on_error 直接调用，覆盖 `build_session` 与两个回调；`build_session` 的文件路径用真实临时文件（`tmp_path`），`random.randint` 用 `monkeypatch` 定值；`TextSessionRequest` 用真实 dataclass 构造请求身份。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr581_src_gaps.py` **62 passed**（首轮 55 过、4 失败全是测试侧假设错：`loadOttCurrentSessionSegment` 提交用关键字参数而非位置参数；空标题回落 "OTT" 得 "OTT 3/4" 而非 "3/4"；修正后 59 全过；随后按首轮全量报告补 3 则残留（G7 乱序无保存进度假分支、K10 next 无适配器早退、K11 previous 加载中早退）后 62 全过；ruff check 全过，ruff format --check 初版 1 处格式违规，`ruff format` 后复跑仍全过）。
- 变异探针（`hidden_files/probe_adr581_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr581_src_gaps.log`）：
- 变异 **37 个：抓获 37，预期无操作 0，问题 0**。首轮即 37/37 全抓获；补 3 则测试后复跑仍 37/37（锚点事前逐一核对出现次数均为 1；`factory.create` 参数行、`textLoaded.emit(result.content, …)`、`if not self._local_article_adapter:`、`16 空格标题 f-string`、`_pending_restored_progress = None + localArticleSegmentLoadFailed`、`if not self._trainer_adapter:` 六处在仓内各出现 2–4 次，改用带上下文的宽锚点锁定分段九本体后均为 1 次；factory 判空取反、create 参数调换、取段索引 +1、on_error 静默、result 判空取反、OTT 回落改值、标题 index/total 调换、set_slice_index 错取 total、textLoaded 内容/标题调换、透传丢掉、错删他人、rename 参数调换、适配器判空取反 ×2、恢复分片错取 total ×2、request 判空取反、legacy 改走 file、slice_size +1 ×2、built 判空取反、乱序 seed +1、OSError 被吞、非当前请求守卫取反 ×2、legacy 改走 file（built 回调）、失败分支静默、乱序 seed 未记录、待恢复进度未清理、保存 seed 被丢掉、full_shuffle 硬编码 False、next 不回绕、previous 下限丢掉、加载中守卫 or→and、来源判断取反、shuffle 透传多参各有专属探针）。
- 全量：覆盖跑 **9696 passed / 0 failed**（上轮 9634，+62 恰为新增；13 分 22 秒）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段九缺失 2643、2650–2670、2675→exit、2681–2682、2687–2688、2693–2694、2705、2709–2712、2719、2724–2730、2754、2757–2758、2760–2761、2795–2797、2801–2804、2811→2817、2849–2853、2858→exit、2864–2865、2876、2880–2883、2895–2904、2917、2918→2920、2931、2932→2934、2948、2949→2951、2962、2963→2965 全部落袋（首轮全量后曾残留 2802→2804 假分支与 2931、2948 两行早退，补 G7/K10/K11 三则后重跑全量确认清零；新缺失清单从 2972 起）；`bridge.py` 77%→**81%**（438→370 缺失、52→30 未走完弧）；`src/` 整体 92%（1436→1368 缺失、272→250 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误（首跑曾出现 13/14/1，连续两次复跑均为 14/14/0，判定为瞬时波动）。
- 推送导出已刷新到本轮提交（6 批，added 2、removed 0，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_on_ott_current_session_segment_loaded` 的 `else f"{result.index}/{result.total}"` 分支不可达：`title = self._coordinator._source_slice_title or "OTT"` 恒真，空标题回落为 "OTT 3/4"（C3 锁定该行为）；若将来标题回落改动，需补该分支测试。
- `_submit_to_thread_pool` 本体（行 2602–2614）不在本轮口径内（已有既有测试覆盖）；本轮只锁提交契约，不覆盖真实线程池调度与回主线程。
- `loadLocalArticleSegment` 的 `build_session` 用真实临时文件 + MagicMock 适配器：只锁 Bridge 槽的分支、参数透传与元组契约，不覆盖真实 `buildFileTextSession` 的文件解析语义；on_result/on_error lambda 只通过回调直调覆盖，不覆盖真实线程池回主线程的调度。
- G 组 `_on_local_file_session_built` 的 `_update_progress_current_slice` / `_restore_pending_progress` 走真实方法但 `_slice_progress_usecase` 为 None：不覆盖真实进度存储写回；`_restore_pending_progress` 只在 G6 一则中被真实触发（`restore_slice_progress` 被调一次）。
- B/C/D/E/J/K/L 组用 MagicMock 适配器隔离：只锁 Bridge 槽的分支、参数透传与信号契约，不覆盖真实 local article / trainer 适配器的 IO 与加载行为。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段十字苔 / 随机 / 剪贴板 Slot 段（行 2970 起：`loadZitiSchemes` / `loadZitiScheme` / `importZitiScheme` / `openZitiFileDialog` / `setZitiEnabled` / `getZitiHint` / `requestShuffle` / `copyToClipboard` / `startFileTextSession` / `setupSliceMode`……，缺失 2972→exit、2977→exit、2982→exit、2988–2997、3001→exit、3007、3023–3036、3041、3045、3049、3051→exit、3064、3068、3072、3086–3110……）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
