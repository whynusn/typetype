# ADR-177: Phase 17-part1——按日明细导入回执导出与完整指纹查看

<!-- 状态: accepted | 决策日期: 2026-11-02 | 最后验证: 2026-11-02 -->

## 背景

Phase 16（ADR-175）在设置页补了“看到回执”这一只读入口，但
如实留了两个缺口，与 Phase 15 之前账本卡的处境同款（见 ADR-173）：
Adapter 回给 QML 的 payload 本已含完整指纹（Service
`list_daily_import_receipts` 原样透传，与导入报告的指纹一致），
QML 却只展示前 12 位，用户想核对“这条回执行到底对应哪次导入”
时仍须直接查库——而回执行的唯一稳定标识正是完整指纹。
同卡片也缺一个“把回执本身存档”的出口：回执只存在本机库里，
换库即失，审计视图没有可携带的文件形态。

本轮只补这两个入口，不新增统计口径、不改回执格式、不改导入
判定、不改载体格式与指纹算法。编号说明：Phase 17 自本轮起，
ADR-177 为 part1。

## 决策

- Adapter 新增 `exportDailyImportReceipts(path)` 与
  `charStatsDailyImportReceiptsExported` /
  `charStatsDailyImportReceiptsExportFailed` 两路信号，直通
  `CharStatsService.list_daily_import_receipts`：文件内容即
  `{"receipt_supported": bool, "entries": [...]}`，entries 每行
  含完整指纹，与查看同口径，写盘格式为 indent=2 的 JSON +
  末尾换行（与既有各路设置页导出同款）。
  导出前复用查看侧的行校验（缺字段 / 类型非法发 exportFailed、
  不写盘）；无服务发 exportFailed；无回执能力的仓库仍导出成功，
  文件为 supported 为 False、entries 为空的诚实审计视图。
- 导出失败走专用 exportFailed 信号，不复用查看侧 Failed：导出
  失败不得清空已展示的回执列表（与账本导出失败不碰展示区
  同款隔离，见 ADR-173）；导出成功与失败均只改状态行。
- Bridge 转发两路信号并提供对话框槽
  `exportCharStatsDailyImportReceipts`（缺省
  char-stats-daily-import-receipts.json）与直写路径槽
  `exportCharStatsDailyImportReceiptsTo`（供测试与程序化调用），
  对话框样式与既有导出槽一致，用户取消不调用 Adapter、不发信号。
- 设置页同一回执卡内新增两按钮，不另起新卡：
  “显示完整指纹”切换按钮（`dailyImportReceiptsFullFingerprint`
  布尔，缺省关；开时 `_formatDailyImportReceipts` 传完整指纹，
  关时仍截断前 12 位加省略号，旧展示行为原样保留）与“导出回执”
  按钮（调 Bridge 对话框槽）。卡片描述同步改写，不再只写查看；
  SettingsPage 与 qmldir 零改动。
- 只读边界不变：查看与导出均不 flush、不写库、不记账、不推进
  任何水位；导出文件本身不是新的回执，不参与导入判定与重复
  导入 no-op（导出后重复导入同一文件仍是 no-op，回执仍恰 1 行）。
- 回执不是多设备水位同步：本轮导出的仍是导入方本地回执，
  没有设备维度、不跨库传播、不参与导出侧守卫判定；ADR-131 的
  原话至今有效，不得把回执导出说成水位同步。真正的设备维度
  增量口径仍属后续立项，立项时须先定设备维度的增量口径。

## 不做的事（有意不做，勿当成遗漏补做）

- 不做回执行删除 / 编辑：回执是幂等判定的事实记录，删行会让
  已导入文件重新可导、重复加法 double-count，见 ADR-162。
- 不做回执导出格式扩展：导出文件即查看同口径审计视图，不另
  设载体格式、不参与导入侧整包校验的输入口径承诺。
- 不做导入侧区间重叠检测：回执只防同一文件重复导入，不防
  区间重叠的不同文件，见 ADR-162 的边界说明；查看与导出均不
  改变该语义，不得把回执说成区间守卫。
- 不做多设备水位同步：见上。
- 不改载体格式、指纹算法、加法合并语义与账本；不碰 main
  分支与另外两仓（open-typing-texts / ott-source-hub）。
- 不碰 52dazi 官方格式：仍待用户决策，不擅自实施。

## 实测验证（本轮逐项跑过，非推断）

- 目标测试全过：新 `tests/test_phase17_part1_daily_import_receipts_export.py`
  （无服务失败且零写盘、空回执导出 supported 且空、真实导入
  进导出文件且完整指纹 64 位与 Service 逐项一致、导出只读且
  导出后重复导入仍 no-op、无回执能力导出诚实空视图、损坏回执
  行失败且零写盘、写盘失败失败且无 exported、Adapter / Bridge
  表面、卡片与开关与导出按钮与失败隔离静态契约、SettingsPage
  与 qmldir 零改动、ADR 存在性）+ 既有 Phase 16-part1 组与
  Phase 16 收口组全过，证明查看路径未被导出入口破坏。
- ruff check / format 本轮文件通过（项目 .venv 内 pin 的 ruff）。
- 全量测试（项目 venv，QT_QPA_PLATFORM=offscreen）与基线逐项
  比对：2340 通过 / 26 失败 / 4 跳过 / 3 错误，失败与错误节点
  29 项 vs 基线 34 项，新增失败为 0；29 项全部是基线已有项
  （update_checker 的 httpx InvalidURL 系列、builtin /
  container / ott_rule_interpreter 组与 ui_probe 沙箱 / 真机
  系列），基线另有 5 项现已通过（ui_probe 隔离 / 冒烟 / 场景
  自检类），与 ADR-176 的收口比对一致。

## 后续

- Phase 17-part1 完成；设置页按日链路至此回执查看、完整指纹
  查看、回执导出三路齐全（趋势查看 → 趋势图 → 榜单查看 →
  榜单图 → 两路导出 → 按日明细传输 → 守卫导出 + 放行 →
  账本列表查看 + 完整指纹 + 账本导出 → 导入回执查看 +
  完整指纹 + 回执导出）。
- 多设备水位同步仍属下一阶段候选；若立项，须先定设备维度的
  增量口径（ADR-131 的原话至今有效），不得把回执说成水位同步。
- 官方（52dazi）格式迁移仍被用户决策阻塞。
