# ADR-575: bridge.py 分段三属性代理段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段三属性代理段（行 1042–1294：打字/文本适配器标量属性代理、注册表守卫属性、scripts/penalized/chord 配置属性、打字总量属性、`_build_window_title` 全分支、晴发文标量属性代理、本地长文/练单器/字方案属性代理）剩余单点盲区目标测试收口（`tests/test_adr575_src_gaps.py` 新增 72 则）；生产代码零改动；QML 一字未动
> 前置：ADR-574（其“下轮候选”点名分段三）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-574 轮）显示 `src/backend/presentation/bridge.py` 59%（2423 句 / 868 缺失 / 68 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段三的属性代理段（行 1042–1294），即 `@Property` 代理段与 `_build_window_title`；其余段（行 1295 起：Slot 段、载文协调段及之后）留待后续分段。
- 本轮缺口逐项（ADR-574 轮全量报告），按属性分组：
- 打字/文本适配器标量代理：`textReadOnly`（1044）、`textLoading`（1048）、`defaultTextSourceKey`（1052）、`startupTextSourceKey`（1056）、`defaultTextTitle`（1060）、`textTitle`（1064）、`textSourceOptions`（1068）、`totalTime`（1072）、`typeSpeed`（1076）、`keyStroke`（1080）、`codeLength`（1084）、`wrongNum`（1088）、`backspace`（1092）、`correction`（1096）、`keyAccuracy`（1100）、`charNum`（1104）、`typingProgress`（1108）从未直接驱动（`typingPaused` 1112 与 `isSpecialPlatform` 1116 已由既有测试覆盖）。
- 注册表守卫属性：`reposLoading`（1120-1122）、`federatedEntriesLoading`（1126-1128）、`refreshingFederatedRepo`（1133-1135）、`refreshingFederatedSource`（1140-1142）、`refreshingFederatedSources`（1147-1149）的在位分支与缺省分支均从未走过（`textId` 1152 已覆盖）。
- 配置属性：`scriptsEnabled`（1158）、`penalizedSpeedEnabled`（1163-1165）、`chordModeEnabled`（1170-1172）从未直接驱动（`windowTitle` 1176 已覆盖）。
- 打字总量属性：`todayTypedChars`（1182）、`totalTypedChars`（1188）的缺省 `return 0` 分支从未走过。
- `_build_window_title`（1198、1199->1201、1202->1204、1206-1214）：晴发文分支与标准分支全段从未直接驱动。
- 晴发文标量代理：`wenlaiLoading`（1218）、`wenlaiLoggedIn`（1222）、`wenlaiCurrentUser`（1226）、`wenlaiSegmentMode`（1234）、`wenlaiBaseUrl`（1251）、`wenlaiLength`（1255）、`wenlaiDifficultyLevel`（1259）、`wenlaiCategory`（1263）、`wenlaiStrictLength`（1267）从未直接驱动（`isWenlaiActive` 1230 与 `wenlaiSegmentLabel` 1237-1248 已覆盖）。
- 本地长文/练单器/字方案代理：`localArticleLoading`（1271-1273）、`trainerLoading`（1279）、`zitiLoadedCount`（1291）从未直接驱动（`zitiEnabled` 1282 与 `zitiCurrentScheme` 1286 已覆盖）。

## 决定

1. **新测试 `tests/test_adr575_src_gaps.py` +72 则**，分 7 组：
- A 打字/文本标量代理 ×17：每属性一则，适配器属性显式赋值字面值后断言属性返回值（`textReadOnly` True / `textLoading` True / `defaultTextSourceKey` "local" / `startupTextSourceKey` "ott" / `defaultTextTitle` "本地文库" / `textTitle` "标题" / `textSourceOptions` `[{"key": "a"}]` / `totalTime` 12.5 / `typeSpeed` 100.0 / `keyStroke` 3.0 / `codeLength` 2.5 / `wrongNum` 3 / `backspace` 5 / `correction` 2 / `keyAccuracy` 0.97 / `charNum` "7/10" / `typingProgress` 0.7）。
- B 注册表守卫属性 ×10：5 属性各两则——在位返回适配器值（`reposLoading` True / `federatedEntriesLoading` True / `refreshingFederatedRepo` "repo-x" / `refreshingFederatedSource` "auth-y" / `refreshingFederatedSources` `["a", "b"]`）、缺省返回默认值（False / False / "" / "" / `[]`）。
- C 配置属性 ×10：`scriptsEnabled` True/False 各一则；`penalizedSpeedEnabled` 与 `chordModeEnabled` 各四则——开启 True、关闭 False、`runtime_config` 为 None 缺省 False、`typing` 段为 None 缺省 False（`getattr` 三层兜底逐层覆盖）。
- D 打字总量 ×4：`todayTypedChars` / `totalTypedChars` 各两则——网关在位返回计数值（123 / 456）、缺省返回 0。
- E `_build_window_title` ×7：晴发文全量（暂停 + 难度 + 进度 + 标题 → `"TypeType 暂停 困难 5/20 文章"`，E1）、晴发文裸分支（无暂停/难度/标题 → `"TypeType 5/20"`，E2）、晴发文未激活回落标准分支（E3）、无晴发文适配器标准分支暂停 + 0/0 + 无标题（→ `"TypeType 暂停"`，E4）、标准分支 0/0 有标题（→ `"TypeType 标题"`，E5）、晴发文激活但 `current_text` 为 None 回落标准分支（E6）、`windowTitle` 属性委托 `_build_window_title`（E7）。
- F 晴发文标量代理 ×18：9 属性各两则——在位返回值（`wenlaiLoading` True / `wenlaiLoggedIn` True / `wenlaiCurrentUser` "user1" / `wenlaiSegmentMode` "auto" / `wenlaiBaseUrl` "https://example.com" / `wenlaiLength` 500 / `wenlaiDifficultyLevel` 3 / `wenlaiCategory` "小说" / `wenlaiStrictLength` True）、缺省默认值（False / False / "" / "manual" / "" / 0 / 0 / "" / False）。
- G 本地长文/练单器/字方案 ×6：`localArticleLoading`、`trainerLoading`、`zitiLoadedCount` 各两则——在位返回值（True / True / 7）、缺省默认值（False / False / 0）。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（MagicMock 默认返回值 truthy，不可依赖）；`_wenlai_bridge` 辅助构造晴发文标题用例（`current_text` 用 `SimpleNamespace` 承载 `difficulty_text` / `title`）；字面值断言纪律（ADR-567 B5 教训）——期望值一律用字面值；Qt `@Property` 一律按属性访问、不可调用（ADR-574 教训）。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr575_src_gaps.py` **72 passed**（首轮即全过；ruff check 全过，ruff format 后复跑仍 72 全过）。
- 变异探针（`hidden_files/probe_adr575_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr575_src_gaps.log`）：
- 变异 **60 个：抓获 60，预期无操作 0，问题 0**。首轮 60 个抓获 59：E4 锚点缩进写错（16 空格，实际 12 空格）被跳过；已修正锚点，复跑 60/60 全抓获。
- 全量：覆盖跑 **9410 passed / 0 failed**（上轮 9338 passed / 0 failed；总数 9410 = 9338 + 72 新增）；compare_full_run.py 新增失败 0（基线为空）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段三属性代理段缺失 1044、1048、1052、1056、1060、1064、1068、1072、1076、1080、1084、1088、1092、1096、1100、1104、1108、1120-1122、1126-1128、1133-1135、1140-1142、1147-1149、1158、1163-1165、1170-1172、1182、1188、1198、1199->1201、1202->1204、1206-1214、1218、1222、1226、1234、1251、1255、1259、1263、1267、1271-1273、1279、1291 全部落袋；`bridge.py` 59%→**62%**（868→803 缺失、68→61 未走完弧）；`src/` 整体 89%→**90%**（19783 句、1866→1801 缺失、288→281 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- A 组标量代理测试只锁“属性返回适配器当前值”这一委托契约；适配器内部的取值逻辑由适配器自身测试覆盖。
- E 组以 `SimpleNamespace` 模拟 `current_text`，只覆盖 `difficulty_text` / `title` 两个字段；真实 `current_text` 的 `progress_text` 等字段由 `wenlaiSegmentLabel` 自身测试覆盖。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段三剩余 Slot 段（行 1295 起：`handlePinyin` / `handlePressed` / `toggleTypingPause` / `pauseTypingFromWindowDeactivate` / `accumulateCorrection` / `accumulateBackspace` / `setLowerPaneFocused` / `handleCommittedText` / `handleLoadedText` / `handleTextLoadFailed` / `setTextTitle` / `setTextId` / `loadFullText` / `requestLoadText` / `loadTextFromClipboard` / `uploadText` / `uploadTextFromFile` / `handleStartStatus` / `isStart` / `isReadOnly`，缺失 1297、1301、1305、1313、1317、1325、1330、1335、1340-1342、1362-1388、1393、1407、1423-1426、1433-1436、1442、1446、1450、1454、1458-1459、1463、1467、1471、1475、1479-1480、1484、1488-1489、1500、1515-1525、1551-1563、1588-1589……）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
