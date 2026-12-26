# ADR-580: bridge.py 分段八本地 / 联邦载文 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段八本地 / 联邦载文 Slot 段（行 2391–2600：requestLocalTextContents / queueTextSession / loadFederatedEntrySegment / loadFederatedInlineEntry）剩余单点盲区目标测试收口（`tests/test_adr580_src_gaps.py` 新增 47 则）；生产代码零改动；QML 一字未动
> 前置：ADR-579（其“下轮候选”点名分段八本地 / 联邦载文 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-579 轮）显示 `src/backend/presentation/bridge.py` 74%（2423 句 / 513 缺失 / 59 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段八的本地 / 联邦载文 Slot 段（行 2391–2600），其余段（行 2602 起：`_submit_to_thread_pool` / `_make_ott_segment_provider` / `loadOttCurrentSessionSegment` / 本地长文与练单器 Slot……）留待分段九。
- 本轮缺口逐项（ADR-579 轮全量报告），按 Slot 分组：
- `requestLocalTextContents`（2391）：体 2393 行从未直接驱动（既有本地文本测试只调适配器本体，不走 Bridge 槽）。
- `queueTextSession`（2396）：体 2398–2412 从未直接驱动（非 dict 早退、非法参数发 `textLoadFailed`、local/trainer 分发、未知来源报错四路全无）。
- `loadFederatedEntrySegment`（2415）：体 2432–2511 从未直接驱动（缺适配器早退、联邦未配置、旧分片退出与来源清理、provider 构建、会话构建失败、标题标签三路、切片模式装配、`textLoaded` 直发全无）。
- `loadFederatedInlineEntry`（2514）：体 2533、2536–2537、2543–2546、2548–2549、2552–2553、2563、2591–2600 从未直接驱动（无 registry 早退、联邦未配置、federation 直取分支与取条目异常、条目不存在、空内容、分片路径退出旧分片、全文路径整段全无；catalog 分支与分片路径主体已有既有测试覆盖，本轮只补剩余单点）。

## 决定

1. **新测试 `tests/test_adr580_src_gaps.py` +47 则**，分 4 组：
- A `requestLocalTextContents` ×2：直通 `requestLocalTextContents(keys)`（多键；空列表同款透传）。
- B `queueTextSession` ×11：非 dict 静默返回（str；None）；缺 identifier / 空 identifier / segmentSize 0 / 负数 / 缺 segmentSize 各发 `textLoadFailed` 一次且零分发；local 分发（缺省 segmentIndex=1；自定义 3/250；segmentIndex 0 归一为 1；segmentSize 字符串 "100" 转 int）；trainer 分发（2/200，只走 trainer）；未知来源发 `textLoadFailed` 一次且零分发。
- C `loadFederatedEntrySegment` ×12：成功全路径（factory.create 接 `_FederationSegmentAdapter(federation, authority)`、entry/revision/totalChars/回落尺寸 500；`buildProviderTextSession(provider, kind=OTT, identifier="e1@r1", title, version=r1, slice_size=500, start_slice=2, source_key="ott")`；`attachTextSession(usecase, 500)`；标题 "标题 2/5"、`setTextTitle`、内容缓存、来源 backend "ott"、segment_size 500、进度键 `ott:auth:e1@r1`、`setup_sourced_slice_mode(2, 5, …)` 全参数、`textLoaded("联邦正文", -1, "标题 2/5")`、`windowTitleChanged` 与 `sliceModeChanged` 各一次、零失败）；sourceSegmentSize 0 回落 segmentSize、双 0 回落 1000、显式 sourceSegmentSize 优先；单片标题无序号后缀、空标题多片只剩序号、空标题单片标签为空；无 registry / 无 text 适配器静默返回零信号；联邦未配置发失败一次、factory 未调；构建会话 None 发失败一次、`attachTextSession` 未调、`sliceModeChanged` 未发；已在分片模式先 `exitSliceMode` 再载文。
- D `loadFederatedInlineEntry` ×22：无 registry 静默返回零信号；联邦未配置发失败一次；catalog 分支全文路径（`load_entry("auth", "e1")`、`get_entry` 未调、`setup_custom_session("federated")`、`setTextTitle("条目标题")`、`textLoaded("全文", -1, "条目标题")`、windowTitleChanged 一次、`setupSliceMode` 未调）；入参标题压过条目标题；两处标题皆空回落默认标签；catalog 为 None 走 federation.get_entry 分支；catalog / federation 取条目抛异常各发失败一次；detail 为 None / 内容为空 / 缺 content 键各发失败一次；分片路径调 `setupSliceMode` 全 14 参（pending 参数原样透传、进度键 `ott:auth:e1@r1`、全文会话未建、零 `textLoaded`）；分片 start_slice 自定义 3、0 钳为 1、restored_progress 透传、pending 缺键走缺省（0.0/0/0/1/"none"/False/0.0/0/0）；分片路径与全文路径各在已分片模式下先 `exitSliceMode`；sliceOptions 空 dict / slice_size 0 走全文路径。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576/577/578/579）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_typing_adapter.is_slice_mode` 缺省 False、`_pending_restored_progress` 为 None、`_slice_progress_usecase` 为 None、`_coordinator.pending_slice_params` 用真实 dict——`p["…"]` 与 `p.get(…)` 两路都要可断言；MagicMock 默认返回值 truthy，不可依赖）；信号用 `connect` 抓取，只断言状态 / 信号 / 行为，不断言文案（失败信号只数条数，不比对消息文本；标题标签是计算值，按结构断言）；`queueTextSession` 的 `loadLocalArticleSegment` / `loadTrainerSegment` 与 `loadFederatedInlineEntry` 的 `setupSliceMode` 用实例属性 MagicMock 替换，只锁分发契约，不执行真实载文链路。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr580_src_gaps.py` **47 passed**（首轮即 47 全过；ruff check 全过，ruff format --check 初版 1 处格式违规，`ruff format` 后复跑仍 47 全过）。
- 变异探针（`hidden_files/probe_adr580_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr580_src_gaps.log`）：
- 变异 **25 个：抓获 25，预期无操作 0，问题 0**。首轮即 25/25 全抓获（锚点事前逐一核对出现次数均为 1；`if built is None` 与 `key_stroke_min=p[…]` 两处在仓内各出现 2 次，改用带上下文的宽锚点锁定分段八本体后均为 1 次；非法参数守卫 or→and、local↔trainer 互换、未知来源改分发、缺省值 1→2/0→1、缺适配器守卫 or→and、尺寸回落丢段、built 判空取反、attach 调换、标题条件 and→or、切片参数错取、source_key/identifier 调换、缺 registry 守卫取反、catalog 改走 federation、detail/content 判空取反、slice_size 缺省改 1、setupSliceMode 参数调换、全文会话改 local、textLoaded 内容/标题调换、标题优先级颠倒各有专属探针）。
- 全量：覆盖跑 **9634 passed / 0 failed**（上轮 9587，+47 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段八缺失 2393、2398–2412、2432–2511、2533、2536–2537、2543–2546、2548–2549、2552–2553、2563、2591–2600 全部落袋（新缺失清单从 2643 起）；`bridge.py` 74%→**77%**（513→438 缺失、59→52 未走完弧）；`src/` 整体 91%→**92%**（19783 句、1511→1436 缺失、279→272 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- B 组只锁 `queueTextSession` 的分发契约（调对 local/trainer 槽、非法参数只发失败不分发），不锁 `loadLocalArticleSegment` / `loadTrainerSegment` 本体的载文语义；两者由各自的载文测试覆盖。
- C/D 组用 MagicMock 适配器隔离：只锁 Bridge 槽的分支、参数透传与信号契约，不覆盖真实 federation / catalog 的网络与快照行为；`_FederationSegmentAdapter` 本体（`fetch_ott_segment`）不在本轮口径内。
- D 组分片路径用实例属性 MagicMock 替换 `setupSliceMode`：只锁 14 个位置参数的透传，不覆盖真实切分会话的建立。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段九本地长文 / 练单器 Slot 段（行 2602 起：`_submit_to_thread_pool` / `_make_ott_segment_provider` / `loadOttCurrentSessionSegment` / `loadLocalArticles` / `loadLocalArticlePreview` / `deleteLocalArticle` / `renameLocalArticle` / `loadLocalArticleSegment` / `loadTrainers` / `loadTrainerPreview` / `loadTrainerSegment`……，缺失 2643、2650–2670、2675→exit、2681–2682、2687–2688、2693–2694、2705、2709–2712、2719、2724–2730、2754、2757–2758、2760–2761、2795–2797、2801–2804、2811→2817、2849–2853、2858→exit、2864–2865、2876、2880–2883、2895–2904……）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
