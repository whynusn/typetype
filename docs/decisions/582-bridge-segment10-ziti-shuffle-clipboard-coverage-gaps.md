# ADR-582: bridge.py 分段十字提示 / 随机 / 剪贴板 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段十（行 2970–3173：`loadZitiSchemes` / `loadZitiScheme` / `importZitiScheme` / `openZitiFileDialog` / `setZitiEnabled` / `getZitiHint` / `requestShuffle` / `copyToClipboard` / `_copy_text_to_clipboard` / `sliceMode` / `totalSliceCount` / `sliceIndex` / `slicePassCount` / `startFileTextSession` / `setupSliceMode`）剩余单点盲区目标测试收口（`tests/test_adr582_src_gaps.py` 新增 36 则）；生产代码零改动；QML 一字未动
> 前置：ADR-581（其“下轮候选”点名分段十字提示 / 随机 / 剪贴板 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-581 轮）显示 `src/backend/presentation/bridge.py` 81%（2423 句 / 370 缺失 / 30 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段十（行 2970–3173，`setupSliceMode` 结束），其余段（行 3178 起：`_apply_slice_setup` / `collectSliceResult` / `loadNextSlice`……，新缺失清单从 3202 起）留待分段十一。
- 本轮缺口逐项（ADR-581 轮全量报告），按 Slot 分组：
- `loadZitiSchemes`（2971）/ `loadZitiScheme`（2976）/ `importZitiScheme`（2981）/ `setZitiEnabled`（3000）：体 2972→exit、2977→exit、2982→exit、3001→exit 从未直接驱动（适配器有无两路全无）。
- `openZitiFileDialog`（2986）：体 2988–2997 从未直接驱动（对话框整体全无）。
- `getZitiHint`（3005）：体 3007 从未直接驱动（无适配器回空串全无）。
- `requestShuffle`（3011）：体 3023–3036 从未直接驱动（分片模式分流、乱序空结果早退、成功路径的清状态 / 清 text_id / 会话设置 / 信号全无）。
- `copyToClipboard`（3039）/ `_copy_text_to_clipboard`（3043）：体 3041、3045、3049、3051→exit 从未直接驱动（转发、空文本早退、无应用实例早退、剪贴板为 None 全无）。
- `sliceMode`（3059）/ `totalSliceCount`（3063）/ `sliceIndex`（3067）/ `slicePassCount`（3071）：体 3064、3068、3072 从未直接驱动（三个计数属性直读全无；`sliceMode` 本体已有既有覆盖）。
- `startFileTextSession`（3075）：体 3086–3110 从未直接驱动（参数守卫、适配器调用、`TextKind` 转换、结果 None、标题标签三路全无）。
- `setupSliceMode`（3114）：体 3133、3140–3141、3148–3159 从未直接驱动（参数守卫、恢复进度非法 JSON 回落、全文乱序 seed 管理全无）。

## 决定

1. **新测试 `tests/test_adr582_src_gaps.py` +36 则**，分 8 组：
- A 字提示简单 Slot 透传 ×8：`loadZitiSchemes` / `loadZitiScheme` / `importZitiScheme` / `setZitiEnabled` 各两则（适配器为 None 静默返回；有适配器精确透传参数）。
- B `openZitiFileDialog` ×3：exec 拒绝不导入；exec 接受但选文件为空不导入；exec 接受且选文件非空调 `importZitiScheme(files[0])`。
- C `getZitiHint` ×2：适配器为 None 返回 `""`；有适配器原值返回 `get_hint` 结果。
- D `requestShuffle` ×3：分片模式走 `shuffleCurrentSlice` 且不走后续；`shuffle_and_prepare` 返回 None 静默返回且 `textLoaded` 不发射；成功路径（`_clear_wenlai_active` / `_clear_local_article_active` / `_clear_trainer_active` 各调其适配器 `clear_active`、`_coordinator.clear_text_id`、`setup_shuffle_session`、`textLoaded(shuffled, -1, title)`）。
- E 剪贴板 ×5：`copyToClipboard` 转发到 `_copy_text_to_clipboard`；空文本直接返回；`QGuiApplication.instance()` 为 None 返回；clipboard 为 None 返回；instance 非空且 clipboard 为假对象时 `setText(text)` 被调且参数正确。
- F 分片模式属性直读 ×4：`sliceMode` / `totalSliceCount` / `sliceIndex` / `slicePassCount` 各一则，适配器返回值显式赋值后原值返回。
- G `startFileTextSession` ×5：空路径或 `slice_size<=0` 早退且适配器零调用；适配器返回 None 时 `textLoaded` 不发射；多片有标题标签为 `f"{title} {index}/{total}"`；多片空标题标签为 `f"{index}/{total}"`；单片标签保持原标题。`kind` 用合法 `TextKind` 值（`"local_article"`），并断言 `TextKind(kind)` 透传。
- H `setupSliceMode` ×6：空文本或 `slice_size<=0` 早退且 `_apply_slice_setup` 零调用；合法恢复进度 JSON 原样透传且 `_progress_key_text` 置为原文；非法 JSON 回落 `progress_dict=None`；全文乱序无保存 seed 时用 patched `random.randint` 值 42 生成同一乱序并写回 `shuffle_seed`；全文乱序有保存 seed 12345 时两次调用复现同一乱序且 seed 不变；全文乱序且无恢复进度时跳过 seed 写回（`progress_dict` 为 None，`_current_shuffle_seed` 照记）。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576/577/578/579/580/581）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_typing_adapter.is_slice_mode` 缺省 False；MagicMock 默认返回值 truthy，不可依赖）；信号用 `connect` 抓取，只断言状态 / 信号 / 行为，不断言文案；`openZitiFileDialog` 用 `_FakeFileDialog` 隔离真实 `QFileDialog`（同 test_adr579 手法，exec 返回值与选文件由类属性控制；`setFileMode` / `FileMode.ExistingFile` / `setNameFilter` / `setWindowTitle` / `exec` / `selectedFiles` 齐全）；剪贴板路径一律用假 `QGuiApplication` 承接（`monkeypatch` 静态方法 `instance` / `clipboard`），绝不调真实 `clipboard().setText()`（offscreen 下会段错误，见 test_adr459 的 `_ensure_app` 注释）；`setupSliceMode` 的 `_apply_slice_setup` 一律用实例属性 MagicMock 替换后断言调用参数，只测 `setupSliceMode` 本体的分支；全文乱序的 `random.randint` 用 `monkeypatch` 定值，seed 42 的精确乱序断言消除抖动。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr582_src_gaps.py` **36 passed**（子代理首版 35 则全过；随后按首轮全量报告补 H6 一则残留弧 3158→3161 后 36 全过；ruff check 全过，ruff format --check 全过）。
- 变异探针（`hidden_files/probe_adr582_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr582_src_gaps.log`）：
- 变异 **33 个：抓获 33，预期无操作 0，问题 0**。首轮 32/32 全抓获；补 H6 后加 H7（seed 写回守卫去掉、无恢复进度时对 None 写回）复跑仍 33/33（锚点事前逐一核对出现次数均为 1；B2 的 `selectedFiles` 原锚点出现 19 次，改用含对话框标题的宽锚点；H6 锚点缩进已修正；透传丢掉、参数调换、开关取反、exec 守卫取反、hint 回空、乱序分流丢掉、空结果不早退、清状态丢掉、text_id 未清、标签 index/total 调换、恢复进度未透传、非法 JSON 未回落、seed 丢弃 / 未写回 / 无进度写回崩溃、乱序守卫取反各有专属探针）。
- 全量：覆盖跑 **9732 passed / 0 failed**（上轮 9696，+36 恰为新增；10 分 38 秒）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段十缺失 2972→exit、2977→exit、2982→exit、2988–2997、3001→exit、3007、3023–3036、3041、3045、3049、3051→exit、3064、3068、3072、3086–3110、3133、3140–3141、3148–3159 全部落袋（首轮全量后曾残留 3158→3161 一弧，补 H6 一则后重跑全量确认清零；新缺失清单从 3202 起）；`bridge.py` 81%→**84%**（370→319 缺失、30→19 未走完弧）；`src/` 整体 92%（1368→1317 缺失、250→239 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，added 2、removed 0，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- `setupSliceMode` 只锁本体分支：`_apply_slice_setup` 用 MagicMock 替换，不覆盖真实分片设置（分片初始化、进度恢复挂接、起始片推进）；全文乱序断言只锁 `setupSliceMode` 传出的文本与 seed，不覆盖真实打字会话的乱序一致性。
- `requestShuffle` 的成功路径只锁 Bridge 槽的清状态 / 清 text_id / 会话设置 / 信号，不覆盖真实 `shuffle_and_prepare` 的乱序算法与分片模式下的 `shuffleCurrentSlice` 本体。
- `copyToClipboard` / `_copy_text_to_clipboard` 只锁 Bridge 槽的守卫与 `setText` 调用契约，用假 `QGuiApplication` 承接，不覆盖真实剪贴板写入与跨应用粘贴。
- `openZitiFileDialog` 用 `_FakeFileDialog` 隔离：只锁 exec 结果与选文件的分流，不覆盖真实文件对话框的样式与交互。
- B/C/D/E/F/G/H 组用 MagicMock 适配器隔离：只锁 Bridge 槽的分支、参数透传与信号契约，不覆盖真实字提示 / 打字 / 文本适配器的 IO 与加载行为。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段十一（行 3178 起：`_apply_slice_setup` / `_load_current_slice` / `collectSliceResult` / `isLastSlice` / `_save_current_slice_if_needed` / `_update_progress_current_slice` / `loadNextSlice`……，缺失 3202→3206、3275、3281–3296、3308、3313、3340–3343、3346–3348、3353–3355、3360、3366–3367、3373、3378、3383、3402、3408–3409、3414–3441……）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
