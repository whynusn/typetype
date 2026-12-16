# ADR-579: bridge.py 分段七回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段七回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段（行 1914–2389：loadCharStatsDailyImportReceipts / exportCharStatsDailyImportReceipts / exportCharStatsDailyImportReceiptsTo / loadCharStatsDailyExportLedger / exportCharStatsDailyExportLedger / exportCharStatsDailyExportLedgerTo / previewCharStatsDailyDetailImport / previewCharStatsDailyDetailImportFrom / importCharStatsDailyDetailImportFrom / restoreCharStatsDailyDetail / previewRestoreCharStatsDailyDetailFrom / restoreCharStatsDailyDetailFrom / previewCharStatsDailyDetailDelete / loadCharStatsDailyRangeSummary / exportCharStatsDailyRangeSummary / exportCharStatsDailyRangeSummaryTo / loadCharStatsDailyRangeRanking / exportCharStatsDailyRangeRanking / exportCharStatsDailyRangeRankingTo / loadCharStatsDailyRangeComparison / exportCharStatsDailyRangeComparison / exportCharStatsDailyRangeComparisonTo / loadCharStatsDailyCharHistory / exportCharStatsDailyCharHistory / exportCharStatsDailyCharHistoryTo / deleteCharStatsDailyDetailFrom）剩余单点盲区目标测试收口（`tests/test_adr579_src_gaps.py` 新增 50 则）；生产代码零改动；QML 一字未动
> 前置：ADR-578（其“下轮候选”点名分段七回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-578 轮）显示 `src/backend/presentation/bridge.py` 69%（2423 句 / 631 缺失 / 59 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段七的回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段（行 1914–2389），其余段（行 2391 起：requestLocalTextContents / queueTextSession / 联邦分段 Slot）留待分段八。
- 本轮缺口逐项（ADR-578 轮全量报告），按 Slot 分组：
- `loadCharStatsDailyImportReceipts`（1914）：体 1920 行从未直接驱动（既有回执测试只调适配器本体，不走 Bridge 槽）。
- `exportCharStatsDailyImportReceipts`（1923）：体 1932–1945 从未直接驱动。
- `exportCharStatsDailyImportReceiptsTo`（1948）：体 1950 从未直接驱动。
- `loadCharStatsDailyExportLedger`（1953）：体 1959 从未直接驱动。
- `exportCharStatsDailyExportLedger`（1962）：体 1971–1984 从未直接驱动。
- `exportCharStatsDailyExportLedgerTo`（1987）：体 1989 从未直接驱动。
- `previewCharStatsDailyDetailImport`（1992）：体 2005–2016 从未直接驱动。
- `previewCharStatsDailyDetailImportFrom`（2019）：体 2021 从未直接驱动。
- `importCharStatsDailyDetailImportFrom`（2024）：体 2030 从未直接驱动。
- `restoreCharStatsDailyDetail`（2033）：体 2044–2055 从未直接驱动。
- `previewRestoreCharStatsDailyDetailFrom`（2058）：体 2060 从未直接驱动。
- `restoreCharStatsDailyDetailFrom`（2063）：体 2069 从未直接驱动。
- `previewCharStatsDailyDetailDelete`（2072）：体 2082 从未直接驱动。
- `loadCharStatsDailyRangeSummary`（2085）：体 2094 从未直接驱动。
- `exportCharStatsDailyRangeSummary`（2097）：体 2109–2122 从未直接驱动。
- `exportCharStatsDailyRangeSummaryTo`（2125）：体 2130 从未直接驱动。
- `loadCharStatsDailyRangeRanking`（2134）：体 2149 从未直接驱动。
- `exportCharStatsDailyRangeRanking`（2158）：体 2173–2188 从未直接驱动。
- `exportCharStatsDailyRangeRankingTo`（2192）：体 2202 从未直接驱动。
- `loadCharStatsDailyRangeComparison`（2208）：体 2225 从未直接驱动。
- `exportCharStatsDailyRangeComparison`（2236）：体 2256–2277 从未直接驱动。
- `exportCharStatsDailyRangeComparisonTo`（2281）：体 2293 从未直接驱动。
- `loadCharStatsDailyCharHistory`（2304）：体 2319 从未直接驱动。
- `exportCharStatsDailyCharHistory`（2330）：体 2343–2361 从未直接驱动。
- `exportCharStatsDailyCharHistoryTo`（2364）：体 2373 从未直接驱动。
- `deleteCharStatsDailyDetailFrom`（2381）：体 2388 从未直接驱动。

## 决定

1. **新测试 `tests/test_adr579_src_gaps.py` +50 则**，分 26 组：
- A `loadCharStatsDailyImportReceipts` ×1：直通 `loadDailyImportReceipts()`。
- B `exportCharStatsDailyImportReceipts` 对话框 ×3：确认选文件 → `exportDailyImportReceipts(path)`、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- C `exportCharStatsDailyImportReceiptsTo` ×1：直通 `exportDailyImportReceipts(path)`。
- D `loadCharStatsDailyExportLedger` ×1：直通 `loadDailyExportLedger()`。
- E `exportCharStatsDailyExportLedger` 对话框 ×3：确认选文件 → `exportDailyExportLedger(path)`、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- F `exportCharStatsDailyExportLedgerTo` ×1：直通 `exportDailyExportLedger(path)`。
- G `previewCharStatsDailyDetailImport` 对话框 ×3：确认选文件 → `previewDailyDetailImport(path)`、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- H `previewCharStatsDailyDetailImportFrom` ×1：直通 `previewDailyDetailImport(path)`。
- I `importCharStatsDailyDetailImportFrom` ×1：直通 `importDailyDetail(path)`（与 G/H 的预览入口严格区分：导入是写操作，预览不是）。
- J `restoreCharStatsDailyDetail` 对话框 ×3：确认选文件 → `previewDailyDetailRestore(path)`、返回 True（恢复入口的对话框只走预览，不直接恢复）；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- K `previewRestoreCharStatsDailyDetailFrom` ×1：直通 `previewDailyDetailRestore(path)`。
- L `restoreCharStatsDailyDetailFrom` ×1：直通 `restoreDailyDetail(path)`（与 K 的预览入口严格区分）。
- M `previewCharStatsDailyDetailDelete` ×1：直通 `previewDailyDetailDelete("2026-11-01", "2026-11-30")`。
- N `loadCharStatsDailyRangeSummary` ×1：直通 `loadDailyRangeSummary("2026-11-01", "2026-11-30")`。
- O `exportCharStatsDailyRangeSummary` 对话框 ×4：确认选文件 → `exportDailyRangeSummary("2026-11-01", "2026-11-30", path)`、返回 True；自定义区间同款透传；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- P `exportCharStatsDailyRangeSummaryTo` ×2：缺省区间；自定义区间。
- Q `loadCharStatsDailyRangeRanking` ×2：缺省（top_n=10 / min_count=5）；自定义 3 / 2。
- R `exportCharStatsDailyRangeRanking` 对话框 ×4：确认选文件 → `exportDailyRangeRanking(..., path, 10, 5)`、返回 True；自定义 3 / 2；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- S `exportCharStatsDailyRangeRankingTo` ×2：缺省 10 / 5；自定义 3 / 2。
- T `loadCharStatsDailyRangeComparison` ×2：缺省（top_n=10 / min_count=5）；自定义 3 / 2（基准 / 对比区间顺序原样透传）。
- U `exportCharStatsDailyRangeComparison` 对话框 ×4：确认选文件 → `exportDailyRangeComparison(..., path, 10, 5)`、返回 True；自定义 3 / 2；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- V `exportCharStatsDailyRangeComparisonTo` ×2：缺省 10 / 5；自定义 3 / 2。
- W `loadCharStatsDailyCharHistory` ×1：直通 `loadDailyCharHistory("的", "2026-11-01", "2026-11-30")`。
- X `exportCharStatsDailyCharHistory` 对话框 ×3：确认选文件 → `exportDailyCharHistory("的", ..., path)`、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- Y `exportCharStatsDailyCharHistoryTo` ×1：直通 `exportDailyCharHistory("的", "2026-11-01", "2026-11-30", path)`。
- Z `deleteCharStatsDailyDetailFrom` ×1：直通 `deleteDailyDetail("2026-11-01", "2026-11-30")`。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576/577/578）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_text_adapter.runtime_config` 缺省 None、`_char_stats_adapter` 全 Mock；MagicMock 默认返回值 truthy，不可依赖）；对话框槽用 `_FakeFileDialog`（类属性 accepted/files 控制 exec 与选文件，autouse fixture 每则复位；`AcceptMode` / `FileMode.ExistingFile` 双枚举齐备——导出对话框用 `AcceptMode.AcceptSave`，导入 / 恢复对话框用 `FileMode.ExistingFile`）。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr579_src_gaps.py` **50 passed**（首轮即 50 全过；ruff check 全过，ruff format --check 全过——初版 1 处格式违规，`ruff format` 后复跑仍 50 全过）。
- 变异探针（`hidden_files/probe_adr579_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr579_src_gaps.log`）：
- 变异 **19 个：抓获 19，预期无操作 0，问题 0**。首轮即 19/19 全抓获（锚点事前逐一核对出现次数均为 1；回执↔账本互换、导入↔恢复预览互换、预览↔真写互换、区间起止调换、top_n/min_count 调换、基准/对比区间调换、char/start_day 调换各有专属探针）。
- 全量：覆盖跑 **9587 passed / 0 failed**（上轮 9537，+50 恰为新增）；compare_full_run.py 新增失败 0（基线节点 0）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段七缺失 1920、1932–1945、1950、1959、1971–1984、1989、2005–2016、2021、2030、2044–2055、2060、2069、2082、2094、2109–2122、2130、2149、2173–2188、2202、2225、2256–2277、2293、2319、2343–2361、2373、2388 全部落袋（新缺失清单从 2393 起）；`bridge.py` 69%→**74%**（631→513 缺失、59→59 未走完弧）；`src/` 整体 91%（19783 句、1629→1511 缺失、279→279 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- B/E/G/J/O/R/U/X 组对话框测试用假 QFileDialog 隔离：只锁 Bridge 槽的分支与派发契约，不覆盖真实对话框的交互与样式。
- I/L 组只锁“调对写入口”（importDailyDetail / restoreDailyDetail），不锁写语义本身；导入不可撤销、恢复区间替换的语义由适配器层测试覆盖。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段八本地 / 联邦载文 Slot 段（行 2391 起：`requestLocalTextContents` / `queueTextSession` / `loadFederatedEntrySegment`……，缺失 2393、2398–2412、2432–2511……；`queueTextSession` 的非法参数分支发 `textLoadFailed`、local/trainer 分发各需断言）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
