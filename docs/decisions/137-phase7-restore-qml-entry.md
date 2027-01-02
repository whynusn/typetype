# ADR-137: Phase 7-part3——字符统计恢复 QML 入口（安全网版）

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 7-part1（ADR-135）把 Phase 6 的离线快照闭环接到设置页时，
有意把恢复（整表替换）排除在界面之外：恢复会删除备份里没有的字，
属不可逆破坏性操作，仍只走 CLI。Part2（ADR-136）关闭了增量导出
写盘失败的水位回滚问题后，设置页快照同步的最后一块缺口就是恢复：
用户要在界面完成一次跨设备搬运的完整闭环（导出 / 导入 / 恢复），
仍须切到终端跑 `scripts/char_stats_sync.py restore`。本轮以安全网
版收回 ADR-135 的排除决定——不是简单地把 CLI 恢复搬进界面，而是
把“误恢复不可逆”这个排除理由本身用三重保护盖住：删除清单预览、
二次确认、恢复前自动备份。取代声明：自本轮起，ADR-135 中“恢复
仍只走 CLI”不再成立，CLI 仍保留（程序化与运维路径），界面恢复
与 CLI 恢复共用同一服务层语义。

## 决策

- 服务层新增 `CharStatsService.preview_restore(payload)`（与
  `preview_import` 同款干跑语义）：先整包校验、只接受全量快照
  （kind 缺失视为 full，`delta` 拒绝——用增量包恢复会误删全部
  非增量行，是数据丢失陷阱，必须挡住），再算删除清单。删除集 =
  （持久行 ∪ 未 flush 的脏字）中不在快照里的字，按码点排序；
  仅 warm 未脏的字不是持久行，恢复不会删它们，故不计入。预览
  不 flush、不 save，返回 `{restored, deleted, deleted_chars}`。
- `CharStatsAdapter` 新增两步恢复入口（与导出 / 导入同一委托关系）：
  - `previewRestoreSnapshot(path)`：读文件、预览，成功发
    `charStatsSyncRestorePreviewed`（带 restored / deleted /
    deleted_chars / path），非法文件或非法快照发 failed 且零写盘；
  - `restoreSnapshot(path, backup_path="")`：先读文件并预览校验，
    再写恢复前备份（backup_path 非空时，备份经
    `export_snapshot()` 取数——先 flush 再读库全集，故备份恰为
    恢复即将替换掉的状态，可直接作下一次 restore 的输入；备份写
    失败则取消恢复、库未改动），最后调服务层 `restore_snapshot`
    整表替换，成功发 `charStatsSyncRestored`（带 restored /
    deleted / deleted_chars / path / backup_path）。backup_path
    为空表示调用方显式放弃备份——QML 路径恒传备份路径，程序化
    调用放弃备份时须自担风险。无服务时两路入口均发 failed，不抛
    异常（QML 路径无 try 接应）。
- `Bridge` 转发两路新信号，并提供三组槽：对话框槽
  `restoreCharStatsSnapshot()`（选文件后只走预览、不恢复，用户
  取消时不调用 Adapter、不发信号）与直写路径槽
  `previewRestoreSnapshotFrom(path)` /
  `restoreCharStatsSnapshotFrom(path, backup_path)`（供测试与程序
  化调用）。对话框样式与既有的导入对话框一致。
- `settings/CharStatsSyncSection.qml` 新增恢复卡（“预览恢复”按钮）
  与确认对话框：预览信号到达后填入待恢复路径、删除数与恢复字数，
  打开对话框；对话框列出恢复字数、删除字数、将被删除的字（最多
  前 20 字，超出只显示总数）与备份写入路径，确认后调
  `restoreCharStatsSnapshotFrom(pendingRestorePath,
  pendingRestorePath + ".before-restore.json")`，取消则什么都不做。
  恢复成功后状态行显示恢复字数、删除字数与备份路径。SettingsPage
  零改动（区块已实例化），`qmldir` 零改动。

## 有意不做的事

- 不做无确认的一键恢复：对话框确认是本轮的安全核心，不得以
  “顺手”名义加跳过确认的参数进 QML 路径；程序化直写槽是测试与
  运维入口，不经过对话框是显式选择，不是缺口。
- 不做远端传输与求和式合并：仍是下一阶段候选（见 ARCHITECTURE.md
  后续方向表），本轮的“恢复”仍是用户自选快照文件的本地整表替换，
  不得说成已远端同步或已求和。
- 不改合并语义与快照格式：恢复仍是整表替换、恢复行一律标脏、
  可经下一次增量导出继续传播（Phase 6-part3 既有语义）；备份复用
  全量快照格式，不引入新格式。
- 不给恢复加 Worker 异步化：与 part1 同量级判断——快照是本地小
  文件读写 + 一次整表替换，不引入 Worker 与进行中状态；若未来
  快照规模显著变大，再按“UI 不执行耗时任务”规则迁入 Worker。

## 已知取舍

- 预览以持久库 + 脏集为准：预览不 flush，若调用时有未 flush 的
  会话击键，真实恢复会先 flush 再替换——flush 后新落库的字若不在
  快照里同样会被删除，预览已把脏字计入删除集，故两边一致；仅
  warm 未脏的字预览与恢复均不涉及（不是持久行）。
- 备份路径由 QML 派生（快照路径 + ".before-restore.json”）：备份
  与快照同目录，若该目录不可写，备份失败会取消恢复——这是有意
  的 fail-closed，不是缺陷；用户换一个可写目录的快照路径即可。
- 确认对话框只列前 20 个将被删除的字：删除集可能很长，全列会
  撑爆对话框；总数恒显示，完整清单可经预览信号的 deleted_chars
  在程序化路径取得。
- 恢复仍标脏全部恢复行：与 Phase 6 一致，恢复后下一次增量导出
  会把整库再传播一次——这是有意的“恢复即再传播”，不是重复计费。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase7_restore_qml_entry.py`：真实 SQLite 库
  跑通预览删除清单（按码点排序）与预览零写盘、备份 + 恢复往返
  （库精确等于快照、备份为恢复前全集且可作 restore 输入）、无
  备份恢复、增量包预览与恢复均拒绝且零写盘、备份写失败取消恢复
  且库未改动、缺失与非法文件失败且零写盘、无服务两路入口均发
  失败信号；Bridge 信号 / 槽 / 转发与 QML 恢复卡 / 确认对话框 /
  备份后缀静态契约全过。
- 目标测试 11 测全过；同步测试组（phase7 恢复 / QML 入口 / delta
  两段提交、phase6 收口、char_stats 同步 / 增量 / 安全网 / 适配器）
  共 101 测全过；part1 测试的“恢复不进界面”断言已按本取代声明
  更新为新口径。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试（项目 venv，LD_LIBRARY_PATH=hidden_files/qtlibs +
  QT_QPA_PLATFORM=offscreen）：1970 passed / 26 failed / 4 skipped /
  3 errors，通过数较 Phase 7-part2 基线（1959 passed）+11 恰为本轮
  新增测试；失败集逐项比对与基线完全一致（26 FAILED + 3 ui_probe
  ERROR，含 InvalidURL 环境性失败），且 ui_probe 失败经 git stash
  对照验证为改动前既存失败，与本轮改动无关。

## 后续

- Phase 7-part3 完成；设置页快照同步至此完整（导出 / 导入 / 恢复
  全进界面），ADR-135 的“恢复仍只走 CLI”自本轮起废止。
- Phase 7 后续候选仍为远端传输、求和式合并、更细粒度学习分析、
  AI Typing Coach（见 ARCHITECTURE.md 后续方向表）。
