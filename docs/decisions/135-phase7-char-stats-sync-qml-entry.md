# ADR-135: Phase 7-part1——字符统计快照同步 QML 入口

<!-- 状态: accepted | 决策日期: 2026-11-01 | 最后验证: 2026-11-01 -->

## 背景

Phase 6（ADR-131–134）把字符统计同步落为离线快照载体：全量导出 /
导入合并、增量快照与水位、导入安全网（干跑 / 备份 / 恢复），并在
ADR-134 收口时明确留了一个后续项——QML 入口与 Bridge 槽未做，
导入 / 恢复仍是低频运维操作、CLI 已构成完整可用闭环。Phase 6 收口
后，下一阶段的首个里程碑就是把这个已验证的闭环接到界面上：用户
不必再切到终端跑 `scripts/char_stats_sync.py`，在设置页点两下即
可完成一次跨设备搬运。本轮只做入口，不改同步语义、不碰 main 分支、
不动三仓中的另外两仓。

## 决策

- 新增 `src/qml/settings/CharStatsSyncSection.qml`（设置页区块）：
  导出卡（导出全量 / 导出增量）与导入卡（预览导入 / 导入合并）+
  状态行；`SettingsPage` 只做实例化，区块数由七个变为八个；
  `src/qml/settings/qmldir` 注册新区块。
- `CharStatsAdapter` 新增同步入口（与薄弱字链路同一委托关系）：
  `exportSnapshot(path, delta=False)` / `importSnapshot(path,
  dry_run=False)`，信号 `charStatsSyncExported(dict)` /
  `charStatsSyncImported(dict)` / `charStatsSyncFailed(str)`。
  导出写盘为 JSON（与 CLI 同格式）；导入先经服务层
  `preview_import` 干跑再真实导入，故 imported 信号总能带上
  `changed_chars`（新增或字段变化的字，按码点排序）。
- `Bridge` 转发三路信号，并提供两组槽：对话框槽
  `exportCharStatsSnapshot(delta)` / `importCharStatsSnapshot(dry_run)`
 （QFileDialog，样式与既有的 openTextFileDialog / openFontFileDialog
  一致，用户取消时不调用 Adapter、不发信号）与直写路径槽
  `exportCharStatsSnapshotTo(path, delta)` /
  `importCharStatsSnapshotFrom(path, dry_run)`（供测试与程序化调用）。
- 同步语义与 CLI 完全一致，不发明新语义：
  全量与增量合并均为 max 语义、重复导入幂等；增量导出即推进水位
  （与 CLI 默认一致）；干跑零写盘；非法快照整包拒绝、零写盘。

## 有意不做的事

- 不做恢复（整表替换）的界面入口：恢复会删除备份里没有的字，
  属不可逆破坏性操作，仍只走 CLI（`scripts/char_stats_sync.py
  restore`），界面不给一键入口。本轮 Adapter 与 Bridge 也不暴露
  恢复方法，避免留下一个无人接线的危险表面。
- 不做远端传输与求和式合并：仍是下一阶段候选（见 ADR-134），
  本轮的“同步”仍是用户自选通道搬运快照文件，不得说成已远端同步
  或已求和。
- 不做 Worker 异步化：快照是本地小文件读写（SQLite 全集 +
  一次 JSON 写盘），与 CLI 同量级，不引入 Worker 与进行中状态；
  若未来快照规模显著变大，再按“UI 不执行耗时任务”规则迁入 Worker。
- 不改 QML 与 Bridge 全程以外的部分：Phase 6 的纯领域、服务、
  仓库协议与 CLI 一行未动；QML 区块不引用 Window.window 等
  Item 附加属性（见 AGENTS.md 陷阱），状态行只由信号处理函数改写。

## 已知取舍（与 CLI 同款，写下来防后人误修）

- 增量导出先推进水位、后写盘：若写盘失败（磁盘满、路径不可写），
  failed 信号发出时水位已推进，失败的那批增量不会再出现在下次
  增量导出里——与 CLI 的顺序相同。缓解方式是导出失败后改用全量
  导出重发，不在本轮给水位加回滚（回滚需要服务层新增“导出后确认”
  的两段提交，属后续立项）。
- 导入预览以持久库为准：若调用时有未 flush 的会话击键，真实导入
  会先 flush 再合并，个别字的结果可能与预览不同；CLI 路径无会话
  缓存、预览即精确（服务层 preview_import 的既有说明）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试 `tests/test_phase7_char_stats_sync_qml_entry.py`：
  Adapter 用两个真实 SQLite 库跑通全量导出 → 导入合并（new=2、
  changed_chars 按码点排序）与重复导入幂等、增量导出后再次导出
  为空（水位已推进）、干跑导入零写盘、非法文件与缺失文件发失败
  信号且零写盘、无服务时两路入口均发失败信号；Bridge 信号 / 槽 /
  转发与 QML 按钮 / 接线 / 注册 / 页面实例化的静态契约全过。
- ruff check 本轮文件通过，ruff format 本轮文件通过。
- 全量测试与 Phase 6-part4 基线逐项比对（见提交信息），无新增失败。

## 后续

- Phase 7-part1 完成；Phase 7 后续候选：远端传输、求和式合并、
  更细粒度学习分析、AI Typing Coach（见 ARCHITECTURE.md 后续方向表）。
- 恢复的界面入口、增量导出写盘失败的水位回滚、水位两段提交，
  均需单独立项，不得以“顺手”名义塞进后续小轮次。
