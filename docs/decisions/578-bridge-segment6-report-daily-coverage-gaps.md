# ADR-578: bridge.py 分段六字符统计报告 / 按日 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段六字符统计报告 / 按日 Slot 段（行 1697–1912：buildCharStatsReport / exportCharStatsReport / exportCharStatsReportTo / buildCharStatsDailyTrend / buildCharStatsDailyRanking / exportCharStatsDailyTrend / exportCharStatsDailyTrendTo / exportCharStatsDailyRanking / exportCharStatsDailyRankingTo / exportCharStatsDailyDetail / exportCharStatsDailyDetailTo / exportCharStatsDailyDetailGuarded / exportCharStatsDailyDetailGuardedTo）剩余单点盲区目标测试收口（`tests/test_adr578_src_gaps.py` 新增 35 则）；生产代码零改动；QML 一字未动
> 前置：ADR-577（其“下轮候选”点名分段六报告 / 按日 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-577 轮）显示 `src/backend/presentation/bridge.py` 66%（2423 句 / 704 缺失 / 59 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段六的报告 / 按日 Slot 段（行 1697–1912），其余段（行 1914 起：回执 / 账本 / 导入 / 恢复 / 按日区间 Slot）留待分段七。
- 本轮缺口逐项（ADR-577 轮全量报告），按 Slot 分组：
- `buildCharStatsReport`（1697）：体 1705 行从未直接驱动（既有报告测试只调适配器本体，不走 Bridge 槽）。
- `exportCharStatsReport`（1710）：体 1718–1731 从未直接驱动（`test_adr459` 只覆盖了快照导出对话框槽，报告导出对话框槽无 Bridge 层测试）。
- `exportCharStatsReportTo`（1736）：体 1740 从未直接驱动。
- `buildCharStatsDailyTrend`（1745）：体 1755 从未直接驱动。
- `buildCharStatsDailyRanking`（1759）：体 1771 从未直接驱动。
- `exportCharStatsDailyTrend`（1776）：体 1786–1799 从未直接驱动。
- `exportCharStatsDailyTrendTo`（1804）：体 1808 从未直接驱动。
- `exportCharStatsDailyRanking`（1812）：体 1823–1836 从未直接驱动。
- `exportCharStatsDailyRankingTo`（1840）：体 1844 从未直接驱动。
- `exportCharStatsDailyDetail`（1848）：体 1857–1870 从未直接驱动。
- `exportCharStatsDailyDetailTo`（1874）：体 1876 从未直接驱动。
- `exportCharStatsDailyDetailGuarded`（1880）：体 1889–1902 从未直接驱动。
- `exportCharStatsDailyDetailGuardedTo`（1907）：体 1911 从未直接驱动。

## 决定

1. **新测试 `tests/test_adr578_src_gaps.py` +35 则**，分 13 组：
- A `buildCharStatsReport` ×2：缺省（top_n=10 / min_count=5）；自定义 3 / 2。
- B `exportCharStatsReport` 对话框 ×4：确认选文件 → exportReport(path, 10, 5)、返回 True；自定义 7 / 3 同款透传；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- C `exportCharStatsReportTo` ×2：缺省 10 / 5；自定义 7 / 3。
- D `buildCharStatsDailyTrend` ×2：缺省（days=30 / end_day=""）；自定义 7 天 / "2026-12-01"。
- E `buildCharStatsDailyRanking` ×2：缺省（day="" / 10 / 5）；自定义 "2026-12-01" / 3 / 2。
- F `exportCharStatsDailyTrend` 对话框 ×4：确认选文件 → exportDailyTrend(path, 30, "")、返回 True；自定义 7 / "2026-12-01"；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- G `exportCharStatsDailyTrendTo` ×2：缺省 30 / ""；自定义 7 / "2026-12-01"。
- H `exportCharStatsDailyRanking` 对话框 ×4：确认选文件 → exportDailyCharRanking(path, "", 10, 5)、返回 True；自定义 "2026-12-01" / 3 / 2；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- I `exportCharStatsDailyRankingTo` ×2：缺省 "" / 10 / 5；自定义 "2026-12-01" / 3 / 2。
- J `exportCharStatsDailyDetail` 对话框 ×3：确认选文件 → exportDailyDetail(path, 30)、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- K `exportCharStatsDailyDetailTo` ×2：缺省 days=30；自定义 7。
- L `exportCharStatsDailyDetailGuarded` 对话框 ×3：确认选文件 → exportDailyDetailGuarded(path, 30, False)、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- M `exportCharStatsDailyDetailGuardedTo` ×3：缺省 (path, 30, False)；自定义 days=7（allow_overlap 仍 False）；allow_overlap=True 透传。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576/577）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_text_adapter.runtime_config` 缺省 None、`_char_stats_adapter` 全 Mock；MagicMock 默认返回值 truthy，不可依赖）；对话框槽用 `_FakeFileDialog`（类属性 accepted/files 控制 exec 与选文件，autouse fixture 每则复位）。本轮假对话框补了 `AcceptMode` 枚举（`AcceptOpen` / `AcceptSave`）：导出对话框槽引用 `QFileDialog.AcceptMode.AcceptSave`，ADR-577 的假对话框无此属性，首轮 18 则因此报 `AttributeError`，补后 35 则全过——假对话框须随被测槽的引用面同步补齐。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr578_src_gaps.py` **35 passed**（首轮 17 通过 / 18 失败，失败全因假对话框缺 `AcceptMode`；补齐后复跑 35 全过；ruff check 全过，ruff format --check 全过）。
- 变异探针（`hidden_files/probe_adr578_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr578_src_gaps.log`）：
- 变异 **13 个：抓获 13，预期无操作 0，问题 0**。首轮即 13/13 全抓获（锚点事前逐一核对出现次数均为 1）。
- 全量：覆盖跑 **9537 passed / 0 failed**（上轮 9502，+35 恰为新增）；compare_full_run.py 新增失败 0（基线为空）；唯一 warning 为既有 tarfile DeprecationWarning。
- 覆盖率：`bridge.py` 分段六缺失 1705、1718–1731、1740、1755、1771、1786–1799、1808、1823–1836、1844、1857–1870、1876、1889–1902、1911 全部落袋；`bridge.py` 66%→**69%**（704→631 缺失、59→59 未走完弧）；`src/` 整体 90%→**91%**（19783 句、1702→1629 缺失、279→279 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- B/F/H/J/L 组对话框测试用假 QFileDialog 隔离：只锁 Bridge 槽的分支与派发契约，不覆盖真实对话框的交互与样式。
- M 组 allow_overlap 只锁透传值；账本重叠拒绝语义由适配器层测试覆盖。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段七回执 / 账本 / 导入 / 恢复 / 按日区间 Slot 段（行 1914 起：`loadCharStatsDailyImportReceipts` / `exportCharStatsDailyImportReceipts` / `loadCharStatsDailyExportLedger` / `exportCharStatsDailyExportLedger` / `previewCharStatsDailyDetailImport` / `importCharStatsDailyDetailImportFrom` / `restoreCharStatsDailyDetail` / `previewCharStatsDailyDetailDelete` / `loadCharStatsDailyRangeSummary`……，缺失 1920、1932–1945、1950、1959、1971–1984、1989、2005–2016、2021、2030、2044–2055、2060、2069、2082、2094……；对话框槽同款用假 QFileDialog 隔离，导入对话框另需 `setFileMode` / `FileMode.ExistingFile`）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
