# ADR-583: bridge.py 分段十一分片执行 / 进度 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段十一（行 3178–3600：`_apply_slice_setup` / `_load_current_slice` / `collectSliceResult` / `isLastSlice` / `_save_current_slice_if_needed` / `_update_progress_current_slice` / `loadNextSlice` / `loadRandomSlice` / `_load_random_slice` / `loadPrevSlice` / `shouldRetype` / `handleSliceRetype` / `handleSliceRetypeNoDecrease` / `checkSliceResult` / `getOnFailAction` / `_compute_resume_slice` / `_find_progress` / `hasSliceProgress` / `getSliceProgressInfo` / `getProgressKey` / `getRestoredSliceSettings` / `clearPendingRestore` / `applySliceProgressRestore` / `prepareSliceProgressRestore` / `_reload_current_slice` / `_cache_current_content` / `shuffleCurrentSlice` / `buildAggregateScore` / `copyAggregateScore` / `exitSliceMode`）剩余单点盲区目标测试收口（`tests/test_adr583_src_gaps.py` 新增 69 则）；生产代码零改动；QML 一字未动
> 前置：ADR-582（其“下轮候选”点名分段十一分片执行 / 进度 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-582 轮）显示 `src/backend/presentation/bridge.py` 84%（2423 句 / 319 缺失 / 19 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段十一（行 3178–3600，`exitSliceMode` 结束），其余段（行 3600 起：`setSliceCriteria` / `loadSliceMetricsPrefs` / `saveSliceMetricsPrefs`……，新缺失清单从 3664 起）留待分段十二。
- 本轮缺口逐项（ADR-583 轮初全量报告，与 ADR-582 轮一致），按 Slot 分组：
- `_apply_slice_setup`（3178）：3202->3206 从未直接驱动（`restored_progress` 起始片改写分支）。
- `collectSliceResult`（3265）：3275、3281–3296 从未直接驱动（stats 空早退、收集 + 信号、快照 / key / collect 全无）。
- `isLastSlice`（3307）：3308 从未直接驱动。`_save_current_slice_if_needed`（3310）：3313 从未直接驱动。
- `loadNextSlice`（3331）/ `loadRandomSlice`（3338）/ `_load_random_slice`（3345）/ `loadPrevSlice`（3351）：3340–3343、3346–3348、3353–3355 从未直接驱动。
- `shouldRetype`（3358）：3360 从未直接驱动。`handleSliceRetype`（3363）/ `handleSliceRetypeNoDecrease`（3371）：3366–3367、3373 从未直接驱动。`checkSliceResult`（3376）：3378 从未直接驱动。`getOnFailAction`（3381）：3383 从未直接驱动。
- `_compute_resume_slice`（3385）：3402 从未直接驱动。`_find_progress`（3396）：3408–3409 从未直接驱动。
- `hasSliceProgress`（3406）/ `getSliceProgressInfo`（3412）：3414–3441 从未直接驱动。
- `getProgressKey`（3444）：3446 从未直接驱动。`getRestoredSliceSettings`（3449）：3455–3479 从未直接驱动。`clearPendingRestore`（3482）：3484–3485 从未直接驱动。
- `applySliceProgressRestore`（3488）/ `prepareSliceProgressRestore`（3514）：3507、3509->3511、3524->exit、3531–3551 从未直接驱动。
- `_reload_current_slice`（3561）/ `_cache_current_content`（3564）/ `shuffleCurrentSlice`（3568）：3556->3558、3558->exit、3562、3565 从未直接驱动。
- `buildAggregateScore`（3573）/ `copyAggregateScore`（3582）：3575–3579、3584–3590 从未直接驱动。
- `exitSliceMode`（3593）：3595–3598 在全量中已有覆盖（定向单文件跑才显残留），本轮不补。

## 决定

1. **新测试 `tests/test_adr583_src_gaps.py` +69 则**，分 17 组：
- A `_apply_slice_setup` ×6：total<=0 早退（恢复与加载全不走）、合法恢复进度改写起始片且走全路径、saved_slice 为 1 保持原起始片、saved_slice 超 total 保持原起始片、无恢复进度跳过 restore 但继续、空标题跳过 setTextTitle 与 windowTitleChanged。
- B `collectSliceResult` ×7：stats 为 None 早退且零调用、stats 为空 dict 早退、无 usecase 时收集并发射信号、快照为空跳过 usecase collect、resolve_key 为空早退、resolve_key 非空时 collect 且 advance_mode 缺省 sequential / shuffle_seed 透传、显式 advance_mode 与 seed 透传。
- C `isLastSlice` / `shouldRetype` / `checkSliceResult` / `getOnFailAction` ×5：各一则原值返回（`on_fail_action` 是属性不是方法，显式赋值字符串断言）。
- D `_save_current_slice_if_needed` ×2：无上片成绩时 collectSliceResult 零调用、有成绩时被调。
- E `_update_progress_current_slice` ×4：usecase 为 None 早退、非分片模式早退、分片模式下 resolve_key + update_current_slice(key, slice_index) 被调且参数正确、_progress_key_text 为空时回退到 slice_text。
- F `loadNextSlice` / `loadPrevSlice` / `loadRandomSlice` / `_load_random_slice` ×5：前两则保存 + coordinator 推进 + 更新进度各调一次；随机片非分片模式三者全零调用、分片模式三者各调一次；无守卫 helper 本体同款。
- G `handleSliceRetype` / `handleSliceRetypeNoDecrease` ×3：降击开时 decrease_metrics_on_fail 被调且 sliceModeChanged 发射、降击关时 decrease 零调用、NoDecrease 形态永不降击；三种情况 coordinator.handle_slice_retype(bridge) 都被调。
- H `_compute_resume_slice` ×3：首个未达标索引返回、全部达标回退 fallback、空列表回退 fallback（经类调用——核实无 `@staticmethod`、无 self）。
- I `_find_progress` / `hasSliceProgress` ×4：usecase 为 None 返回 (None, "")、有 usecase 时 find 透传且返回值原样返回、entry 为 None 返 False、非空返 True。
- J `getSliceProgressInfo` ×4：无进度返 ""、完整进度字段逐项断言、缺 metrics 与 advance_mode 走缺省、pass_counts 越界回 0。
- K `getProgressKey` ×2：模块函数透传（monkeypatch 替换 `_compute_progress_key`）与真实值四类 key。
- L `getRestoredSliceSettings` ×5：无待恢复进度返 "{}"、完整字段逐项断言、condition_on 四路（全零 + on_fail 为 none 时 False、仅 on_fail 非 none 时 True）、缺 metrics 走缺省。
- M `clearPendingRestore` ×1：两字段同时复位。
- N `applySliceProgressRestore` ×4：恢复且有进度返进度 JSON、恢复但无进度返 ""、放弃且有 actual_key 时 delete_by_hash_key 被调且返 ""、放弃且无 key 时 delete 零调用。
- O `prepareSliceProgressRestore` ×4：无进度时 pending 状态不变、完整覆盖（pending 字段 + pending_slice_params 指标 + advance_mode + full_shuffle）、空 metrics 不覆盖、部分 metrics 只覆盖在场键。
- P `_reload_current_slice` / `_cache_current_content` / `shuffleCurrentSlice` / `_load_current_slice` ×4：各一则 coordinator / adapter 透传断言。
- Q `buildAggregateScore` / `copyAggregateScore` ×6：无数据返 ""、空元组返 ""、透传返回值；无数据零调用、聚合文本为空时 copyToClipboard 零调用、非空时 copyToClipboard(text) 被调。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576/577/578/579/580/581/582）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_typing_adapter.is_slice_mode` 缺省 False；MagicMock 默认返回值 truthy，不可依赖）；信号用 `connect` 抓取，只断言状态 / 信号 / 行为，不断言文案；`_compute_resume_slice` 经类调用（无 `@staticmethod`、无 self，与既有 `test_slice_progress_redesign.py` 同款写法）；`copyAggregateScore` 的 `copyToClipboard` 用实例属性 MagicMock 替换，绝不调真实剪贴板（offscreen 下会段错误，见 test_adr459 的 `_ensure_app` 注释）。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr583_src_gaps.py` **69 passed**（0.55s；ruff check 全过，ruff format --check 全过）。
- 变异探针（`hidden_files/probe_adr583_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr583_src_gaps.log`）：
- 变异 **54 个：抓获 54，预期无操作 0，问题 0**。首轮 A7 锚点 `self._coordinator._visited_slices.clear()` 在全仓出现 5 次被跳过记问题，改用 `_clear_trainer_active()` + `clear()` + `sliceModeChanged.emit()` 三行锚点重跑后抓获（透传丢掉、参数调换、开关取反、早退丢掉、返回值调换、JSON 字段调换、缺省值改掉、seed / advance_mode 逻辑丢掉各有专属探针）。
- 全量：覆盖跑 **9801 passed / 0 failed**（上轮 9732，+69 恰为新增；10 分 41 秒）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段十一缺失 3202->3206、3275、3281–3296、3308、3313、3340–3343、3346–3348、3353–3355、3360、3366–3367、3373、3378、3383、3402、3408–3409、3414–3441、3446、3455–3479、3484–3485、3507、3509->3511、3524->exit、3531–3551、3556->3558、3558->exit、3562、3565、3575–3579、3584–3590 全部落袋（新缺失清单从 3664 起）；`bridge.py` 84%→**87%**（319→250 缺失、19→7 未走完弧）；`src/` 整体 92%→**93%**（1317→1248 缺失、239→227 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，added 2、removed 0，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `_apply_slice_setup` 只锁本体分支：`_load_current_slice` 用 MagicMock 替换，不覆盖真实当前片加载；`setup_slice_mode` 与 `restore_slice_progress` 只锁调用契约，不覆盖真实分片初始化与进度恢复。
- `collectSliceResult` 只锁 Bridge 槽的收集 / 信号 / key 解析 / collect 调用契约，不覆盖真实快照生成与进度存储落盘。
- `_find_progress` / `hasSliceProgress` / `getSliceProgressInfo` / `applySliceProgressRestore` / `prepareSliceProgressRestore` 只锁 Bridge 槽的查找分流与参数覆盖，不覆盖 `SliceProgressUseCase` 真实存储的查找 / 删除语义。
- `_compute_resume_slice` 经类调用：只锁纯函数分支；其无 `@staticmethod`、无 self 的既有形态未作改动（经实例调用会把实例绑成首参）。
- `buildAggregateScore` / `copyAggregateScore` 只锁 Bridge 槽的空数据早退与透传，不覆盖真实聚合计算与剪贴板写入（`copyToClipboard` 用 MagicMock 替换）。
- A–Q 组用 MagicMock 适配器 / coordinator / usecase 隔离：只锁 Bridge 槽的分支、参数透传与信号契约，不覆盖真实打字 / 文本 / 进度适配器的 IO 与加载行为。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段十二（行 3600 起：`setSliceCriteria` / `loadSliceMetricsPrefs` / `saveSliceMetricsPrefs` / `getTextSliceProgress` / `saveTextSliceProgress` / `getSliceStatus` / `getSliceCriteria` / `getLastSliceStats` / `setRegistryPrimaryUrl` / `setRegistryMirrorUrl` / `setRegistryUrls` / `setPenalizedSpeedEnabled` / `setChordModeEnabled` / `setScriptsEnabled` / `getRepos` / `previewRepoManifest` / `addRepo` / `refreshRegistryIndex` / `getRegistryIndex` / `removeRepo` / `setRepoEnabled` / `setRepoPinnedRef` / `confirmRepoTrust` / `rejectRepoTrust` / `refreshRepos` / `refreshRepo` / `loadFederatedEntries` / `refreshFederatedRepo` / `refreshFederatedSource` / `refreshFederatedAll` / `setSourceRefreshOverride` / `clearSourceRefreshOverride` / `getFederatedSourceStatuses` / `getSourceRefreshOverrides` / `loginWenlai` / `logoutWenlai`……，缺失 3664–3667、3671–3672、3677、3682–3684、3689、3698、3703、3716–3726、3731–3738、3746–3749、3758–3760、3765–3767、3772->exit、3778–3779、3784–3786、3791->exit、3797->exit、3807->exit、3813–3814、3819–3820、3825–3826、3831–3832、3837–3838、3843–3844、3849–3850、3855–3856、3863–3867、3871–3875、3880–3882、3886–3889、3893–3894、3898–3899、3911、3927–3930、3937–3938、3942–3943、3955–3956、3972–3974、3978、3982、3986、3990、3996、4000、4004–4006、4010–4011、4015–4016、4020–4021、4025–4026、4035、4039–4047、4051–4052、4056–4057、4061–4074、4079–4088、4093–4131、4190、4197、4206–4208、4213–4217、4222–4225、4236–4237、4242–4245、4249–4251、4255–4257、4261–4263、4267–4269、4273–4275、4280–4282、4287–4289、4294–4296、4301–4303、4308–4310、4315–4317、4321–4323、4327–4329、4333–4335、4340–4355、4370）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
