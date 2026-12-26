# ADR-173: Phase 15-part1——导出区间账本完整指纹查看与账本导出

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 13（ADR-168）在设置页补了“看到账本”这一只读入口，但
如实留了一个缺口：Adapter 回给 QML 的 payload 本已含完整指纹
（`ledger_entry_to_dict` 原样透传，与 CLI daily-export-ledger
同口径），QML 却只展示前 12 位，卡片描述明写“完整指纹查账本
请走 CLI”。用户想核对“这条账本行到底对应哪次导出”时，仍须
切出应用跑 CLI——而账本行的唯一稳定标识正是完整指纹。
同卡片也缺一个“把账本本身存档”的出口：账本只存在本机库里，
换库即失，审计视图没有可携带的文件形态。

本轮只补这两个入口，不新增统计口径、不改账本格式、不改守卫
判定、不改载体格式与指纹算法。编号说明：Phase 15 自本轮起，
ADR-173 为 part1。

## 决策

- Adapter 新增 `exportDailyExportLedger(path)` 与
  `charStatsDailyExportLedgerExported` /
  `charStatsDailyExportLedgerExportFailed` 两路信号，直通
  `CharStatsService.list_daily_export_ledger`：文件内容即
  `{"ledger_supported": bool, "entries": [...]}`，entries 每行
  含完整指纹，与 CLI daily-export-ledger 逐项一致，写盘格式为
  indent=2 的 JSON + 末尾换行（与既有各路设置页导出同款）。
  导出前复用查看侧的行校验（缺字段 / 类型非法发 exportFailed、
  不写盘）；无服务发 exportFailed；无账本能力的仓库仍导出成功，
  文件为 supported 为 False、entries 为空的诚实审计视图。
- 导出失败走专用 exportFailed 信号，不复用查看侧 Failed：导出
  失败不得清空已展示的账本列表（与趋势 / 榜单导出失败不碰展示区
  同款隔离，见 ADR-156）；导出成功与失败均只改状态行。
- Bridge 转发两路信号并提供对话框槽
  `exportCharStatsDailyExportLedger`（缺省
  char-stats-daily-export-ledger.json）与直写路径槽
  `exportCharStatsDailyExportLedgerTo`（供测试与程序化调用），
  对话框样式与既有导出槽一致，用户取消不调用 Adapter、不发信号。
- 设置页同一账本卡内新增两按钮，不另起新卡：
  “显示完整指纹”切换按钮（`dailyExportLedgerFullFingerprint`
  布尔，缺省关；开时 `_formatDailyExportLedger` 传完整指纹，
  关时仍截断前 12 位加省略号，旧展示行为原样保留）与“导出账本”
  按钮（调 Bridge 对话框槽）。卡片描述同步改写，不再写
  CLI-only；SettingsPage 与 qmldir 零改动。
- 只读边界不变：查看与导出均不 flush、不写库、不记账、不推进
  任何水位；导出文件本身不是新的账本，不参与守卫判定与导入回执。
- 账本不是多设备水位同步：本轮导出的仍是导出方本地账本，
  没有设备维度、不跨库传播、不参与导入侧判定；ADR-131 的原话
  至今有效，不得把账本导出说成水位同步。真正的设备维度增量口径
  仍属后续立项，立项时须先定设备维度的增量口径。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做账本行删除 / 编辑：账本是守卫判定的事实记录，删行会让
  已导出的区间重新可导，等于绕过守卫；要清账本只能换库，
  见 ADR-168。
- 不做导入侧区间重叠检测：导入方只认回执与整包校验，见 ADR-165；
  守卫的责任在导出侧。
- 不做多设备水位同步：见上。
- 不改载体格式、指纹算法、加法合并语义与回执表；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase15_part1_daily_export_ledger_full.py`
  （无服务失败且零写盘、空账本导出 supported 且空、记账的守卫
  导出进导出文件且完整指纹 64 位与 Service 逐项一致、导出只读
  不新增账本行、无账本能力导出诚实空视图、损坏账本行失败且零
  写盘、写盘失败失败且无 exported、Adapter / Bridge 表面、
  卡片与开关与导出按钮与失败隔离静态契约、SettingsPage 与
  qmldir 零改动、ADR 存在性）+ 既有 Phase 13 账本组与收口组全过，
  证明查看路径未被导出入口破坏。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对：2299 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项，新增失败为 0；唯一类别变化的节点是
  `tests/ui_probe/test_scenario.py::test_every_scenario_passes`
  （基线为 ERROR，现为 FAILED），其失败为既有环境性
  `httpx.InvalidURL` 系列，与本轮 QML / Adapter 改动无关
  （Phase 14-part1 已在干净树上证实同款失败）；其余失败节点
  均为基线已有项（update_checker 的 httpx InvalidURL 系列与
  ui_probe 沙箱系列），本轮目标测试 10 项全过。

## 后续

- Phase 15-part1 完成；设置页按日链路至此账本查看、完整指纹
  查看、账本导出三路齐全（趋势查看 → 趋势图 → 榜单查看 →
  榜单图 → 两路导出 → 按日明细传输 → 守卫导出 + 放行 →
  账本列表查看 + 完整指纹 + 账本导出）。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度的
  增量口径（ADR-131 的原话至今有效），不得把账本说成水位同步。
