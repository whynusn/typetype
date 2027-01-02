# ADR-577: bridge.py 分段五薄弱字 + 快照 Slot 段目标测试收口

<!-- 状态: accepted | 决策日期: 2026-12-06 | 最后验证: 2026-12-06 -->

> 日期：2026-12-06 ｜ 状态：已接受 ｜ 范围：`bridge.py` 分段五薄弱字 + 快照 Slot 段（行 1499–1693：loadWeakChars / getWeakPracticeParams / setWeakPracticeParams / generateWeakPractice / importCharStatsSnapshot / importCharStatsSnapshotFrom / restoreCharStatsSnapshot / previewRestoreCharStatsSnapshotFrom / restoreCharStatsSnapshotFrom，另锁 exportCharStatsSnapshotTo 的 delta 透传契约）剩余单点盲区目标测试收口（`tests/test_adr577_src_gaps.py` 新增 37 则）；生产代码零改动；QML 一字未动
> 前置：ADR-576（其“下轮候选”点名分段五薄弱字 Slot 段）；ADR-532（目标测试 + 变异探针的收口模式）。

## 背景

- 覆盖率实测缺口：全量 `coverage --branch --source=src`（ADR-576 轮）显示 `src/backend/presentation/bridge.py` 64%（2423 句 / 746 缺失 / 59 未走完弧），为全仓缺失最大文件，需分段收口。
- 本轮只收分段五的薄弱字 + 快照 Slot 段（行 1499–1693），其余段（行 1694 起：报告 / 按日趋势 / 按日榜单 / 按日明细等字符统计 Slot）留待后续分段。
- 本轮缺口逐项（ADR-576 轮全量报告），按 Slot 分组：
- `loadWeakChars`（1499）：体 1500 行从未直接驱动（`test_adr546` 只调适配器本体，不走 Bridge 槽）。
- `getWeakPracticeParams`（1507）：体 1515–1525 从未直接驱动（`test_weak_practice_params.py` 只测配置层与静态接线，不调 Bridge 槽；读回映射分支 1525–1531 同属该体，覆盖报告只列首行 1525）。
- `setWeakPracticeParams`（1536）：体 1551–1563 从未直接驱动（同上，只测配置层）。
- `generateWeakPractice`（1573）：体 1588–1589 从未直接驱动（`test_adr546` 只调适配器本体；种子边界翻译与加权开关直传均未在 Bridge 层锁定）。
- `importCharStatsSnapshot`（1631）：体 1637–1648 从未直接驱动（`test_phase7_char_stats_sync_qml_entry.py` 只做源码文本断言；`test_adr459` 只覆盖了导出对话框槽）。
- `importCharStatsSnapshotFrom`（1652）：体 1654 从未直接驱动。
- `restoreCharStatsSnapshot`（1657）：体 1666–1677 从未直接驱动（`test_phase7_restore_qml_entry.py` 只做 QML 入口断言）。
- `previewRestoreCharStatsSnapshotFrom`（1680）：体 1682 从未直接驱动。
- `restoreCharStatsSnapshotFrom`（1686）：体 1692 从未直接驱动。
- 已由既有测试覆盖、本轮另补测试锁定契约：`exportCharStatsSnapshot`（1601–1621，`test_adr459` 用假对话框覆盖三态）与 `exportCharStatsSnapshotTo`（1625–1627，经导出对话框路径覆盖 delta=False 调用；本轮补直接调用，锁定 delta=True 透传）。

## 决定

1. **新测试 `tests/test_adr577_src_gaps.py` +37 则**，分 9 组：
- A `loadWeakChars` ×4：缺省（n=10 / error_rate / weights=None）；自定义 n=5 / error_count / weights 字典原样透传；空字典 weights={} 归一为 None；仅位置参数 n=3。
- B `getWeakPracticeParams` ×3：runtime_config 为 None → 缺省 10 / 5 / 20 / -1 / False；runtime_config 在位但 weak_practice 为 None → 同缺省；weak_practice 为真实 WeakPracticeConfig(12, 3, 40, 7, True) → 逐字段映射（charCount 12 / repetitionsPerChar 3 / lineLength 40 / seed 7 / weightedRepetitions True）。
- C `setWeakPracticeParams` ×6：runtime_config 为 None → 提前返回、不抛错；三参（seed 与 weighted 均不进 kwargs）；四参 seed=42 写回；四参 seed=0 写回（0 不是 None）；五参 weighted=True 写回；五参 seed=None + weighted=False 写回 weighted（False 不是 None）。
- D `generateWeakPractice` ×10：缺省（种子 None、加权 False）；seed=-1 → None；seed=-5 → None；seed=0 保留 0；seed=7 保留 7；seed="3"（非 int）→ None；seed=3.5 → None；weights 字典原样透传、空字典归一为 None；weighted_repetitions=1 → True、=0 → False（bool 强制）；全参位置调用一次锁定完整透传。
- E `importCharStatsSnapshot` 对话框 ×4（_FakeFileDialog 隔离真实 QFileDialog，同 test_adr459 手法）：确认选文件 + dry_run=False → importSnapshot(path, False)、返回 True；dry_run=True → importSnapshot(path, True)、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- F `importCharStatsSnapshotFrom` ×2：缺省 dry_run=False；dry_run=True 各一则。
- G `restoreCharStatsSnapshot` 对话框 ×3：确认选文件 → previewRestoreSnapshot(path)、返回 True；取消 → False、适配器未调；确认但未选文件 → False、适配器未调。
- H 预览/恢复直通 ×3：`previewRestoreCharStatsSnapshotFrom` → previewRestoreSnapshot(path)；`restoreCharStatsSnapshotFrom` 缺省 backup "" → restoreSnapshot(path, "")；带备份路径 → restoreSnapshot(path, backup)。
- I `exportCharStatsSnapshotTo` 契约 ×2：缺省 delta=False；delta=True 各一则（本体已由 test_adr459 经对话框路径覆盖，本轮只锁直接调用的 delta 透传）。
2. **测试夹具**：`Bridge.__new__(Bridge)` + `QObject.__init__(bridge)` 补 C++ 初始化（同 ADR-573/574/575/576）；adapters 一律 `MagicMock`，行为属性逐则显式赋值（`_text_adapter.runtime_config` 缺省 None、`_char_stats_adapter` 全 Mock；MagicMock 默认返回值 truthy，不可依赖）；`getWeakPracticeParams` 读回分支用真实 `WeakPracticeConfig` 作 weak_practice，避免 Mock 属性误读；对话框槽用 `_FakeFileDialog`（类属性 accepted/files 控制 exec 与选文件，autouse fixture 每则复位）。
3. **生产代码零改动**：本轮测试未暴露生产 bug，无附带修复。
4. **文档同步**：本 ADR + README 索引行（`scripts/regen_adr_index.py --apply` 生成）；ARCHITECTURE.md 无结构变化，不动。

## 验证

- 目标测试：`tests/test_adr577_src_gaps.py` **37 passed**（首轮即全过；ruff check 全过，ruff format 后复跑仍 37 全过）。
- 变异探针（`hidden_files/probe_adr577_src_gaps.py`，改后恢复、恢复用保存的原文写回、绝不用 `git checkout --`；日志 `hidden_files/probe_adr577_src_gaps.log`）：
- 变异 **22 个：抓获 22，预期无操作 0，问题 0**。首轮即 22/22 全抓获（锚点事前逐一核对出现次数均为 1）。
- 全量：覆盖跑 **9502 passed / 0 failed**（上轮 9465 passed / 0 failed；总数 9502 = 9465 + 37 新增）；compare_full_run.py 新增失败 0（基线为空）；唯一 warning 为既有 tarfile DeprecationWarning。注：07:44 轮的全量覆盖跑停在 ~3% 后无进程残留（超时中断），本轮 08:44 重新完整跑完上述全量。
- 覆盖率：`bridge.py` 分段五薄弱字 + 快照段缺失 1500、1515–1525、1551–1563、1588–1589、1637–1648、1654、1666–1677、1682、1692 全部落袋；`bridge.py` 64%→**66%**（746→704 缺失、59→59 未走完弧）；`src/` 整体仍 90%（19783 句、1744→1702 缺失、279→279 未走完弧）。
- verify-framework.sh：14 通过 / 14 警告 / 0 错误。
- 推送导出已刷新到本轮提交（6 批，状态 prepared_not_pushed）；仍等用户确认 whynusn/typetype 在 GitHub App Configure 页（2026-12-05 用户截图显示 All repositories + 代码读写已选并已点 Save，但首批仍报同一 403——最新判断：安装 token 缓存约 1 小时，或平台侧 token 实际范围窄于配置页；下次重推须等缓存窗口过后、用户在场、只先探第一批）。本轮未实际推送、未烧审批卡。
- hub：HEAD 未变，工作树干净（本轮未动）；texts：HEAD 未变，工作树干净（本轮未动）。
- 本阶段无界面变化（QML 一字未动），无截图。

## 已知局限

- C 组 runtime_config 为 None 的 early-return 则只锁“不抛错、返回 None”；无写方法可断言，写路径由其余各则锁定。
- E/G 组对话框测试用假 QFileDialog 隔离：只锁 Bridge 槽的分支与派发契约，不覆盖真实对话框的交互与样式。
- B 组读回映射只覆盖真实 WeakPracticeConfig 的字段直传；RuntimeConfig 的钳制语义由 test_weak_practice_params.py 覆盖。
- 定向覆盖跑只反映本文件相关测试文件的覆盖，不能作为收口口径；以全量覆盖为准。

## 下轮候选

- `bridge.py` 分段六字符统计报告 / 按日 Slot 段（行 1694 起：`buildCharStatsReport` / `exportCharStatsReport` / `buildCharStatsDailyTrend` / `buildCharStatsDailyRanking` / `exportCharStatsDailyTrend` / `exportCharStatsDailyRanking` / `exportCharStatsDailyDetail`……，缺失 1705、1718–1731、1740、1755、1771、1786–1799、1808、1823–1836、1844、1857–1870、1876、1889–1902……；对话框槽同款用假 QFileDialog 隔离）。
- 或按全量覆盖报告 `src/` 缺失最多的模块另行点名（ADR-574 轮：`global_key_listener.py` 151 平台相关、`ott_federation_provider.py` 84、`ott_cached_fetcher.py` 82、`ott_repo_manifest.py` 62）。
- 或 `_color_text` 注释修正（`setPosition` 有效范围 `[0, characterCount() - 1]`）与 `_evaluate` 遗留包装删除（另立清理 ADR，ADR-558 已提）。
