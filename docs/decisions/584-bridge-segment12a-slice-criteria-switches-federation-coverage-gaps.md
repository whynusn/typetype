# ADR-584: bridge.py 分段十二上分片条件 / 开关 / 联邦订阅 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段十二上（行 3600–3890：`getTextSliceProgress` / `saveTextSliceProgress` / `getSliceStatus` / `getSliceCriteria` / `getLastSliceStats` / `setRegistryPrimaryUrl` / `setRegistryMirrorUrl` / `setPenalizedSpeedEnabled` / `setChordModeEnabled` / `setScriptsEnabled` / `getRepos` / `previewRepoManifest` / `addRepo` / `refreshRegistryIndex` / `getRegistryIndex` / `removeRepo` / `setRepoEnabled` / `setRepoPinnedRef` / `confirmRepoTrust` / `rejectRepoTrust` / `refreshRepos` / `refreshRepo` / `loadFederatedEntries` / `refreshFederatedRepo` / `refreshFederatedSource` / `refreshFederatedAll` / `setSourceRefreshOverride` / `clearSourceRefreshOverride` / `getFederatedSourceStatuses` / `getSourceRefreshOverrides`）剩余单点盲区目标测试收口（`tests/test_adr584_src_gaps.py` 新增 65 则）；生产代码零改动；QML 一字未动
> 前置：ADR-583（其“下轮候选”点名分段十二）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-583 轮）显示 `src/backend/presentation/bridge.py` 87%（2423 句 / 250 缺失 / 7 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段十二上（行 3600–3890，分片条件 / 开关 / 联邦订阅 Slot 段），下半（行 3891 起：`loginWenlai` / AI / 字体 / 键盘设备 / 打字历史段）留待分段十二下（ADR-585）。
- 本段内 `setSliceCriteria`（3601–3629）、`loadSliceMetricsPrefs`（3631–3634）、`saveSliceMetricsPrefs`（3637–3661）、`setRegistryUrls`（3706–3712）已有覆盖，不补。
- 本轮缺口逐项（ADR-583 轮全量报告），按 Slot 分组：
- `getTextSliceProgress`（3663）：3664–3667 从未直接驱动（usecase 为空 / 结果为空 / 结果透传全无）。
- `saveTextSliceProgress`（3670）：3671–3672 从未直接驱动。`getSliceStatus`（3675）：3677 从未直接驱动。
- `getSliceCriteria`（3680）：3682–3684 从未直接驱动（分片与非分片两路全无）。`getLastSliceStats`（3687）：3689 从未直接驱动。
- `setRegistryPrimaryUrl`（3692）：3698 从未直接驱动。`setRegistryMirrorUrl`（3701）：3703 从未直接驱动。
- `setPenalizedSpeedEnabled`（3714）：3716–3726 从未直接驱动（同值早退 / updater 缺失 / rc 缺失 / sync 缺失 / 信号全无）。
- `setChordModeEnabled`（3729）：3731–3738 从未直接驱动。`setScriptsEnabled`（3741）：3746–3749 从未直接驱动。
- `getRepos`（3756）：3758–3760 从未直接驱动。`previewRepoManifest`（3763）：3765–3767 从未直接驱动。
- `addRepo`（3770）：3772->exit 从未走过（适配器为空一路全无；3773 调用已有覆盖）。`refreshRegistryIndex`（3776）：3778–3779 从未直接驱动。
- `getRegistryIndex`（3782）：3784–3786 从未直接驱动。`removeRepo`（3789）：3791->exit 从未走过。`setRepoEnabled`（3795）：3797->exit 从未走过。`setRepoPinnedRef`（3801）：3807->exit 从未走过。
- `confirmRepoTrust`（3811）/ `rejectRepoTrust`（3817）：3813–3814、3819–3820 从未直接驱动。
- `refreshRepos`（3823）/ `refreshRepo`（3829）/ `loadFederatedEntries`（3835）：3825–3826、3831–3832、3837–3838 从未直接驱动。
- `refreshFederatedRepo`（3841）/ `refreshFederatedSource`（3847）/ `refreshFederatedAll`（3853）：3843–3844、3849–3850、3855–3856 从未直接驱动。
- `setSourceRefreshOverride`（3859）：3863–3867 从未直接驱动（适配器空 / catalog 空 / rc 空 / 透传全无）。
- `clearSourceRefreshOverride`（3870）：3871–3875 从未直接驱动。
- `getFederatedSourceStatuses`（3878）：3880–3882 从未直接驱动。`getSourceRefreshOverrides`（3885）：3886–3889 从未直接驱动。

## 决定

1. **新测试 `tests/test_adr584_src_gaps.py` +65 则**，分 22 组：
- A `getTextSliceProgress` ×3：usecase 为 None 返 {}、结果为 None / {} 时回退 {}（get_progress 各调一次）、非空结果原样返回（同一对象）。
- B `saveTextSliceProgress` ×2：usecase 为 None 静默无操作、usecase 在时 save_progress(text, title, progress) 被调且参数正确。
- C `getSliceStatus` ×1：透传返回值。
- D `getSliceCriteria` ×2：非分片模式返 "" 且 criteria 文本零调用、分片模式透传。
- E `getLastSliceStats` ×1：透传返回值（同一对象）。
- F `setRegistryPrimaryUrl` / `setRegistryMirrorUrl` ×2：各一则 update_registry_url 以对应关键字参数被调。
- G `setPenalizedSpeedEnabled` ×5：同值早退（updater 零调用、无信号）、开启时持久化 + sync_penalized_speed 被调 + 信号发射、updater 缺失静默返回、runtime_config 为 None 静默返回、sync 缺失时仍持久化并发信号。
- H `setChordModeEnabled` ×4：同值早退、开启时持久化并发信号、updater 缺失静默返回、runtime_config 为 None 静默返回。
- I `setScriptsEnabled` ×3：同值早退、开启 / 关闭各一则 update_scripts_enabled 以对应布尔值被调并发信号。
- J `getRepos` ×2：适配器为空返 []、在时透传。
- K `previewRepoManifest` ×2：适配器为空返 {"url", "error": "注册表未就绪"}、在时透传且参数正确。
- L `addRepo` ×1：适配器为空静默无操作（只补 3772->exit 弧；调用行已有覆盖）。
- M `refreshRegistryIndex` ×2：适配器为空静默无操作、在时 refreshRegistryIndex(force) 被调（True 与缺省 False 各一则）。
- N `getRegistryIndex` ×2：适配器为空返 {}、在时透传。
- O `removeRepo` / `setRepoEnabled` / `setRepoPinnedRef` ×3：适配器为空各一则静默无操作（只补对应 ->exit 弧）。
- P `confirmRepoTrust` / `rejectRepoTrust` ×4：适配器为空与在时各一则，在时对应方法被调且参数正确。
- Q `refreshRepos` / `refreshRepo` / `loadFederatedEntries` ×6：适配器为空与在时各一则，在时对应方法被调且参数正确。
- R `refreshFederatedRepo` / `refreshFederatedSource` / `refreshFederatedAll` ×6：适配器为空与在时各一则，在时分别委托到 refreshRepoEntries(repo_id) / refreshSourceEntries(authority) / refreshAllSources()（注意桥接方法名与 Slot 名不同）。
- S `setSourceRefreshOverride` ×4：适配器为空、catalog 为空、_runtime_config 为空各一则静默无操作、_runtime_config 在时 set_source_refresh_override(authority, mode, interval_seconds) 被调。
- T `clearSourceRefreshOverride` ×4：同 S 四路，在时 clear_source_refresh_override(authority) 被调。
- U `getFederatedSourceStatuses` ×2：适配器为空返 {}、在时透传 source_statuses。
- V `getSourceRefreshOverrides` ×4：适配器为空、catalog 为空、_runtime_config 为空各一则返 {}、在时返回 overrides 的 dict 拷贝内容。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573–583）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_typing_adapter.is_slice_mode` 缺省 False；`_registry_adapter` 缺省 None）；`runtime_config` 缺省为 MagicMock，`typing` / `ott` 用 `SimpleNamespace` 显式赋值（`penalized_speed_enabled` / `chord_mode_enabled` / `scripts_enabled` 缺省 False），updater 缺失分支用无 `update_*` 方法的裸 `SimpleNamespace`；信号用 `connect` 抓取，只断言状态 / 信号 / 行为，不断言文案；`refreshFederatedRepo` / `refreshFederatedSource` / `refreshFederatedAll` 只锁桥接委托的方法名与参数，不覆盖真实物化行为。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr584_src_gaps.py` **65 passed**（0.51s；ruff check 全过，ruff format --check 全过）。
- 变异探针（`hidden_files/probe_adr584_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr584_src_gaps.log`）：
- 变异 **52 个：抓获 52，预期无操作 0，问题 0**。透传丢掉、守卫取反、持久化值取反、信号发射丢掉、委托方法名丢掉、or 改 and、rc 守卫取反、空结果回退丢掉、未就绪错误字段丢掉各有专属探针。
- 全量：覆盖跑 **9866 passed / 0 failed**（上轮 9801，+65 恰为新增；10 分 32 秒）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段十二上缺失 3664–3667、3671–3672、3677、3682–3684、3689、3698、3703、3716–3726、3731–3738、3746–3749、3758–3760、3765–3767、3772->exit、3778–3779、3784–3786、3791->exit、3797->exit、3807->exit、3813–3814、3819–3820、3825–3826、3831–3832、3837–3838、3843–3844、3849–3850、3855–3856、3863–3867、3871–3875、3880–3882、3886–3889 全部落袋（新缺失清单从 3893 起）；`bridge.py` 87%→**91%**（250→170 缺失、7→3 未走完弧）；`src/` 整体 93%→**93%**（1248→1168 缺失、227→223 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，added 1、removed 0，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `getTextSliceProgress` / `saveTextSliceProgress` 只锁 Bridge 槽的空值回退与透传，不覆盖 `SliceProgressUseCase` 真实存储的查找 / 保存语义。
- `getSliceStatus` / `getSliceCriteria` / `getLastSliceStats` 只锁 Bridge 槽的透传与分片模式分流，不覆盖 `TypingAdapter` 真实的状态 / 条件文本 / 快照生成。
- `setPenalizedSpeedEnabled` / `setChordModeEnabled` / `setScriptsEnabled` 只锁 Bridge 槽的同值早退、持久化调用与信号契约，不覆盖 `RuntimeConfig` 真实落盘与 QML 侧开关回显。
- `setRegistryPrimaryUrl` / `setRegistryMirrorUrl` 只锁兼容占位槽的持久化调用（primary/mirror 已随 ADR-013 从配置 schema 移除）。
- 联邦订阅 Slot（J–V 组）只锁 Bridge 槽的空适配器守卫与方法委托契约，不覆盖 `RegistryAdapter` 真实的订阅 / 刷新 / 物化行为；`refreshFederatedRepo` / `refreshFederatedSource` / `refreshFederatedAll` 的桥接方法名（refreshRepoEntries / refreshSourceEntries / refreshAllSources）由测试锁死，与 Slot 名不同是有意的。
- `setSourceRefreshOverride` / `clearSourceRefreshOverride` / `getSourceRefreshOverrides` 只锁 Bridge 槽的三路空值守卫与 `_runtime_config` 委托，不覆盖真实的 per-source 刷新覆盖存储。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段十二下（行 3891 起：`loginWenlai` / `logoutWenlai` / `loadRandomWenlaiText` / `loadNextWenlaiSegment` / `loadNextWenlaiSegmentWithScore` / `loadPrevWenlaiSegment` / `refreshWenlaiDifficulties` / `refreshWenlaiCategories` / `updateWenlaiConfig` / `requestAiText` / AI 属性与更新 Slot / `readerFontPath` / `setReaderFontPath` / `loadFonts` / `addFont` / `removeFont` / `openFontFileDialog` / `openTextFileDialog` / `listAvailableInputDevices` / `refreshInputDevices` / `_on_input_devices_refreshed` / `_on_input_devices_refresh_failed` / `_apply_device_markers` / `hasManualKeyboardDevices` / `setKeyboardDevices` / `resetKeyboardAutoDetect` / `loadTypingHistory` / `setTrendRange` / 打字历史属性组 / `setTypingHistoryMaxRecords` / `_load_reader_font_path` / `_save_reader_font_path`，缺失 3893–3894、3898–3899、3911、3927–3930、3937–3938、3942–3943、3955–3956、3972–3974、3978、3982、3986、3990、3996、4000、4004–4006、4010–4011、4015–4016、4020–4021、4025–4026、4035、4039–4047、4051–4052、4056–4057、4061–4074、4079–4088、4093–4131、4190、4197、4206–4208、4213–4217、4222–4225、4236–4237、4242–4245、4249–4251、4255–4257、4261–4263、4267–4269、4273–4275、4280–4282、4287–4289、4294–4296、4301–4303、4308–4310、4315–4317、4321–4323、4327–4329、4333–4335、4340–4355、4370）——收完后 `bridge.py` 全文件 100% 覆盖缺口清零（除平台相关残留外）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
